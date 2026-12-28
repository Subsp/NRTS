"""Run against a COPY of a real NRTS project. Never edit the source.

Windows:
  python 验证/camera_agent_acceptance.py --source E:/相机 --work D:/NRTS-test/camera --live
Without --live, performs native snapshot and safety tests only.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "智能体"))
from agent_workspace import Workspace, command

REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def link(path):
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0) & REPARSE)


def files(root):
    for folder, dirs, names in os.walk(root, followlinks=False):
        parent = Path(folder)
        dirs[:] = [d for d in dirs if not link(parent / d)]
        for name in names:
            p = parent / name
            if not link(p) and p.is_file():
                yield p


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest(root):
    return {str(p.relative_to(root)): digest(p) for p in files(root)}


def copy(root, target):
    target.mkdir()
    for p in files(root):
        dest = target / p.relative_to(root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest)


def locate(source):
    if (source / "对象.json").is_file():
        return source
    candidates = [p.parent for p in files(source) if p.name == "对象.json" and
                  (p.parent / "关系.json").is_file()]
    candidates = [p for p in candidates if not any(other != p and p.is_relative_to(other) for other in candidates)]
    if len(candidates) != 1:
        raise ValueError("未找到唯一 NRTS 工程根。请以 --source 指定具体根目录：" + str(candidates))
    return candidates[0]


def run(source, work, live, scope):
    source = locate(source.resolve())
    work = work.resolve()
    if work.is_relative_to(source) or source.is_relative_to(work) or work.is_relative_to(REPO):
        raise ValueError("测试输出须为工程和仓库之外的新目录")
    if link(source):
        raise ValueError("源工程根不能是链接或重解析点")
    work.mkdir(parents=True, exist_ok=False)
    snapshot = manifest(source)
    report = {"source": str(source), "sourceFiles": len(snapshot), "live": live,
              "status": "failed", "tests": [], "dimensions": []}
    target = work / "project-copy"
    try:
        copy(source, target)
        if manifest(target) != snapshot:
            raise AssertionError("副本与原件哈希不一致")
        before = manifest(target)
        first = command(target, scope or "", "snapshot")
        report["snapshot"] = first
        actual_scope = first["scope"]
        try:
            command(target, actual_scope, "commit")
        except ValueError:
            report["tests"].append("unknown write command rejected")
        else:
            raise AssertionError("unexpected write command accepted")
        try:
            command(target, actual_scope, "snapshot", revision="not-the-current-revision")
        except ValueError:
            report["tests"].append("stale revision rejected")
        else:
            raise AssertionError("stale revision accepted")
        if live:
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            tools = work / "agent-tools.json"
            subprocess.run([str(REPO/"NRTS.exe"), "--agent-tools", str(tools)], check=True, timeout=60)
            available = json.loads(tools.read_text(encoding="utf-8-sig"))
            if not available.get("codex"):
                raise ValueError("本地 Codex 不可用")
            env["TOPOLOGY_CODEX"] = available["codex"]
            log = work / "live-build.jsonl"
            stderr = work / "live-build.stderr.txt"
            with log.open("wb") as out, stderr.open("wb") as err:
                proc = subprocess.run([available.get("python") or sys.executable,
                    str(REPO/"智能体"/"layer_build.py"), "--project", str(target),
                    "--scope", actual_scope, "--update"], env=env, stdout=out, stderr=err)
            events = [json.loads(line) for line in log.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
            paths = [event["result"] for event in events if event.get("result")]
            if proc.returncode or not paths:
                raise RuntimeError("生成失败，查看 live-build 日志")
            result = json.loads(Path(paths[-1]).read_text(encoding="utf-8-sig"))
            report["manifest"] = paths[-1]
            report["generationErrors"] = result.get("errors", [])
            for dimension in result["dimensions"]:
                path = dimension.get("path")
                if not path:
                    continue
                archive = Path(path)
                w = Workspace(archive)
                state = w.current()
                check = w.validate(state["selected"])
                if not check["valid"]:
                    raise AssertionError("工作区选择未通过真实内核")
                revision = state["revision"]
                try:
                    w.patch(revision - 1, [], [])
                except ValueError:
                    pass
                else:
                    raise AssertionError("旧工作区修订号被接受")
                try:
                    w.patch(revision, ["__unknown__"], [])
                except ValueError:
                    pass
                else:
                    raise AssertionError("非法候选被接受")
                report["dimensions"].append({"dimension": dimension["id"], "archive": path,
                    "candidates": len(w.rows), "selected": len(state["selected"]),
                    "rejected": state.get("rejected", {}), "reviews": len(w.report.get("agentSemanticReviews", [])),
                    "conflicts": len(w.report.get("agentConflictReviews", [])),
                    "deferred": len(w.report.get("deferred", []))})
            if result.get("failed") or result.get("errors") or not report["dimensions"]:
                raise RuntimeError("真实工程生成或核验未全部完成；保留部分结果")
        if manifest(target) != before:
            raise AssertionError("只读 Agent 流程修改了副本工程")
        report["tests"].append("project copy unchanged")
        report["status"] = "passed"
    except Exception as exc:
        report["error"] = str(exc)
    finally:
        unchanged = manifest(source) == snapshot
        report["originalUnchanged"] = unchanged
        if not unchanged:
            report["status"] = "failed"
            report["error"] = "原工程文件清单或哈希发生变化；停止后续操作"
        (work / "acceptance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(work / "acceptance.json")
    return int(report["status"] != "passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("E:/相机"))
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--scope", default="")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    sys.exit(run(args.source, args.work, args.live, args.scope))
