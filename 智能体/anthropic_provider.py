"""Anthropic Messages request and response projection for injected transports."""
from dataclasses import dataclass, replace
import json

from model_provider import Capabilities, ProviderError, ResponseEvent
from vendor_transport import ToolFragments, aliases, proposal, send_once


@dataclass(frozen=True)
class AnthropicOptions:
    version: int = 1
    api_version: str = "2026-10-21"
    json_text_fallback: bool = True


class AnthropicMessagesAdapter:
    capabilities = Capabilities("anthropic_messages/offline-1", "nrts_runtime", streaming=True,
                                text_schema_fallback=True, tool_call_proposals=True, usage_reporting=True,
                                model_identity_reporting=True)

    def __init__(self, send, options=AnthropicOptions()):
        if options.version != 1 or not options.api_version:
            raise ProviderError("model_not_allowed")
        self._send = send
        self.options = options
        if not options.json_text_fallback:
            self.capabilities = replace(self.capabilities, profile_id="anthropic_messages/text-only-1",
                                        text_schema_fallback=False)

    def events(self, request, cancel):
        names = aliases(request)
        system = request.system_instructions
        if request.response_schema is not None:
            system += "\nIf replying with text, use one JSON object conforming to " + json.dumps(request.response_schema)
        body = dict(model=request.model_id, system=system, max_tokens=request.max_output_tokens,
                    stream=request.stream, messages=[{"role": m["role"], "content": m["content"]}
                                                     for m in request.messages])
        if names:
            body["tools"] = [{"name": name, "description": item["toolId"], "input_schema": item["schema"]}
                             for name, item in names.items()]
        yield ResponseEvent("response.started")
        frames = send_once(self._send, request.timeout_ms, cancel, body, request.timeout_ms, cancel, request.request_id, self.options.api_version)
        if request.stream:
            yield from self._stream(frames, names)
        else:
            first = next(frames, None)
            if first is None or next(frames, None) is not None:
                raise ProviderError("transport_error")
            if first.get("type") == "error":
                self._fail(first)
            if first.get("type") != "message":
                raise ProviderError("schema_error")
            yield from self._message(first, names)

    @staticmethod
    def _fail(value):
        code = value.get("error", {}).get("type")
        raise ProviderError({"authentication_error": "auth_required", "permission_error": "model_not_allowed",
                             "not_found_error": "model_unavailable", "rate_limit_error": "rate_limited",
                             "invalid_request_error": "schema_error", "overloaded_error": "rate_limited",
                             "timeout_error": "timeout"}.get(code, "transport_error"))

    @staticmethod
    def _complete(model, usage, stop, proposed):
        if stop == "max_tokens":
            raise ProviderError("output_limit")
        if stop not in {"end_turn", "stop_sequence", "tool_use"} or proposed != (stop == "tool_use"):
            raise ProviderError("schema_error")
        tokens = [usage.get("input_tokens"), usage.get("output_tokens"), usage.get("cache_read_input_tokens", 0),
                  usage.get("cache_creation_input_tokens", 0)]
        if all(type(value) is int and value >= 0 for value in tokens):
            yield ResponseEvent("response.usage", sum(tokens))
        yield ResponseEvent("response.completed", {"actualModel": model})

    def _message(self, message, names):
        proposed = False
        for block in message["content"]:
            if block["type"] == "text":
                yield ResponseEvent("response.text.delta", block["text"])
            elif block["type"] == "tool_use":
                proposed = True
                yield ResponseEvent("response.tool_call.proposed", proposal(names, block["name"], block["id"], block["input"]))
            elif block["type"] not in {"thinking", "redacted_thinking"}:
                raise ProviderError("schema_error")
        yield from self._complete(message.get("model"), message.get("usage") or {}, message.get("stop_reason"), proposed)

    def _stream(self, frames, names):
        seen = stopped = proposed = False
        model, stop = None, None
        usage, blocks = {}, {}
        fragments = ToolFragments()
        for frame in frames:
            kind = frame["type"]
            if kind == "ping":
                continue
            if kind == "error":
                self._fail(frame)
            if stopped:
                raise ProviderError("schema_error")
            if kind == "message_start" and not seen:
                seen = True
                message = frame["message"]
                model, usage = message.get("model"), dict(message.get("usage") or {})
            elif not seen:
                raise ProviderError("schema_error")
            elif kind == "content_block_start":
                index, block = frame["index"], frame["content_block"]
                if type(index) is not int or not 0 <= index < 64 or index in blocks:
                    raise ProviderError("schema_error")
                blocks[index] = block["type"]
                if block["type"] == "tool_use":
                    if block.get("input") not in ({}, None):
                        raise ProviderError("schema_error")
                    fragments.append(index, name=block["name"], identifier=block["id"])
                elif block["type"] == "text":
                    if block.get("text"):
                        yield ResponseEvent("response.text.delta", block["text"])
                elif block["type"] not in {"thinking", "redacted_thinking"}:
                    raise ProviderError("schema_error")
            elif kind == "content_block_delta":
                index, delta = frame["index"], frame["delta"]
                tag = blocks.get(index)
                if tag == "tool_use" and delta["type"] == "input_json_delta":
                    fragments.append(index, arguments=delta["partial_json"])
                elif tag == "text" and delta["type"] == "text_delta":
                    yield ResponseEvent("response.text.delta", delta["text"])
                elif tag != "thinking" or delta["type"] not in {"thinking_delta", "signature_delta"}:
                    raise ProviderError("schema_error")
            elif kind == "content_block_stop":
                index = frame["index"]
                if blocks.pop(index) == "tool_use":
                    proposed = True
                    yield ResponseEvent("response.tool_call.proposed", fragments.pop(index, names))
            elif kind == "message_delta":
                if frame["delta"].get("stop_reason"):
                    stop = frame["delta"]["stop_reason"]
                usage.update(frame.get("usage") or {})
            elif kind == "message_stop" and not blocks:
                stopped = True
                yield from self._complete(model, usage, stop, proposed)
            else:
                raise ProviderError("schema_error")
