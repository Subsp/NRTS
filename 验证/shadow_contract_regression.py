"""B5-A contract admission and released read-only tool perimeter."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "智能体"))

from shadow_contract import CoreBridge, ShadowError, TaskContract, ToolGate, registry
from knowledge_core_regression import fixture, official


def deny(code, call):
    try:
        call()
    except ShadowError as error:
        assert error.code == code, (error.code, code)
    else:
        raise AssertionError("accepted " + code)


def run(work, binary):
    project, _, _ = fixture(work)
    bridge = CoreBridge(project, executable=binary)
    original = official(project)
    bound = bridge.describe()
    assert not bound["synthetic"] and not (project / ".nrts").exists()
    opts = dict(scope=bound["issueScope"])
    start = lambda kind, **kw: TaskContract.create(bound, kind, "Read fixture metadata.", **(opts | kw))
    deny("shadow.task_type", lambda: start("unknown"))
    deny("shadow.scope", lambda: start("read_only_investigation", scope=""))
    deny("shadow.real_read_only", lambda: start("candidate_preview"))
    deny("shadow.budget", lambda: start("read_only_investigation", budget={"maxRetries": 3}))
    deny("shadow.schema", lambda: start("read_only_investigation", budget={"maxCalls": 4}))
    task = start("read_only_investigation")
    echo = task.data()
    echo["allowedToolIds"].append("Project.EditPart")
    echo["maxToolCalls"] += 900
    assert task.data()["maxToolCalls"] < echo["maxToolCalls"]
    assert "Project.EditPart" not in task.data()["allowedToolIds"]
    gate = ToolGate(task)
    assert all(spec["projectScopeRequired"] for spec in registry()["tools"].values())
    for alias in ["Project.EditPart", "project.commit", "decision.request.create", "evidence.register"]:
        deny("shadow.tool_denied", lambda: gate.permit(alias))
    invoke = lambda data, spec="project.snapshot", binding=None: bridge.invoke(
        binding or task.data(), spec, data, "a"*64, "b"*64, bound["knowledgeSequence"], 12)
    assert invoke({"scope": "fixture"})["value"]["scope"] == "fixture"
    deny("knowledge.schema", lambda: invoke({"actorType": "human"}))
    deny("shadow.scope", lambda: invoke({"scope": "other"}))
    deny("shadow.scope", lambda: invoke({}, binding=task.data() | {"projectInstanceId": "f"*64}))
    deny("shadow.stale", lambda: invoke({}, binding=task.data() | {"projectRevisionFingerprint": "f"*64}))
    deny("shadow.tool_denied", lambda: invoke({}, "project.commit"))
    deny("shadow.real_read_only", lambda: invoke({}, "issue.open", task.data() | {"taskType": "synthetic_integration_test"}))
    assert original == official(project) and not (project / ".nrts").exists()
    print("PASS B5-A immutable admission, closed native input, scope, and released read-only perimeter")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="b5-a-") as folder:
        run(Path(folder), Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "NRTS.exe")
