import argparse
import json
from pathlib import Path

from .constraints import assess
from .kernel import Problem
from .reconcile import adopt_baseline, analyze
from .sources import annotate, ingest, search
from .store import Workspace, native_workspace
from .versions import Versions


def cli():
    p = argparse.ArgumentParser(description="NRTS SysML v2 local workspace")
    p.add_argument("workspace", type=Path)
    c = p.add_subparsers(dest="action", required=True)
    load_native = c.add_parser("native-load")
    load_native.add_argument("base", type=int)
    load_native.add_argument("files", type=Path, nargs="+")
    load_native.add_argument("--lock", action="append", default=[])
    load_native.add_argument("--pin-flow", action="append", default=[])
    replay = c.add_parser("native-simulate", help="Read-only replay of a flat state machine")
    replay.add_argument("base", type=int)
    replay.add_argument("machine")
    replay.add_argument("events", nargs="*")
    replay.add_argument("--max-steps", type=int, default=64)
    replay.add_argument("--path-budget", type=int, default=0, help="Survey up to 256 replay paths")
    replay.add_argument("--requirement", help="Qualified native requirement definition")
    replay.add_argument("--bindings", type=Path, help="Local JSON file mapping observation names to metrics")
    recheck = c.add_parser("materials-recheck", help="Re-read exact generated citations after a dependency edit")
    recheck.add_argument("base", type=int)
    recheck.add_argument("source")
    recheck.add_argument("sha256")
    recheck.add_argument("--apply", action="store_true")
    native_plan = c.add_parser("native-plan", help="Review a whole native revision before local publication")
    native_plan.add_argument("base", type=int)
    native_plan.add_argument("--diff", action="store_true")
    native_publish = c.add_parser("native-publish", help="Host only, publish a reviewed local revision")
    native_publish.add_argument("base", type=int)
    native_publish.add_argument("token")
    native_audit = c.add_parser("native-audit", help="Recheck local source records for this release")
    native_audit.add_argument("commit")
    native_recover = c.add_parser("native-recover", help="Recheck a local native commit into a new directory")
    native_recover.add_argument("commit")
    native_recover.add_argument("directory", type=Path)
    save_native = c.add_parser("native-export")
    save_native.add_argument("base", type=int)
    save_native.add_argument("directory", type=Path)
    for op in [
        "demo",
        "list",
        "check",
        "history",
        "analyze",
        "issues",
        "export",
        "serve",
        "patch",
        "import",
        "trace",
        "plan",
        "publish",
        "recover",
        "restore",
        "adopt",
        "read",
        "rebind",
    ]:
        sub = c.add_parser(op)
        if op in ("import", "patch", "publish", "plan", "restore", "adopt", "rebind"):
            sub.add_argument("base", type=int)
        if op in ("publish", "plan"):
            sub.add_argument("--ids", nargs="+", help="explicit element IDs; omitted = entire workspace")
        if op == "publish":
            sub.add_argument("token")
        if op in ("trace", "import", "adopt"):
            sub.add_argument("id")
        if op == "read":
            sub.add_argument("source")
            sub.add_argument("--keyword", default="")
            sub.add_argument("--offset", type=int, default=0)
        if op == "rebind":
            for field in ("issue", "id", "source", "sha256"):
                sub.add_argument(field)
            sub.add_argument("index", type=int)
            sub.add_argument("quote")
            sub.add_argument("reason")
        if op == "import":
            sub.add_argument("--large-design", action="store_true")
            sub.add_argument("--snapshot", action="store_true", help="Attach source for a native draft without creating legacy objects")
        if op == "recover":
            sub.add_argument("commit")
        if op in ("export", "import", "patch", "recover"):
            sub.add_argument("file", type=Path)
        if op == "patch":
            sub.add_argument("--preview", action="store_true")
        if op == "restore":
            sub.add_argument("target", type=int)
        if op == "serve":
            from . import agent_mode
            agent_mode.add_option(sub, default=None)
            sub.add_argument("--edit", action="store_true")
            sub.add_argument("--open", action="store_true")
            sub.add_argument("--library", type=Path, help="trusted project and source allowlist")
        if op in ("adopt", "patch", "restore"):
            sub.add_argument("reason")
    args = p.parse_args()
    op = args.action
    if op == "serve" and args.library is not None:
        from .library import Library
        from .web import serve
        if args.edit:
            raise Problem("library.scope", "cannot combine --library and --edit")
        library = Library(args.library, args.workspace)
        return serve(library.workspace(library.default), args.open, library=library, local=args.agent=="local")
    if op == "serve" and args.agent == "codex":
        raise Problem("agent.scope", "联网对话需要授权的工程清单。请使用 nrts.launcher 或指定 --library。")
    w = Workspace(args.workspace, "user", read_only=(op == "serve" and not args.edit))
    from . import native
    if op == "native-load":
        return native.load(w, args.base, args.files, args.lock, args.pin_flow)
    if op == "native-simulate":
        from .state_machine import simulate
        bindings = None
        if args.bindings is not None:
            if args.bindings.stat().st_size > 32768:
                raise Problem("trace.bindings", "file too large")
            try:
                bindings = json.loads(args.bindings.read_text("utf-8-sig"))
            except ValueError as exc:
                raise Problem("trace.bindings", "invalid observation mapping") from exc
        return simulate(w, args.base, args.machine, args.events, args.max_steps,
                        requirement=args.requirement, bindings=bindings, path_budget=args.path_budget)
    if op == "materials-recheck":
        from .materials import recheck
        return recheck(w, args.base, args.source, args.sha256, preview=not args.apply)
    if op in ("native-plan", "native-publish", "native-audit", "native-recover"):
        from .native_versions import NativeVersions
        versions = NativeVersions(w)
        if op == "native-plan":
            return versions.plan(args.base, diff=args.diff)
        if op == "native-publish":
            return dict(commit=versions.publish(args.base, args.token))
        if op == "native-audit":
            return versions.audit(args.commit)
        return versions.export(args.commit, args.directory)
    if op == "native-export":
        return native.export(w, args.base, args.directory)
    if op in ("check", "export", "demo", "adopt", "analyze") and native_workspace(s := w.read()[1]):
        if op == "check":
            return native.check_state(s)
        raise Problem("native.mode", "Use native-export or the native tools")
    if op == "serve":
        from .web import serve

        return serve(w, args.open, local=args.agent=="local")
    if op == "demo":
        from .demo import seed

        seed(w)
        return w.query()
    if op == "list":
        return w.query(limit=200)
    if op == "read":
        return search(w, args.source, args.keyword, args.offset)
    if op == "rebind":
        return annotate(
            w,
            args.base,
            args.id,
            args.source,
            args.sha256,
            args.index,
            args.quote,
            args.reason,
            review=args.issue,
        )
    if op == "trace":
        return w.trace(args.id)
    if op == "history":
        return w.history()
    if op == "analyze":
        return analyze(w)
    if op == "issues":
        return dict(issues=w.read()[1]["issues"], collisions=w.collisions())
    if op == "adopt":
        return adopt_baseline(w, args.base, args.id, args.reason)
    if op == "restore":
        return w.restore(args.base, args.target, args.reason)
    if op == "import":
        return ingest(w, args.base, args.id, args.file, large_design=args.large_design, snapshot=args.snapshot)
    if op == "patch":
        return w.patch(args.base, json.loads(args.file.read_bytes()), args.reason, preview=args.preview)
    if op == "plan":
        return Versions(w).plan(args.base, args.ids)
    if op == "publish":
        return dict(commit=Versions(w).publish(args.base, args.ids, args.token))
    if op == "recover":
        return dict(path=str(Versions(w).export(args.commit, args.file)))
    text, checks = assess(w.read()[1]["items"])
    if op == "export":
        with args.file.open("xb") as f:
            f.write(text.encode())
    return checks


if __name__ == "__main__":
    try:
        print(json.dumps(cli(), ensure_ascii=False, indent=2))
    except Problem as e:
        print(json.dumps(dict(error=e.code, detail=e.details), ensure_ascii=False))
        raise SystemExit(1)
