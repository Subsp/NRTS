"""Trusted task admission and registered transport for the B5 shadow runtime."""
import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from agent_runtime import write_json
from project_output import scratch_directory
from runtime_audit import canonical, digest

HERE = Path(__file__).resolve().parent
_REGISTRY = json.loads((HERE / "shadow-tool-contract.json").read_bytes())
_KNOWLEDGE = json.loads((HERE / "knowledge-contract.json").read_bytes())
REFERENCE_KEYS = ("kind", "id", "fingerprint")
DESCRIPTOR_FIELDS = (
    "projectInstanceId", "projectRevisionFingerprint", "issueScope", "synthetic",
    "knowledgeSequence", "registryFingerprint",
)
DEFAULT_BUDGET = dict(maxModelCalls=48, maxToolCalls=80, maxTokens=180000, maxWallTimeMs=240000, maxRetries=1)


class ShadowError(Exception):
    """A stable error suitable for an audit without retaining untrusted text."""
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def require(condition, code):
    if not condition:
        raise ShadowError(code)


def fields(value, names):
    require(type(value) is dict and set(value) == set(names), "shadow.schema")


def sha256_id(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def registry():
    return json.loads(canonical(_REGISTRY))


def descriptor(value):
    fields(value, DESCRIPTOR_FIELDS)
    require(sha256_id(value["projectInstanceId"]) and sha256_id(value["projectRevisionFingerprint"])
            and type(value["issueScope"]) is str and bool(value["issueScope"].strip())
            and type(value["knowledgeSequence"]) is int and value["knowledgeSequence"] >= 0
            and type(value["synthetic"]) is bool, "shadow.scope")
    require(value["registryFingerprint"] == digest(_REGISTRY), "shadow.contract_changed")
    return value


def verify_reference(value):
    fields(value, REFERENCE_KEYS)
    require(type(value["kind"]) is str and bool(value["kind"]) and len(value["kind"]) <= 64
            and sha256_id(value["id"]) and sha256_id(value["fingerprint"]), "shadow.reference")
    return value


@dataclass(frozen=True)
class TaskContract:
    """Only trusted application code creates the serialized contract."""
    _wire: bytes

    @classmethod
    def create(cls, bound_project, task_type, objective, *, scope, budget=None, input_refs=()):
        project = descriptor(bound_project)
        policy = _REGISTRY["tasks"].get(task_type) if type(task_type) is str else None
        require(policy is not None, "shadow.task_type")
        require(not policy["syntheticOnly"] or project["synthetic"], "shadow.real_read_only")
        require(type(scope) is str and bool(scope) and scope == project["issueScope"], "shadow.scope")
        require(type(objective) is str and 1 <= len(objective.strip()) <= 2048, "shadow.schema")
        require(budget is None or type(budget) is dict, "shadow.budget")
        limits = DEFAULT_BUDGET | (budget or {})
        fields(limits, DEFAULT_BUDGET)
        for key, value in limits.items():
            require(type(value) is int and (0 if key == "maxRetries" else 1) <= value
                    <= _REGISTRY["budgetCeilings"][key], "shadow.budget")
        require(type(input_refs) in (tuple, list) and len(input_refs) <= 16, "shadow.reference")
        references = [verify_reference(ref) for ref in input_refs]
        tools = [name for name, spec in _REGISTRY["tools"].items() if task_type in spec["allowedTaskTypes"]
                 and (project["synthetic"] or spec["sideEffectClass"] == "none")]
        contract = dict(
            taskId=digest({"nonce": uuid4().hex, "instance": project["projectInstanceId"]}),
            taskType=task_type, projectInstanceId=project["projectInstanceId"],
            projectRevisionFingerprint=project["projectRevisionFingerprint"], issueScope=scope, objective=objective,
            allowedToolIds=tools, allowedKnowledgeOperations=tools.copy(),
            forbiddenOperations=_REGISTRY["forbiddenOperations"], inputRefs=references,
            outputSchemaId=_REGISTRY["outputSchemaId"], stopConditions=[
                "validated_completion", "budget_exhausted", "cancelled", "provider_failed", "mutation_outcome_unknown"],
            taskPolicyId=_REGISTRY["taskPolicyId"], taskPolicyVersion=_REGISTRY["taskPolicyVersion"], **limits,
        )
        return cls(canonical(contract))

    def data(self):
        return json.loads(self._wire)

    @property
    def fingerprint(self):
        return digest(self.data())


class ToolGate:
    def __init__(self, contract):
        self._task = contract.data()

    def permit(self, name):
        require(type(name) is str and name in self._task["allowedToolIds"], "shadow.tool_denied")
        require(name in self._task["allowedKnowledgeOperations"], "shadow.tool_denied")
        return json.loads(canonical(_REGISTRY["tools"][name]))

    def schemas(self, names):
        return {name: {"inputSchema": self.permit(name)["inputSchema"],
                       "schema": schema_for(name)} for name in names}


def schema_for(name):
    spec = _REGISTRY["tools"][name]
    # Retain the existing closed Core schema and the exact local definitions it references.
    defs = _KNOWLEDGE["$defs"] | _REGISTRY.get("localSchemas", {})
    visited = {}

    def include(key):
        if key not in visited:
            visited[key] = defs[key]
            traverse(defs[key])

    def traverse(node):
        if isinstance(node, dict):
            reference = node.get("$ref")
            if reference:
                include(reference.removeprefix("#/$defs/"))
            for value in node.values():
                traverse(value)
        elif isinstance(node, list):
            for child in node:
                traverse(child)

    include(spec["inputSchema"])
    return json.loads(canonical({"$ref": "#/$defs/" + spec["inputSchema"], "$defs": visited}))


class CoreBridge:
    """Invoke an installed Core command with data packets, outside every formal project."""
    def __init__(self, root, *, executable=None, command="--shadow-query"):
        self._root = Path(root).resolve(strict=True)
        self._binary = Path(executable or HERE.parent / "NRTS.exe").resolve(strict=True)
        self._command = command

    def _request(self, packet, timeout):
        with tempfile.TemporaryDirectory(prefix="nrts-b5-", dir=scratch_directory()) as temp:
            request, result = (Path(temp) / n for n in ("in.json", "out.json"))
            write_json(request, packet)
            try:
                subprocess.run([str(self._binary), self._command, str(self._root), str(request), str(result)],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=timeout, check=False)
            except subprocess.TimeoutExpired as error:
                raise ShadowError("shadow.tool_timeout") from error
            if not result.is_file() or result.stat().st_size > 1024 * 1024:
                raise ShadowError("shadow.receipt_unavailable")
            try:
                value = json.loads(result.read_bytes())
            except (ValueError, OSError) as error:
                raise ShadowError("shadow.receipt_unavailable") from error
            require(type(value) is dict, "shadow.receipt_unavailable")
            if value.get("ok") is not True:
                raise ShadowError(value.get("code", "shadow.receipt_unavailable"))
            return value

    def describe(self, timeout=15):
        return descriptor(self._request({"kind": "describe"}, timeout).get("value"))

    def invoke(self, task, operation, arguments, run_id, call_id, sequence, timeout):
        value = self._request(
            dict(kind="invoke", toolId=operation, arguments=arguments, agentRunId=run_id, toolCallId=call_id,
                 knowledgeSequence=sequence, **{k: task[k] for k in
                     ("taskType", "projectInstanceId", "projectRevisionFingerprint", "issueScope")}), timeout)
        return value["result"]
