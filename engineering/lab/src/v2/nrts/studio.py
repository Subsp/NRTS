"""Start the normal workbench with reproducible local examples or a pinned board.

Examples are seeded once, atomically. Pinned private boards stay offline.
"""
import argparse
import json
from pathlib import Path
import re
import secrets
import tempfile
import webbrowser

from . import agent_mode, native
from .kernel import Problem, digest, packed, require
from .launcher import local_directory
from .library import Library, _child
from .store import Workspace

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
PROFILE = Path(__file__).with_name("operating_profile.sysml")
CASES = (
    ("instrument", "整机 · 多域采集台", ("system/domains.sysml", "system/instrument.sysml"), {}),
    ("plant", "机电 · 电机与七类接口", ("plant/drive.sysml", "plant/fields.sysml"), {}),
    ("edit", "控制 · 驱动与负载", ("edit/control.sysml",), dict(authoring=["control.sysml"])),
    ("optics", "光学 · 光源与接收器", ("optics.sysml",),
     dict(authoring=["optics.sysml"], wiring=["optics.sysml"])),
    ("imager", "方案 · 采集样机", ("alternatives/imager.sysml",), dict(authoring=["imager.sysml"])),
    ("sequence", "行为 · 相机采集与电机", ("states/motor.sysml", "states/requirements.sysml"), dict(behavior=True, inbox="inputs")),
    ("register", "从资料开始 · 驱动联调架", ("Workshop.sysml",), dict(inbox="drive-files",authoring=["Workshop.sysml"])),
)
REGISTER = ("equipment.csv", "measurements.csv", "ratings.csv", "wiring.csv")


def _catalog():
    return dict(projects=[dict(folder=folder, name=name, draft=True, versions=True, **options)
                          for folder, name, _, options in CASES], sources=[])


def seed(home, *, comparison=False):
    """Never run a demo initializer over a user's working draft."""
    home = Path(home).absolute()
    parent = local_directory(home.parent)
    require(re.fullmatch(r"[\w-]{1,64}", home.name), "studio.name", "simple workspace name required")
    catalog = _catalog()
    if comparison:
        from .atlas import reference
        authority = reference.lesson()
        catalog["projects"].append(dict(name="多域采集台 · 待建立副本",folder="comparison",draft=True))
    template = packed(catalog)
    if not home.exists():
        stage = Path(tempfile.mkdtemp(prefix="seed-", dir=parent))
        for folder, _, sources, _ in CASES:
            work = Workspace(stage / folder, actor="examples")
            files = [EXAMPLES / relative for relative in sources]
            locked = []
            if folder=="sequence":
                locked=["requirements.sysml"]
            if folder in ("plant", "imager"):
                files.insert(0, PROFILE)
                locked = [PROFILE.name]
            result = native.load(work, 0, files, locked)
            require(result["saved"], "studio.load", folder)
        if comparison:
            authority.initial(Workspace(stage / "comparison", actor="examples"))
        inputs = stage / "inputs"
        inputs.mkdir()
        (inputs / "capture.txt").write_bytes((EXAMPLES / "states/capture.txt").read_bytes())
        drive = stage / "drive-files"
        drive.mkdir()
        for filename in REGISTER:
            (drive / filename).write_bytes((EXAMPLES / "drive-register" / filename).read_bytes())
        manifest = stage / "library.json"
        manifest.write_text(template, encoding="utf8")
        staged = Library(manifest, stage / "instrument")
        key = next(k for k, p in staged.projects.items() if p["folder"] == "sequence")
        receipt = staged.request(key, "library_preview", dict(kind="directory", base=1))
        require(receipt["counts"]["ready"] == 1, "studio.inbox", "capture")
        staged.request(key, "library_confirm", dict(ticket=receipt["ticket"]))
        # Same parent as home, never copy a partial set of workspaces over another directory.
        require(not home.exists(), "studio.busy", "another initializer just finished")
        stage.rename(home)
    home = _child(parent, home.name, True)
    manifest = _child(home, "library.json")
    previous = _catalog()
    previous["projects"] = [p for p in previous["projects"] if p["folder"] != "register"]
    allowed = (template,) if comparison else (template, packed(previous))
    require(manifest.stat().st_size <= 65536 and manifest.read_text("utf8") in allowed,
            "studio.manifest", "existing workspace was not created by this edition")
    library = Library(manifest, home / "instrument")
    library.is_example = True
    if comparison:
        reference.enable(library, authority)
    return library


def board(folder, focus):
    """A host-selected, exact snapshot. No query string, filename hints or inferred board owner."""
    from .board_view import view
    from .refresh import read
    folder = local_directory(folder)
    config = _child(folder, "library.json")
    require(isinstance(focus, dict) and set(focus) == {"doc", "sha", "member"}
            and all(isinstance(x, str) and 1 <= len(x) <= 160 for x in focus.values()),
            "studio.board", "select one revision of a design")
    lib = Library(config, _child(folder, "draft", True))
    key = lib.default
    require(len(lib.projects) == 1, "studio.board", "use a separate single-project snapshot")
    work = lib.workspace(key)
    rev, state = work.read()
    require(focus["doc"] in state["bindings"] and read(lib, key, state, focus["doc"])[0] == focus["sha"],
            "source.stale", "check the original board file")
    result = view(work, rev, **focus)
    require(result["member"] == focus["member"], "studio.board", "layout mismatch")
    cfg = lib.projects[key]
    allowed={doc:(tuple(b["inboxPath"]),b["sha256"]) for doc,b in state["bindings"].items()
             if b.get("inboxPath") and b.get("snapshot") and
             (b["ext"] in (".epro",".epro2") or b["ext"]==".json" and b["inboxPath"][-1]=="对象.json"
              and any(l.get("origin")=="project" and l.get("field")==["id"] for l in b["links"]))
             and b.get("inbox")==cfg.get("inbox")}
    cfg.update(draft=False, versions=False, behavior=False, authoring=[], wiring=[],review_sources=allowed)
    return lib


class Trial:
    """An optional operator diary, never acceptance evidence by itself."""
    def __init__(self, folder, commit, entry):
        self.folder = local_directory(folder)
        self.entry = entry
        self.commit = commit
        self.session = secrets.token_hex(16)

    def describe(self, lib, key):
        return dict(session=self.session, entry=self.entry if key == lib.default else None,
                    commit=self.commit, project=lib.projects[key]["folder"])

    def record(self, w, lib, key, args):
        from datetime import datetime, timezone
        fields = {"durationMs", "visibleMs", "clicks", "turns", "approvals", "decisions", "manualSeconds",
                  "reading", "base", "end"}
        require(set(args) == fields | {"task", "outcome", "attempt"}
                and all((f in {"decisions", "manualSeconds", "reading"} and args[f] is None)
                        or (type(args[f]) is int and 0 <= args[f] <= 7 * 86400000) for f in fields)
                and args["visibleMs"] <= args["durationMs"] and args["base"] <= args["end"]
                and type(args["task"]) is str and re.fullmatch("[A-J][1-4]", args["task"])
                and type(args["attempt"]) is str and re.fullmatch("[0-9a-f]{32}", args["attempt"])
                and args["outcome"] in ("correct", "costly", "incorrect", "interrupted"),
                "trial.fields", "invalid self-report")
        require(w.read()[0] == args["end"], "trial.stale", "refresh before recording")
        item = dict(args, kind="self_report", session=self.session, commit=self.commit,
                    project=lib.projects[key]["folder"], recorded=datetime.now(timezone.utc).isoformat())
        return self._save(item)

    def record_dialogue(self, w, lib, key, *, task, outcome, elapsed, turns, approvals, base, end):
        """Only explicit user observations. No inferred clicks, reading time, or automatic score."""
        from datetime import datetime, timezone
        require(type(task) is str and re.fullmatch(r"(?:[A-J][1-4]|K[12])", task)
                and outcome in ("correct", "costly", "incorrect", "interrupted")
                and all(type(x) is int and x >= 0 for x in (elapsed, turns, approvals, base, end))
                and base <= end and approvals <= turns and elapsed <= 7 * 86400000,
                "trial.fields", "invalid self-report")
        require(w.read()[0] == end, "trial.stale", "refresh before recording")
        return self._save(dict(kind="dialogue_feedback", session=self.session, commit=self.commit,
                               attempt=secrets.token_hex(16), task=task, outcome=outcome,
                               project=lib.projects[key]["folder"], base=base, end=end,
                               elapsedSessionMs=elapsed, turns=turns, approvals=approvals,
                               visibleMs=None, clicks=None, manualSeconds=None, decisions=None, reading=None,
                               selfReportOnly=True, recorded=datetime.now(timezone.utc).isoformat()))

    def _save(self, item):
        name = digest((self.session + item["attempt"]).encode()) + ".json"
        require(local_directory(self.folder) == self.folder, "trial.home", "report directory changed")
        try:
            with (self.folder / name).open("x", encoding="utf8") as stream:
                stream.write(packed(item))
        except FileExistsError as exc:
            raise Problem("trial.recorded", "entry already saved") from exc
        return dict(recorded=True, task=item["task"])


def main(argv=None):
    parser = argparse.ArgumentParser(description="NRTS local workbench")
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--board", type=Path, help="existing isolated copy with board.json")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--compatibility-test", action="store_true", help=argparse.SUPPRESS)
    mode = parser.add_mutually_exclusive_group()
    agent_mode.add_option(mode)
    mode.add_argument("--models", action="store_true", help="legacy synthetic-only planning experiment")
    parser.add_argument("--workbench", action="store_true", help="conversational topology workbench")
    args = parser.parse_args(argv)
    require(not (args.compatibility_test and args.workbench),"studio.mode","one entry only")
    if args.board:
        require(not args.models and args.agent=="local", "model.scope",
                "受保护的旧版板图仅供离线核对。请明确指定 --agent local。")
    if args.compatibility_test:
        require(args.models or args.agent=="local", "studio.mode", "compatibility tests require explicit mode")
    from .agent_jobs import Runner
    from .web import start
    from .model_planner import Provider
    out = Path(__file__).resolve().parents[2]
    version = "development"
    manifest = out / "manifest.json"
    if manifest.is_file():
        info = json.loads(manifest.read_text("utf8"))
        for name, expected in info["sha256"].items():
            file = (out / name).resolve(strict=True)
            require(file.is_relative_to(out) and digest(file.read_bytes()) == expected,
                    "studio.integrity", "package differs from manifest")
        version = info["commit"]
    agent = None if args.models else agent_mode.create(args.agent)
    args.home = args.home.resolve()
    if args.board:
        args.board = args.board.resolve()
        config = _child(local_directory(args.board), "board.json")
        require(config.stat().st_size < 4096, "studio.board", "unexpected configuration")
        focus = json.loads(config.read_text("utf8"))
        lib = board(args.board, focus)
        entry = dict(kind="board", design=focus)
    else:
        lib = seed(args.home,comparison=args.workbench)
        entry = dict(kind="map")
    if args.check:
        print(packed(dict(ready=True, commit=version, count=len(lib.projects), start=entry["kind"],
                          agent="synthetic" if args.models else args.agent,
                          provider="synthetic" if args.models else agent_mode.check_label(agent))))
        return
    reports = local_directory(args.home.absolute().parent) / "trials"
    reports.mkdir(exist_ok=True)
    diary = Trial(reports, version, entry)
    primary = lib.workspace(lib.default)
    runner = Runner(provider=Provider() if args.models else None)
    http, url = start(primary, library=lib, assistant=runner, trial=diary, dialogue=not args.compatibility_test,
                      panels=args.workbench,agent=agent)
    if args.no_browser:
        print(url, flush=True)
    else:
        print("工作台已启动。关闭本窗口可结束本次服务。", flush=True)
        if not webbrowser.open(url):
            print(url, flush=True)
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        http.server_close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, Problem) as exc:
        print(packed(dict(error=getattr(exc,"code","studio.io"),
                          detail=getattr(exc,"details","请核对本地运行目录和工程清单。"))))
        raise SystemExit(1)
