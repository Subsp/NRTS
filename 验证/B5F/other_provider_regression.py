"""Provider-specific mock wire, endpoint and capability regressions."""
from dataclasses import replace
from pathlib import Path
from threading import Event
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model_provider_regression import MODEL, TASK_TYPE, expected, profile, request
from provider_wire_fixture import anthropic_reply, compatible_reply, responses_reply, tool_blocks
from anthropic_provider import AnthropicMessagesAdapter, AnthropicOptions
from compatible_provider import CompatibleOptions, LocalModelAdapter, LocalModelProfile, OpenAICompatibleAdapter
from model_provider import ProviderRegistry
from responses_provider import OpenAIResponsesAdapter, ResponsesOptions
from vendor_transport import EndpointProfile

TOOLS = ({"toolId": "project.snapshot", "schema": {"type": "object"}},)


def route(adapter, name, **patch):
    reg = ProviderRegistry()
    conf = replace(profile(name, adapter), **patch)
    reg.register(conf, adapter)
    return reg.resolve(name, conf.model_id, conf.reasoning_effort, TASK_TYPE)


def anthropic():
    calls = []
    def send(payload, timeout, cancel, key, api_version):
        calls.append(key)
        assert api_version == "2026-10-21" and payload["max_tokens"] == 100 and timeout == 3000
        assert "reasoning" not in payload and "If replying with text" in payload["system"]
        if payload["stream"]:
            return tool_blocks()
        return anthropic_reply('{"answer":"anthropic"}', model=MODEL, usage={"input_tokens":8,"output_tokens":5})
    r = route(AnthropicMessagesAdapter(send), "anthropic")
    response = r.complete(request())
    assert response.structured_output == {"answer":"anthropic"} and response.total_tokens==13
    action = r.complete(request(stream=True, tool_schemas=TOOLS))
    assert action.proposals[0]["toolId"]=="project.snapshot" and action.proposals[0]["arguments"]=={"scope":"fixture"}
    assert action.total_tokens == 9 and action.actual_model is None
    assert calls == ["request-1", "request-1"]  # Explicit second dispatch, no retry by transport.
    closed = route(AnthropicMessagesAdapter(send, AnthropicOptions(json_text_fallback=False)), "plain")
    expected("capability_unsupported", lambda: closed.complete(request()))
    for error, code in (("authentication_error","auth_required"),("rate_limit_error","rate_limited"),
                        ("overloaded_error","rate_limited"),("timeout_error","timeout")):
        failure = route(AnthropicMessagesAdapter(lambda *args: {"type":"error","error":{"type":error}}), "failure")
        expected(code, lambda: failure.complete(request()))


def compatible():
    endpoint = EndpointProfile("mock-vendor", "https://provider.example/v1", "system:test-ref")
    def send(configured, payload, timeout, cancel, key):
        assert configured == endpoint and key == "request-1"
        assert payload["max_completion_tokens"] == 100 and payload["model"] == MODEL
        if not payload["stream"]:
            return compatible_reply('{"answer":"compatible"}') | {"endpoint": "http://192.168.0.1"}
        return [
            {"choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"id":"c1","type":"function","function":
                {"name":"nrts_tool_0","arguments":'{"scope":'}}]},"finish_reason":None}]},
            {"choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"function":{"arguments":'"fixture"}'}}]},
                         "finish_reason":"tool_calls"}]},
            {"choices":[],"usage":{"total_tokens":7}}]
    adapter=OpenAICompatibleAdapter(send, endpoint, MODEL, CompatibleOptions(request_stream_usage=True))
    selected=route(adapter,"compatible",endpoint_profile=endpoint.profile_id)
    result=selected.complete(request())
    assert result.structured_output=={"answer":"compatible"} and result.total_tokens is result.actual_model is None
    streamed=selected.complete(request(stream=True,tool_schemas=TOOLS))
    assert streamed.proposals[0]["arguments"]=={"scope":"fixture"} and streamed.total_tokens==7
    expected("model_not_allowed", lambda: route(adapter,"compatible",endpoint_profile="injected"))
    expected("model_not_allowed", lambda: route(adapter,"compatible",endpoint_profile=endpoint.profile_id,model_id="other"))
    for url in ("http://provider.example/v1","https://user@provider.example/v1","https://provider.local/v1",
                "https://192.168.1.15/v1","https://provider.example/v1?x=1","https://provider.example/path%2f"):
        expected("model_not_allowed", lambda: EndpointProfile("invalid",url))
    expected("model_not_allowed", lambda: EndpointProfile("bad","http://192.168.1.15:8000/v1",loopback=True))
    loopback=EndpointProfile("local", "http://127.0.0.1:9000/v1",loopback=True)
    local=LocalModelAdapter(LocalModelProfile(loopback,MODEL,"fixture-int8",8192,"fixture-backend"))
    assert local.capabilities.context_window==8192 and not local.capabilities.usage_reporting
    assert route(local,"local",endpoint_profile=loopback.profile_id).profile.model_id==MODEL
    expected("capability_unsupported", lambda: route(local,"local",endpoint_profile=loopback.profile_id).complete(request()))
    expected("model_not_allowed", lambda: LocalModelProfile(endpoint,MODEL))


def responses():
    attempts = []

    def disconnected(payload, timeout, cancel, request_id):
        attempts.append(request_id)
        assert payload["service_tier"] == "default"
        raise TimeoutError("Synthetic timeout")

    adapter=OpenAIResponsesAdapter(disconnected, options=ResponsesOptions(service_tier="default"))
    r=route(adapter,"responses")
    expected("timeout", lambda: r.complete(request()))
    assert attempts==["request-1"]
    stopped=Event()
    def cancel_after_dispatch(*args):
        stopped.set()
        return responses_reply('{"answer":"ignore"}')
    r=route(OpenAIResponsesAdapter(cancel_after_dispatch, options=ResponsesOptions()),"responses")
    expected("cancelled", lambda: r.complete(request(),stopped))
    assert stopped.is_set()
    expected("model_not_allowed",lambda: OpenAIResponsesAdapter(cancel_after_dispatch,options=ResponsesOptions(version=3)))


if __name__ == "__main__":
    for case in (anthropic, compatible, responses):
        case()
        print("PASS " + case.__name__)
