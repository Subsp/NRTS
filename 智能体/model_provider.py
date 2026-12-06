"""Model turns are data. The Shadow runtime alone runs tool proposals."""
from copy import deepcopy
from dataclasses import dataclass
import json
import re
from threading import Event
from time import monotonic

from proposal_io import mismatch
from runtime_audit import digest


ERRORS = frozenset("auth_required model_unavailable model_not_allowed rate_limited timeout transport_error "
                   "schema_error output_limit cancelled usage_unavailable identity_unverified "
                   "capability_unsupported".split())
IDENTIFIER = re.compile(r"[A-Za-z0-9_.:/-]{1,120}\Z")
MAX_OUTPUT_BYTES = 256 * 1024
MAX_EVENTS = 8192


class ProviderError(Exception):
    def __init__(self, code):
        self.code = "provider." + (code if code in ERRORS else "transport_error")
        super().__init__(self.code)


@dataclass(frozen=True)
class Capabilities:
    profile_id: str
    tool_loop_ownership: str
    structured_output: bool = False
    text_schema_fallback: bool = False
    streaming: bool = False
    tool_call_proposals: bool = False
    image_input: bool = False
    audio_input: bool = False
    context_window: int | None = None
    max_output_tokens: int | None = None
    reasoning_effort_control: bool = False
    usage_reporting: bool = False
    model_identity_reporting: bool = False
    cancellation: bool = False
    conversation_state: str = "stateless"
    idempotency: bool = False


@dataclass(frozen=True)
class ProviderProfile:
    provider_id: str
    provider_kind: str
    provider_version: str
    transport: str
    auth_mode: str
    model_id: str
    model_family: str | None
    reasoning_effort: str | None
    endpoint_profile: str
    capability_profile_id: str
    model_policy_id: str
    model_policy_version: int
    usage_budget_id: str
    enabled: bool
    approved_for_tasks: tuple[str, ...]


@dataclass(frozen=True)
class TurnRequest:
    request_id: str
    task_id: str
    agent_run_id: str
    model_id: str
    reasoning_effort: str | None
    system_instructions: str
    messages: tuple[dict, ...]
    tool_schemas: tuple[dict, ...]
    response_schema: dict | None
    max_output_tokens: int
    timeout_ms: int
    stream: bool
    metadata: dict


@dataclass(frozen=True)
class ResponseEvent:
    kind: str
    data: object = None


@dataclass(frozen=True)
class TurnResult:
    text: str
    structured_output: object
    proposals: tuple[dict, ...]
    total_tokens: int | None
    actual_model: str | None
    model_identity_status: str
    usage_status: str


class ProviderRegistry:
    """Trusted host code registers adapters and exact model/effort profiles."""

    def __init__(self):
        self._entries = {}

    def register(self, profile, adapter):
        capabilities = adapter.capabilities
        if (profile.capability_profile_id != capabilities.profile_id
                or getattr(adapter, "bound_endpoint_id", profile.endpoint_profile) != profile.endpoint_profile
                or getattr(adapter, "bound_model_id", profile.model_id) != profile.model_id
                or (profile.provider_kind, capabilities.tool_loop_ownership) not in {
                    ("model_turn_provider", "nrts_runtime"), ("agent_harness_provider", "provider_harness")}
                or profile.auth_mode not in {"chatgpt_managed", "api_key", "local_no_auth", "other_managed_auth"}
                or type(profile.approved_for_tasks) is not tuple
                or (profile.enabled and not profile.approved_for_tasks)
                or not all(isinstance(key, str) and IDENTIFIER.fullmatch(key) for key in (
                    profile.provider_id, profile.provider_version, profile.model_id,
                    profile.endpoint_profile, profile.capability_profile_id, profile.model_policy_id,
                    profile.usage_budget_id))
                or any(s in profile.endpoint_profile for s in (":", "/", "!"))):
            raise ProviderError("model_not_allowed")
        key = (profile.provider_id, profile.model_id, profile.reasoning_effort)
        if key in self._entries:
            raise ProviderError("model_not_allowed")
        self._entries[key] = (profile, capabilities, adapter)

    def resolve(self, provider_id, model_id, reasoning_effort, task_type, *, mode="model_turn"):
        entry = self._entries.get((provider_id, model_id, reasoning_effort))
        if entry is None:
            raise ProviderError("model_unavailable")
        profile, capabilities, adapter = entry
        expected = {"model_turn": "nrts_runtime", "agent_harness": "provider_harness"}.get(mode)
        if not profile.enabled or task_type not in profile.approved_for_tasks:
            raise ProviderError("model_not_allowed")
        if capabilities.tool_loop_ownership != expected:
            raise ProviderError("capability_unsupported")
        return ProviderRoute(profile, capabilities, adapter, task_type)


def _unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return value


def _reject_constant(value):
    raise ValueError("Nonfinite JSON value")


def strict_json(value):
    return json.loads(value, object_pairs_hook=_unique_object, parse_constant=_reject_constant)


def _output_size(value):
    try:
        return len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    except (TypeError, ValueError, RecursionError):
        raise ProviderError("schema_error") from None


@dataclass(frozen=True)
class ProviderRoute:
    profile: ProviderProfile
    capabilities: Capabilities
    adapter: object
    task_type: str

    def complete(self, request, cancel=None):
        if (request.model_id, request.reasoning_effort) != (self.profile.model_id, self.profile.reasoning_effort):
            raise ProviderError("model_not_allowed")
        caps = self.capabilities
        if (request.stream and not caps.streaming
                or request.tool_schemas and not caps.tool_call_proposals
                or request.response_schema is not None and not (caps.structured_output or caps.text_schema_fallback)
                or request.reasoning_effort is not None and not caps.reasoning_effort_control
                or any(message.get("type") == "image" for message in request.messages) and not caps.image_input
                or any(message.get("type") == "audio" for message in request.messages) and not caps.audio_input):
            raise ProviderError("capability_unsupported")
        if (type(request.max_output_tokens) is not int or request.max_output_tokens <= 0
                or caps.max_output_tokens is not None and request.max_output_tokens > caps.max_output_tokens):
            raise ProviderError("output_limit")
        if type(request.timeout_ms) is not int or request.timeout_ms <= 0:
            raise ProviderError("timeout")
        cancel = cancel if cancel is not None else Event()
        if cancel.is_set():
            raise ProviderError("cancelled")
        try:
            return self._collect(request, cancel)
        except ProviderError:
            raise
        except TimeoutError:
            raise ProviderError("timeout") from None
        except PermissionError:
            raise ProviderError("auth_required") from None
        except (OSError, EOFError):
            raise ProviderError("transport_error") from None
        except (TypeError, ValueError, KeyError, AttributeError, RecursionError):
            raise ProviderError("schema_error") from None

    def _collect(self, request, cancel):
        deadline = monotonic() + request.timeout_ms / 1000
        events = iter(self.adapter.events(deepcopy(request), cancel))
        try:
            return self._read_events(events, request, cancel, deadline)
        finally:
            close = getattr(events, "close", None)
            if close:
                close()

    def _read_events(self, events, request, cancel, deadline):
        started = finished = False
        text = []
        proposals = []
        structured = total = identity = None
        size = 0
        for count, event in enumerate(events, 1):
            if cancel.is_set():
                raise ProviderError("cancelled")
            if monotonic() >= deadline:
                raise ProviderError("timeout")
            if count > MAX_EVENTS:
                raise ProviderError("output_limit")
            if not isinstance(event, ResponseEvent) or finished:
                raise ProviderError("schema_error")
            kind, data = event.kind, event.data
            if not started and kind != "response.started":
                raise ProviderError("schema_error")
            if kind == "response.started" and not started:
                started = True
            elif kind == "response.text.delta" and isinstance(data, str):
                size += len(data.encode("utf-8"))
                text.append(data)
            elif (kind == "response.structured_output" and structured is None and isinstance(data, dict)
                  and self.capabilities.structured_output):
                structured = deepcopy(data)
                size += _output_size(data)
            elif kind == "response.tool_call.proposed":
                if (not request.tool_schemas or not self.capabilities.tool_call_proposals
                        or type(data) is not dict or set(data) != {"toolId", "arguments", "requestId"}
                        or type(data["arguments"]) is not dict
                        or any(not isinstance(data[k], str) or not IDENTIFIER.fullmatch(data[k])
                               for k in ("toolId", "requestId"))):
                    raise ProviderError("schema_error")
                proposals.append(deepcopy(data))
                size += _output_size(data)
            elif (kind == "response.usage" and total is None and self.capabilities.usage_reporting
                  and type(data) is int and data >= 0):
                total = data
            elif kind == "response.completed" and isinstance(data, dict):
                reported = data.get("actualModel")
                if self.capabilities.model_identity_reporting and isinstance(reported, str) and IDENTIFIER.fullmatch(reported):
                    identity = reported
                finished = True
            elif kind == "response.failed":
                raise ProviderError(data if isinstance(data, str) else "transport_error")
            elif kind == "response.cancelled":
                raise ProviderError("cancelled")
            else:
                raise ProviderError("schema_error")
            if size > MAX_OUTPUT_BYTES:
                raise ProviderError("output_limit")
        if not finished:
            raise ProviderError("transport_error")
        if cancel.is_set():
            raise ProviderError("cancelled")
        if monotonic() >= deadline:
            raise ProviderError("timeout")
        combined = "".join(text)
        if request.response_schema is not None and not proposals:
            if structured is None and self.capabilities.text_schema_fallback:
                try:
                    structured = strict_json(combined)
                except ValueError:
                    raise ProviderError("schema_error") from None
            if mismatch(structured, request.response_schema, "response"):
                raise ProviderError("schema_error")
        return TurnResult(combined, structured, tuple(proposals), total, identity,
                          "reported" if identity else "unknown", "reported" if total is not None else "unknown")


# The B5 Task Contract and action shapes remain independent of the selected provider.
_STRING = {"type": "string"}
_PLAN = {"type": "object", "properties": {"plan": {"type": "array", "items": _STRING}}, "required": ["plan"]}
# Tool arguments go to ToolGate and its existing closed per-tool schema, including denied proposals.
_FINISH = {"type": "object", "properties": {"finish": {"type": "boolean", "enum": [True]}}, "required": ["finish"]}
_ACTION = {"anyOf": [
    _FINISH,
    {"type": "object", "properties": {"toolId": _STRING, "arguments": {"type": "object", "required": [],
      "properties": {}}, "requestId": _STRING}, "required": ["toolId", "arguments", "requestId"]},
]}


class ShadowModelSession:
    def __init__(self, route, contract, run_id, gate, cancel):
        task = contract.data()
        if route.task_type != task["taskType"] or route.capabilities.tool_loop_ownership != "nrts_runtime":
            raise ProviderError("model_not_allowed")
        self.route = route
        self.provider_id = route.profile.provider_id
        self.requested_model = route.profile.model_id
        self._effort = route.profile.reasoning_effort
        self._gate = gate
        self._task_id = task["taskId"]
        self._contract_fingerprint = contract.fingerprint
        self._run_id = run_id
        self._cancel = cancel
        self._count = 0

    def next_action(self, frame, *, timeout_seconds, max_tokens):
        from shadow_runtime import ProviderFailure, ProviderReply

        self._count += 1
        is_plan = frame["phase"] == "plan"
        schema = _PLAN if is_plan else _ACTION
        names = () if is_plan or not self.route.capabilities.tool_call_proposals else frame["plan"]
        try:
            tools = tuple({"toolId": name, **shape} for name, shape in self._gate.schemas(names).items())
            # A native function call may replace the finish envelope. The gate
            # still owns the schema of its arguments after the provider returns.
            transport_schema = _PLAN if is_plan else _FINISH if tools else None
            max_output = self.route.capabilities.max_output_tokens
            request = TurnRequest(
                request_id=digest([self._run_id, self._count]), task_id=self._task_id, agent_run_id=self._run_id,
                model_id=self.requested_model, reasoning_effort=self._effort, system_instructions=frame["systemPolicy"],
                messages=({"role": "user", "type": "text", "content": json.dumps(frame, ensure_ascii=False)},),
                tool_schemas=tools, response_schema=transport_schema,
                max_output_tokens=min(max_tokens, max_output) if max_output is not None else max_tokens,
                timeout_ms=int(timeout_seconds * 1000), stream=False,
                metadata={"taskContractFingerprint": self._contract_fingerprint, "phase": frame["phase"]})
            result = self.route.complete(request, self._cancel)
            if result.actual_model is not None and result.actual_model != self.requested_model:
                raise ProviderError("identity_unverified")
            if len(result.proposals) > 1 or result.proposals and (is_plan or result.structured_output is not None):
                raise ProviderError("schema_error")
            action = result.proposals[0] if result.proposals else result.structured_output
            if action is None and not is_plan and self.route.capabilities.text_schema_fallback:
                action = strict_json(result.text)
            if not is_plan and type(action) is dict and type(action.get("arguments")) is dict:
                envelope = {**action, "arguments": {}}
            else:
                envelope = action
            if mismatch(envelope, schema, "action"):
                raise ProviderError("schema_error")
            return ProviderReply(action, result.total_tokens, result.actual_model)
        except (ProviderError, ValueError) as error:
            code = error.code if isinstance(error, ProviderError) else "provider.schema_error"
            # A timeout or disconnect has unknown dispatch state under this offline prototype.
            raise ProviderFailure(code=code) from None
