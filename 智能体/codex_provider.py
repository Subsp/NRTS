"""Replay-only Codex App Server turn projection. No subprocess or network turn path."""
from copy import deepcopy

from model_provider import Capabilities, ProviderError, ResponseEvent


class CodexProviderAdapter:
    capabilities = Capabilities("codex_chatgpt/offline-1", "provider_harness",
                                structured_output=True, text_schema_fallback=True, streaming=True,
                                reasoning_effort_control=True, conversation_state="provider_thread")

    def __init__(self, transcripts):
        # Transcript input is intentionally finite and pre-recorded. No RPC client
        # is accepted here. Discovery is a separate command surface.
        self._transcripts = deepcopy(transcripts)

    def events(self, request, cancel):
        record = self._transcripts.get(request.request_id)
        if record is None:
            raise ProviderError("transport_error")
        if record["binding"] != (request.task_id, request.agent_run_id, request.model_id):
            raise ProviderError("schema_error")
        thread_id, turn_id = record["threadId"], record["turnId"]
        seen_start = seen_completion = False
        streamed_items = set()
        # App Server reports usage for a harness and may contain internal turns.
        # Neither these counters nor the requested/thread model identify one inference.
        for frame in record["frames"]:
            if cancel.is_set():
                raise ProviderError("cancelled")
            if not isinstance(frame, dict):
                raise ProviderError("schema_error")
            method = frame["method"]
            params = frame["params"]
            if params.get("threadId") != thread_id:
                raise ProviderError("schema_error")
            event_turn = params.get("turn", {}).get("id") if method in {"turn/started", "turn/completed"} else params.get("turnId")
            if event_turn != turn_id or seen_completion:
                raise ProviderError("schema_error")
            if method == "turn/started" and not seen_start:
                seen_start = True
                yield ResponseEvent("response.started")
            elif not seen_start:
                raise ProviderError("schema_error")
            elif method == "item/agentMessage/delta":
                streamed_items.add(params["itemId"])
                yield ResponseEvent("response.text.delta", params["delta"])
            elif method in {"item/started", "item/completed"}:
                item = params["item"]
                if item["type"] not in {"agentMessage", "userMessage", "reasoning", "plan"}:
                    raise ProviderError("capability_unsupported")
                if (method == "item/completed" and item["type"] == "agentMessage"
                        and item["id"] not in streamed_items):
                    yield ResponseEvent("response.text.delta", item["text"])
            elif method in {"thread/tokenUsage/updated", "model/rerouted", "model/verification",
                            "item/reasoning/summaryTextDelta", "item/reasoning/textDelta",
                            "item/reasoning/summaryPartAdded", "turn/plan/updated"}:
                continue
            elif method == "turn/completed":
                seen_completion = True
                status = params["turn"]["status"]
                if status == "completed":
                    yield ResponseEvent("response.completed", {})
                elif status == "interrupted":
                    yield ResponseEvent("response.cancelled")
                else:
                    yield ResponseEvent("response.failed", "transport_error")
            else:
                # This includes native approval, dynamic tools, and any unknown protocol event.
                raise ProviderError("capability_unsupported")
