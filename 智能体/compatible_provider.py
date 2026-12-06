"""OpenAI-compatible Chat Completions projection. Network transport is injected."""
from dataclasses import dataclass
import json

from model_provider import Capabilities, ProviderError, ResponseEvent
from vendor_transport import EndpointProfile, ToolFragments, aliases, send_once


@dataclass(frozen=True)
class CompatibleOptions:
    version: int = 1
    token_parameter: str = "max_completion_tokens"
    json_text_fallback: bool = True
    request_stream_usage: bool = False


class OpenAICompatibleAdapter:
    def __init__(self, send, endpoint, model_id, options=CompatibleOptions()):
        if (not isinstance(endpoint, EndpointProfile) or options.version != 1
                or options.token_parameter not in {"max_tokens", "max_completion_tokens"}):
            raise ProviderError("model_not_allowed")
        self._send = send
        self.bound_endpoint_id = endpoint.profile_id
        self.bound_model_id = model_id
        self.endpoint = endpoint
        self.options = options
        self.capabilities = Capabilities("openai_compatible/offline-1", "nrts_runtime", streaming=True,
                                         text_schema_fallback=options.json_text_fallback, tool_call_proposals=True,
                                         usage_reporting=True, model_identity_reporting=True)

    def events(self, request, cancel):
        if request.model_id != self.bound_model_id:
            raise ProviderError("model_not_allowed")
        registered = aliases(request)
        instructions = request.system_instructions
        if request.response_schema is not None:
            instructions += "\nIf replying with text, use one JSON object conforming to " + json.dumps(request.response_schema)
        payload = {"model": self.bound_model_id, "stream": request.stream,
                   self.options.token_parameter: request.max_output_tokens,
                   "messages": [{"role": "system", "content": instructions}] +
                               [{"role": row["role"], "content": row["content"]} for row in request.messages]}
        if registered:
            payload["tools"] = [{"type": "function", "function": {"name": alias, "description": shape["toolId"],
                                  "parameters": shape["schema"]}} for alias, shape in registered.items()]
        if request.stream and self.options.request_stream_usage:
            payload["stream_options"] = {"include_usage": True}
        yield ResponseEvent("response.started")
        tools = ToolFragments()
        models = set()
        stop, total = None, None
        frames = send_once(self._send, request.timeout_ms, cancel, self.endpoint, payload, request.timeout_ms, cancel, request.request_id)
        for response in frames:
            if "error" in response:
                code = (response["error"] or {}).get("code")
                raise ProviderError({"invalid_api_key": "auth_required", "model_not_found": "model_unavailable",
                                     "rate_limit_exceeded": "rate_limited"}.get(code, "transport_error"))
            model = response.get("model")
            if isinstance(model, str):
                models.add(model)
            usage = (response.get("usage") or {}).get("total_tokens")
            if type(usage) is int and usage >= 0:
                total = usage
            for choice in response["choices"]:
                if choice.get("index", 0) != 0 or stop is not None:
                    raise ProviderError("schema_error")
                message = choice["delta" if request.stream else "message"]
                if message.get("refusal"):
                    raise ProviderError("schema_error")
                if message.get("content") is not None:
                    yield ResponseEvent("response.text.delta", message["content"])
                for index, tool in enumerate(message.get("tool_calls") or []):
                    function = tool.get("function") or {}
                    if tool.get("type", "function") != "function":
                        raise ProviderError("schema_error")
                    tools.append(tool["index"] if request.stream else index, name=function.get("name", ""),
                                 identifier=tool.get("id", ""), arguments=function.get("arguments", ""))
                stop = choice.get("finish_reason")
        if stop == "length":
            raise ProviderError("output_limit")
        if stop is None:
            raise ProviderError("transport_error")
        if stop not in {"tool_calls", "stop"} or bool(tools.parts) != (stop == "tool_calls"):
            raise ProviderError("schema_error")
        if len(models) > 1:
            raise ProviderError("identity_unverified")
        for index in sorted(tools.parts):
            yield ResponseEvent("response.tool_call.proposed", tools.pop(index, registered))
        if total is not None:
            yield ResponseEvent("response.usage", total)
        yield ResponseEvent("response.completed", {"actualModel": next(iter(models), None)})


@dataclass(frozen=True)
class LocalModelProfile:
    endpoint: EndpointProfile
    model_id: str
    quantization: str | None = None
    context_window: int | None = None
    runtime_backend: str | None = None

    def __post_init__(self):
        if (not self.endpoint.loopback or not self.model_id
                or self.endpoint.credential_ref is not None
                or self.context_window is not None and (type(self.context_window) is not int or self.context_window <= 0)):
            raise ProviderError("model_not_allowed")


class LocalModelAdapter:
    """Registration and capability discovery only for B5-F."""
    def __init__(self, profile):
        self.bound_endpoint_id = profile.endpoint.profile_id
        self.bound_model_id = profile.model_id
        self.capabilities = Capabilities("local_model/profile-1", "nrts_runtime", context_window=profile.context_window)

    def events(self, request, cancel):
        raise ProviderError("capability_unsupported")
