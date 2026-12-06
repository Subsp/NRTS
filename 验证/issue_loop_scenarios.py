"""End-to-end cross-check of investigation and quality-based repair on local fixtures."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


ENGINE = "loop-diag-deterministic-model"
MECHANICAL = "机械"
CASES = ("idle", "blocked", "gain")
FORWARD = "试验工况驱动端的驱动面直接把扭矩传给输出端的输出面。"
REVERSE_UNCERTAIN = "试验工况未验证输出端的输出面向驱动端的驱动面反向传递扭矩。"
REVERSE_REFUTED = "试验工况禁止输出端的输出面向驱动端的驱动面反向传递扭矩。"


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def records(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def backend(source_args):
    folder = Path.cwd()
    task = json.loads(sys.stdin.buffer.read().decode("utf-8").splitlines()[-1])
    contract = read(folder / "agent-task.json")
    kind = contract["taskType"]
    catalog = read(folder / "来源清单.json")
    project = Path(catalog["projectRoot"])
    case = project.parent.name
    docs = {d["id"]: Path(d["file"]).stem for d in catalog["documents"]}
    by_name = {name: doc for doc, name in docs.items()}
    args = next(a for a in source_args if a.startswith("mcp_servers.literature.args="))
    args = json.loads(args.split("=", 1)[1])
    with subprocess.Popen([sys.executable, "-B", *args], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as reader:
        number = 0

        def tool(doc, start, end):
            nonlocal number
            number += 1
            request = {"jsonrpc": "2.0", "id": number, "method": "tools/call",
                       "params": {"name": "read_text", "arguments": {"doc": doc, "start": start, "end": end}}}
            reader.stdin.write((json.dumps(request) + "\n").encode("utf-8"))
            reader.stdin.flush()
            result = json.loads(reader.stdout.readline())
            assert result["id"] == number and not result["result"].get("isError"), result
            return json.loads(result["result"]["content"][0]["text"])

        def proof(reading, line, identifier, roles=(), version=None, scoped=False):
            row = {"id": identifier, "read_id": reading["read_id"],
                    "start": line, "end": line,
                    "text": reading["text"].split("\n")[line - reading["start"]],
                    "observation": "合成夹具原文", "roles": list(roles)}
            if scoped:
                row["versionScope"] = version
            return row

        if kind == "read_documents":
            assessments = []
            for requested in task["任务"]:
                doc = requested["doc"]
                name = docs[doc]
                count = 2 if name == "relation" else 1
                evidence = tool(doc, 1, count)
                if name == "relation":
                    entries = [proof(evidence, i, f"line-{i}", ["传力路径", "工况"], scoped=True) for i in (1, 2)]
                else:
                    version = "v1" if name == "version-a" else "v2"
                    entries = [proof(evidence, 1, "version", version={
                        "component": "机架", "revision": version, "anchor": "version"}, scoped=True)]
                for dimension in requested["dimensions"]:
                    active = dimension == MECHANICAL
                    assessments.append({"doc": doc, "dimension": dimension, "read_id": evidence["read_id"],
                                        "finding": "有关" if active else "未发现相关内容", "note": "",
                                        "evidence": entries if active else []})
            response = {"assessments": assessments}
        elif kind == "synthesize_topology":
            assert task["dimension"] == MECHANICAL
            refs = {docs[r["doc"]]: {p["id"].split("-", 1)[1]: p["id"] for p in r["evidence"]}
                    for r in task["readings"]}
            start = ("@id:drive", "驱动面")
            end = ("@id:output", "输出面")

            def edge(source, target, line):
                return {"a": source[0], "ap": source[1], "b": target[0], "bp": target[1],
                        "name": "传力传动", "dimension": MECHANICAL, "direction": "单向",
                        "scope": "rack", "relationType": "传力传动", "carrier": "扭矩", "via": "",
                        "basis": "文档明确说明装配或传力", "pathKind": "直接",
                        "variant": "确定", "condition": "试验工况", "claimLevel": "",
                        "reviewQuestion": "", "evidence": [refs["relation"][f"line-{line}"]]}

            response = {"evidence": [], "objects": [], "ports": [], "deferred": [],
                        "edges": [edge(start, end, 1)] + ([] if case == "idle" else [edge(end, start, 2)]),
                        "bindings": [{"owner": "@module", "bindingRole": "applicability",
                                      "evidence": [refs[name]["version"]]}
                                     for name in sorted(by_name) if name.startswith("version-")]}
        elif kind == "resolve_conflicts":
            reread = tool(by_name["relation"], 1, 2)
            answers = []
            for group, alternatives in task["groups"].items():
                labels = []
                for row in alternatives:
                    forward = row["a"] == "@id:drive"
                    verdict = "supported" if forward else "refuted" if case == "gain" else "uncertain"
                    labels.append({"key": row["key"], "verdict": verdict,
                                   "reason": "合成试验的直接证据",
                                   "evidence": [proof(reread, 1 if forward else 2, row["key"])]})
                answers.append({"group": group, "alternatives": labels})
            response = {"conflictReviews": answers}
        elif kind == "review_semantics":
            answers = []
            for row in task["claims"]:
                checked = []
                for i, original in enumerate(row["evidence"]):
                    first, last = original["start"], original["end"]
                    reread = tool(original["sourceId"], first, last)
                    checked.append(proof(reread, first, f"review-{i}"))
                answers.append({"key": row["key"], "verdict": "supported",
                                "reason": "逐条重新读取同一原件", "evidence": checked})
            response = {"semanticReviews": answers}
        elif kind == "repair_draft":
            by_doc = {Path(row["evidence"][0]["doc"]).stem: row["key"]
                      for row in task["rows"] if row["kind"] == "binding"}
            first = by_doc["version-a"]
            later = [key for name, key in sorted(by_doc.items()) if name != "version-a"]
            selected = set(task["selected"])
            out_of_range = sorted({"edge-0", "edge-1"} - set(task["allowed"]))[0]

            def proposal(add, remove, reason):
                return {"add": add, "remove": remove, "reason": reason}

            if first not in selected:
                proposals = [proposal([first], [], "回加先前版本，验证相斥仍被内核拒绝")]
            else:
                proposals = [
                    proposal([out_of_range], [], "试图加入未核验的竞争边"),
                    proposal([later[0]], [first], "用另一版本等数量替换"),
                    proposal(later, [first] if case == "gain" else [],
                             "以两条同版证据替代旧版本" if case == "gain" else "保留旧版本再加入新版本"),
                ]
            response = {"patches": proposals}
        else:
            raise AssertionError(f"unexpected task type: {kind}")
        reader.stdin.close()
        assert reader.wait(timeout=10) == 0
    save(folder / "proposal.json", response)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def snapshot(project):
    return {str(p.relative_to(project)): digest(p) for p in project.rglob("*") if p.is_file()}


def fixture(case, project):
    project.mkdir(parents=True)
    save(project / "对象.json", {"id": "rack", "name": "机架", "ports": []})
    save(project / "关系.json", {"edges": []})
    for name, identifier in (("驱动端", "drive"), ("输出端", "output")):
        folder = project / identifier
        folder.mkdir()
        save(folder / "对象.json", {"id": identifier, "name": name, "ports": []})
    reverse = REVERSE_REFUTED if case == "gain" else REVERSE_UNCERTAIN
    (project / "relation.txt").write_text(FORWARD + "\n" + reverse + "\n", encoding="utf-8")
    versions = {"version-a": "机架 v1：规范适用于此版本。"}
    if case != "idle":
        versions["version-b"] = "机架 v2：安装报告适用于此版本。"
    if case == "gain":
        versions["version-c"] = "机架 v2：装配记录也适用于此版本。"
    for name, text in versions.items():
        (project / (name + ".txt")).write_text(text + "\n", encoding="utf-8")


def execute(release, work):
    for file, expected in read(release / "发行清单.json")["files"].items():
        assert digest(release / file) == expected, f"release file fingerprint mismatch: {file}"
    sys.path.insert(0, str(release / "智能体"))
    import layer_build
    from agent_workspace import command
    work.mkdir(parents=True)
    real_popen, real_run = subprocess.Popen, subprocess.run
    script = Path(__file__).resolve()
    summaries = {}
    for case in CASES:
        base = work / case
        project = base / "project"
        fixture(case, project)
        baseline = snapshot(project)
        trace = []

        def route_backend(args, *other, **kwargs):
            if args[0] == ENGINE:
                args = [sys.executable, "-B", str(script), "--stub", *args[1:]]
            return real_popen(args, *other, **kwargs)

        def observe_native(args, *other, **kwargs):
            result = real_run(args, *other, **kwargs)
            if len(args) > 1 and args[1] == "--agent-command":
                request, response = map(Path, args[-2:])
                trace.append({"request": read(request), "response": read(response), "exit": result.returncode})
            return result

        with patch.dict(os.environ, {"TOPOLOGY_CODEX": ENGINE, "PYTHONIOENCODING": "utf-8"}), \
             patch("subprocess.Popen", new=route_backend), patch("subprocess.run", new=observe_native), \
             (base / "progress.jsonl").open("w", encoding="utf-8") as log, redirect_stdout(log):
            manifest = Path(layer_build.build(project, "", output=base / "drafts", workers=1))
        save(base / "native-queries.json", trace)
        report = read(manifest)
        assert not report["failed"] and not report["errors"], report
        archive = Path(next(d["path"] for d in report["dimensions"] if d["id"] == MECHANICAL))
        plan = read(archive)
        state = read(archive.parent / "agent-workspace.json")
        events = records(archive.parent / "agent-workspace-events.jsonl")
        candidates = {row["key"]: row for row in plan["selectionRows"]}
        tasks = Counter(read(p)["taskType"] for p in base.rglob("agent-task.json"))
        outcomes = [e["result"] for e in events if e["event"] == "repair_outcome"]
        messages = [e["message"] for e in events if e["event"] == "repair_rejected"]
        initial = next(e["selected"] for e in events if e["event"] == "initialized")
        others = {key for key, row in candidates.items() if row["kind"] == "binding"}
        all_validated = [e for e in trace if e["request"]["operation"] == "validate"]
        repair_prompt = archive.parent / "草稿修正-1/prompt.txt"
        allowed = json.loads(repair_prompt.read_text(encoding="utf-8").splitlines()[-1])["allowed"] if repair_prompt.exists() else []
        fresh_ids = set()
        for p in archive.parent.glob("独立核验-*/阅读记录.jsonl"):
            fresh_ids |= {e["read_id"] for e in records(p)}
        assert fresh_ids and set(r["verdict"] for r in plan["agentSemanticReviews"]) == {"supported"}
        assert all({p["read_id"] for p in r["evidence"]} <= fresh_ids and
                   not {p["read_id"] for p in r["evidence"]}.intersection(
                       p["read_id"] for p in candidates[r["key"]]["evidence"])
                   for r in plan["agentSemanticReviews"])
        assert state["validation"]["valid"] and snapshot(project) == baseline
        if case == "idle":
            assert not plan["agentConflictReviews"] and not state["rejected"]
            assert tasks["resolve_conflicts"] == tasks["repair_draft"] == state["revision"] == 0
        else:
            assert tasks["resolve_conflicts"] == 1 and tasks["repair_draft"] == 2
            assert len(plan["agentConflictReviews"]) == 1 and len(others) == (3 if case == "gain" else 2)
            assert len(state["rejected"]) == (2 if case == "gain" else 1)
            assert all("不同版本" in issue for issue in state["rejected"].values())
            assert any(e["response"].get("issues") == state["rejected"] for e in all_validated)
            assert "自动修正不能新增未核验的主张" in messages
            assert "自动修正未改善已核验主张覆盖或独立证据质量" in messages
            assert len([r for r in candidates.values() if r["kind"] == "edge" and r.get("conflictGroup")]) == 2
            assert any(e["event"] == "repair_rejected" and "未改善" in e["message"] for e in events)
            assert any(not o["applied"] and o["issues"] for o in outcomes)
            alternate = [r["key"] for r in candidates.values() if r["kind"] == "binding"
                         and Path(r["evidence"][0]["doc"]).stem == "version-b"][0]
            first = [r["key"] for r in candidates.values() if r["kind"] == "binding"
                     and Path(r["evidence"][0]["doc"]).stem == "version-a"][0]
            swapped = (set(initial) - {first}) | {alternate}
            # Read-only counterfactual. The automatic repair has already rejected
            # this equal-size patch and no counterfactual selection is published.
            equality = command(project, "rack", "validate", archive, state["baseRevision"], swapped)
            assert equality["valid"] and len(swapped) == len(initial) and swapped != set(initial)
            save(base / "equal-size-native-check.json", equality)
            if case == "blocked":
                assert plan["agentConflictReviews"][0]["status"] == "unresolved"
                assert state["revision"] == 0 and not any(o["applied"] for o in outcomes)
                assert not {r["key"] for r in candidates.values() if r["kind"] == "edge"} & set(state["selected"])
                assert len(allowed) == len(initial) + 1
                assert any(set(e["request"]["keys"]) == set(allowed) and not e["response"]["valid"]
                           for e in all_validated)
            else:
                choice = plan["agentConflictReviews"][0]
                assert choice["status"] == "recommended" and candidates[choice["selected"]]["a"] == "@id:drive"
                assert state["revision"] == 1 and len(state["selected"]) == len(initial) + 1
                assert len([o for o in outcomes if o["applied"]]) == 1
                assert choice["selected"] in state["selected"] and first not in state["selected"]
                assert set(state["rejected"]) <= set(state["selected"])
        summaries[case] = {
            "archive": str(archive.relative_to(work)),
            "modelTasks": dict(tasks),
            "competition": plan["agentConflictReviews"],
            "requestedBeforeNativeCheck": plan["agentSelectedKeys"],
            "initialAfterNativeCheck": initial,
            "automaticRepairAllowlist": allowed,
            "nativeIssues": state["rejected"],
            "repairRejections": messages,
            "repairOutcomes": outcomes,
            "equalSizeNativeValid": case != "idle",
            "workspaceRevision": state["revision"],
            "finalSelection": state["selected"],
            "projectHashesUnchanged": baseline,
            "nativeValidationRequests": len(all_validated),
        }
        save(base / "summary.json", summaries[case])
    save(work / "summary.json", summaries)
    for case, result in summaries.items():
        print(case, result["modelTasks"], "revision", result["workspaceRevision"],
              "native refusals", len(result["nativeIssues"]))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--stub":
        backend(sys.argv[2:])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--release", type=Path, required=True)
        parser.add_argument("--work", type=Path, required=True)
        options = parser.parse_args()
        execute(options.release.resolve(), options.work.resolve())
