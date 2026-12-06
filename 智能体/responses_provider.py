"""OpenAI Responses event adapter. The host supplies the transport explicitly."""
from copy import deepcopy
from dataclasses import dataclass, replace
import json

from model_provider import Capabilities, ProviderError, ResponseEvent, strict_json


_HTTP_ERRORS = {401: "auth_required", 403: "model_not_allowed", 404: "model_unavailable",
                408: "timeout", 422: "schema_error", 429: "rate_limited"}
_RESPONSE_ERRORS = {"rate_limit_exceeded": "rate_limited", "model_not_found": "model_unavailable",
                    "invalid_api_key": "auth_required", "invalid_prompt": "schema_error",
                    "max_output_tokens": "output_limit", "timeout": "timeout"}


@dataclass(frozen=True)
class ResponsesOptions:
    version: int = 2
    service_tier: str | None = None


class OpenAIResponsesAdapter:
    capabilities = Capabilities("openai_responses/1", "nrts_runtime", structured_output=True,
                                text_schema_fallback=True, streaming=True, tool_call_proposals=True,
                                reasoning_effort_control=True, usage_reporting=True, model_identity_reporting=True)

    def __init__(self, send, *, native_structured_output=True, options=None):
        self._send = send
        self.options = options
        if options is not None and (options.version != 2 or options.service_tier not in {None, "default", "flex", "priority"}):
            raise ProviderError("model_not_allowed")
        if not native_structured_output:
            self.capabilities = replace(self.capabilities, profile_id="openai_responses/json-text-1",
                                        structured_output=False)

    def events(self, request, cancel):
        names = {f"nrts_tool_{index}": schema for index, schema in enumerate(request.tool_schemas)}
        payload = {"model": request.model_id, "instructions": request.system_instructions,
                   "input": [{"role": row["role"], "content": row["content"]} for row in request.messages],
                   "tools": [{"type": "function", "name": name, "description": shape["toolId"],
                              "parameters": shape["schema"], "strict": False} for name, shape in names.items()],
                   "max_output_tokens": request.max_output_tokens, "store": False, "stream": request.stream,
                   "parallel_tool_calls": False}
        if request.reasoning_effort is not None:
            payload["reasoning"] = {"effort": request.reasoning_effort}
        if request.response_schema is not None and not self.capabilities.structured_output:
            payload["text"] = {"format": {"type": "json_object"}}
            payload["instructions"] += "\nReturn a single JSON object conforming to this schema: " + json.dumps(request.response_schema, ensure_ascii=False)
        elif request.response_schema is not None:
            schema = deepcopy(request.response_schema)

            def close_objects(node):
                if isinstance(node, dict):
                    if node.get("type") == "object":
                        node["additionalProperties"] = False
                    for value in node.values():
                        close_objects(value)
                elif isinstance(node, list):
                    for value in node:
                        close_objects(value)

            close_objects(schema)
            payload["text"] = {"format": {"type": "json_schema", "name": "nrts_response", "strict": True,
                                          "schema": schema}}
        if self.options is not None and self.options.service_tier is not None:
            payload["service_tier"] = self.options.service_tier
        yield ResponseEvent("response.started")
        has_delta = False
        # Transport must honor timeout; it may supply typed SSE frames or one HTTP body.
        try:
            # v2 passes a correlation identifier to the host transport. It does not
            # promise remote idempotency, and this adapter never automatically resends.
            args = (payload, request.timeout_ms, cancel)
            frames = self._send(*args, request.request_id) if self.options is not None else self._send(*args)
            if isinstance(frames, dict):
                frames = ({"type": "response." + str(frames.get("status")), "response": frames},)
            for frame in frames:
                kind = frame["type"]
                if kind == "response.output_text.delta":
                    has_delta = True
                    yield ResponseEvent("response.text.delta", frame["delta"])
                elif kind == "response.completed":
                    schema = request.response_schema if self.capabilities.structured_output else None
                    yield from self._completion(frame["response"], names, has_delta, schema)
                elif kind in {"response.failed", "response.incomplete", "response.cancelled", "error"}:
                    obj = frame.get("response") or frame
                    code = (obj.get("error") or obj.get("incomplete_details") or obj).get("code")
                    if code is None:
                        code = (obj.get("incomplete_details") or {}).get("reason")
                    if kind == "response.cancelled":
                        yield ResponseEvent("response.cancelled")
                    else:
                        yield ResponseEvent("response.failed", _RESPONSE_ERRORS.get(code, "transport_error"))
                elif kind == "response.output_item.added" and frame["item"]["type"] not in {
                        "message", "reasoning", "function_call"}:
                    raise ProviderError("schema_error")
        except OSError as error:
            code = _HTTP_ERRORS.get(getattr(error, "code", None))
            if code:
                raise ProviderError(code) from None
            raise

    def _completion(self, response, names, has_delta, schema):
        texts = []
        if response.get("status") != "completed":
            raise ProviderError("schema_error")
        for item in response["output"]:
            if item["type"] == "reasoning":
                continue
            if item["type"] == "function_call":
                name = item["name"]
                if name not in names:
                    raise ProviderError("schema_error")
                yield ResponseEvent("response.tool_call.proposed", {"toolId": names[name]["toolId"],
                                    "arguments": strict_json(item["arguments"]), "requestId": item["call_id"]})
            elif item["type"] == "message" and item.get("role") == "assistant":
                for part in item["content"]:
                    if part["type"] != "output_text" or type(part["text"]) is not str:
                        raise ProviderError("schema_error")
                    texts.append(part["text"])
            else:
                raise ProviderError("schema_error")
        if schema is not None and texts:
            yield ResponseEvent("response.structured_output", strict_json("".join(texts)))
        if not has_delta:
            for text in texts:
                yield ResponseEvent("response.text.delta", text)
        usage = (response.get("usage") or {}).get("total_tokens")
        if type(usage) is int and usage >= 0:
            yield ResponseEvent("response.usage", usage)
        yield ResponseEvent("response.completed", {"actualModel": response.get("model")})
