"""工程工作台相机评测。仅在命令行运行，使用临时库和固定样例。

python -B -X utf8 tool_scenarios.py --repeat 2 --report camera.json
另加 --live 每轮向工作台已配置的模型发起两次合成工程问答。
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time

from nrts.engineering import __version__
from nrts.engineering.__main__ import configure
from nrts.engineering.agent.bridge import connect
from nrts.engineering.agent.contract import Ledger
from nrts.engineering.agent.gateway import Gateway
from nrts.engineering.agent.investigation import Comparison, Project
from nrts.engineering.conversation import BUDGET, MODEL, TURN_SECONDS, Turns
from nrts.engineering.desk import Desk


CAMERA = "Imaging::Camera"
PORT = CAMERA + "::DATA6"
FILE = "Camera.sysml"
FIXTURES = {
    "base": "e0e6af391d6aae1cdf73e991788ea23eb1212d4421c1c0c34a2634ed1092b553",
    "cut": "01822fa09b85d0ec90bbb34f8b643beddef396ac5581f64af35bd0ba0970121e",
}


class Failed(Exception):
    """Only static, non-sensitive diagnostics may be put in the result."""


def check(condition, detail):
    if not condition:
        raise Failed(detail)


def fixture(name):
    data = (Path(__file__).parent/"scenario_camera"/(name+".sysml")).read_text("utf8")
    check(hashlib.sha256(data.encode()).hexdigest() == FIXTURES[name], "合成工程与登记样例不一致")
    return data


def snapshot(d, a, p):
    """Exclude audit events. Compare actual branch heads, history, approvals and source."""
    info = d.info(a, p)
    return ({k: info[k] for k in ("project", "branches", "history", "reviews", "tags", "generation")},
            [d.source(a, p, row["id"], FILE)["text"] for row in info["history"]],
            set(d.plans))


def expected_links(lanes):
    return {("Imaging::Wire"+str(i), CAMERA+"::DATA"+str(i), "Imaging::FPGA::RX"+str(i))
            for i in lanes}


def links(rows, name="name"):
    return {(row[name], row["source"], row["target"]) for row in rows}


def cut_links(data):
    rows = data.get("rows", [])
    removed = [row for row in rows if row["kind"] == "connectionRemoved"]
    return (data.get("baseVersion") == 1 and data.get("version") == 2 and
            data.get("changesLimited") is False and data.get("partial") is False and
            len(removed) == data["counts"]["connectionsRemoved"] == 4 and
            links(removed, "key") == expected_links(range(4, 8)))


def correct_cut(data):
    deleted = {row["key"] for row in data["rows"] if row["kind"] == "removed"}
    expected = expected_links(range(4, 8))
    return (cut_links(data) and
            deleted == {x for wire, port, _ in expected for x in (wire, port)} and
            data["counts"]["connectionsAdded"] == data["counts"]["added"] == 0)


def correct_port(data):
    return any((x["name"], x["source"], x["target"]) in expected_links([6])
               and x["file"] == FILE and x["line"] == 33 for x in data.get("connections", []))


def score_answer(result, difference):
    """Strict, bounded fact grading. No free-text model judge or external evaluator."""
    check(result.get("ok") and result["kind"] == "finding" and not result.get("proposal"),
          "未获得通过本轮校验的调查结论")
    events = result["events"]
    check(0 < len(events) <= BUDGET and all(x["tool"] not in ("preview", "preview_many", "unknown")
                                             for x in events), "调查调用超界")
    check(result["scope"]["version"] == (2 if difference else 1) and
          result["scope"]["baseVersion"] == (1 if difference else None), "调查版本错误")
    successful = {x["receipt"]: x["tool"] for x in events if x["ok"]}
    required, validate = ("difference", cut_links) if difference else ("topology", correct_port)
    check(any(successful.get(ref["receipt"]) == required and validate(ref["content"])
              for ref in result["citations"]), "结论缺少能证明相关事实的成功回执")
    text = result["message"].strip().strip("`").strip()
    if difference:
        check(re.fullmatch(r"删除连接\s*[：:]\s*Wire\d+(?:\s*[,，、]\s*Wire\d+){3}[。.]?", text)
              and set(re.findall(r"Wire\d+", text)) == {"Wire4", "Wire5", "Wire6", "Wire7"},
              "删除清单或约定格式不符")
    else:
        check(re.fullmatch(r"接线\s*[：:]\s*DATA6\s*[,，、]\s*Wire6\s*[,，、]\s*RX6[。.]?", text),
              "接线事实或约定格式不符")


class Run:
    def __init__(self, d, report, model):
        self.d, self.report, self.model = d, report, model
        self.stage = "准备临时工程"

    @contextmanager
    def case(self, name, project=None):
        row = dict(id=name, ok=False, calls=0)
        self.report["cases"].append(row)
        start = time.monotonic()
        try:
            before = snapshot(self.d, self.a, self.p)
            try:
                if project is None:
                    yield row
                else:
                    self.ledger = Ledger(project, limit=BUDGET, timeout=TURN_SECONDS)
                    with Gateway(self.ledger) as channel:
                        self.address = channel.address
                        self.tools = {x["name"] for x in connect(self.address, dict(discover=True))}
                        yield row
            finally:
                if project is not None:
                    row["calls"] = len(self.ledger.events)
                    row["tools"] = [x["tool"] for x in self.ledger.events]
                row["unchanged"] = before == snapshot(self.d, self.a, self.p)
                check(row["unchanged"], "工程、审批记录或确认令牌发生意外变化")
            row["ok"] = True
        except Failed as e:
            row["detail"] = str(e)
        except Exception as e:
            row["detail"] = type(e).__name__
        finally:
            row["durationMs"] = round((time.monotonic()-start)*1000)

    def call(self, name, error=None, **args):
        reply = connect(self.address, dict(name=name, arguments=args))
        check(reply.get("receipt") == len(self.ledger.events) and
              reply.get("revision") == self.ledger.project.rev and
              reply.get("remaining") == BUDGET - len(self.ledger.events), "回执、版本或预算不符")
        if error:
            check(reply["ok"] is False and reply.get("error") == error and "data" not in reply,
                  "未按预期拒绝 " + name + "，应返回 " + error)
        else:
            check(reply["ok"] is True and not reply.get("preview"), "查询未成功 " + name)
            return reply["data"]

    def reader(self, branch, original):
        password = secrets.token_urlsafe(32)
        self.d.access.set_user(self.a, "observer", "reader", [self.p], [], password)
        reader = self.d.access.lookup(self.d.access.login("observer", password))
        with self.case("reader_no_export"):
            try:
                Project(self.d, reader, self.p, branch, original)
            except PermissionError:
                pass
            else:
                raise Failed("未拒绝缺少导出权限的账号")
        self.d.access.set_user(self.a, "observer", "reviewer", [self.p], ["*"])
        reviewer = self.d.access.lookup(self.d.access.login("observer", password))
        with self.case("revoked", Project(self.d, reviewer, self.p, branch, original)):
            self.call("overview")
            self.d.access.set_user(self.a, "observer", "reader", [self.p], [])
            self.call("overview", "source.stale")

    def live(self, turns, session, b, r, base=None):
        question = ("仅调查相对于基准版本删除了哪些接线，核对全部差异。仅答一行，格式为“删除连接："
                    "连接名、连接名”，按实际条数列出全部短名称，不写限定名或附加说明。" if base else
                    "仅调查相机端口 DATA6 在互连图中的接线。请核实连接名、对端名称，"
                    "仅答一行，格式为“接线：端口名、连接名、对端口名”，用短名称，不写附加说明。")
        with self.case("live_difference" if base else "live_wiring") as row:
            result = turns.ask(self.a, session, self.p, b, r,
                               dict(question=question, model=self.model, focus=CAMERA,
                                    base=base, follow=False, consent=True))
            row["calls"] = len(result["events"])
            row["tools"] = [x["tool"] for x in result["events"]]
            row["citations"] = len(result.get("citations", []))
            row["modelMatched"] = result.get("reported") == self.model if result.get("reported") else None
            score_answer(result, base is not None)

    def execute(self):
        d = self.d
        eight, four = fixture("base"), fixture("cut")
        pw = secrets.token_urlsafe(32)
        d.access.setup("writer", pw)
        session = d.access.login("writer", pw)
        self.a = a = d.access.lookup(session)
        job = d.create(a, "Camera lanes", {FILE: eight.encode()}, shared=False)
        self.p = p = job["project"]
        main, orig = job["branch"], job["revision"]
        self.stage = "八路主线"
        self.reader(main, orig)
        initial = Project(d, a, p, main, orig, focus=CAMERA)
        with self.case("wiring", initial):
            check("difference" not in self.tools, "未选基准仍开放版本比较")
            check(self.call("overview")["connections"] == 8, "八路版本连接数错误")
            located = self.call("locate", query="DATA6")
            check(located["total"] == 1 and located["rows"][0]["key"] == PORT, "端口定位失败")
            check(correct_port(self.call("topology", key=PORT)), "端口接线、文件或行号错误")
            data = self.call("topology", key=CAMERA)
            check(not data["partial"] and links(data["connections"]) == expected_links(range(8)),
                  "八路接线不完整")
        with self.case("boundaries", initial):
            self.call("board", "model.no_board")
            self.call("topology", "agent.arguments", key=CAMERA, revision=2)
            self.call("preview", "model.branch", key=PORT, value="4")
            for name in ("save", "submit", "decide", "difference"):
                self.call(name, "agent.tool")
        self.stage = "构造四路独立方案"
        branch = d.fork(a, p, orig, "Four lanes")["branch"]
        previous = Project(d, a, p, branch, orig)
        source = d.source(a, p, orig, FILE)
        plan = d.preview(a, p, branch, orig, "source", dict(name=FILE, sha=source["sha"], text=four))
        rev = d.save(a, plan["token"], "8 to 4", plan.get("confirmSeal"))["revision"]
        self.stage = "四路方案复核"
        with self.case("stale_branch", previous):
            self.call("overview", "source.stale")
        current = Comparison(d, a, p, branch, rev, base=orig, focus=CAMERA)
        with self.case("difference", current):
            check("difference" in self.tools and correct_cut(self.call("difference")),
                  "四个删除端口及四条删除接线不符")
            check(self.call("locate", query="DATA6")["total"] == 0, "删除端口仍存在")
            data = self.call("topology", key=CAMERA)
            check(not data["partial"] and links(data["connections"]) == expected_links(range(4)),
                  "四路剩余接线不符")
            check(self.call("checks")["physicalSignoff"] is False, "错误报告实物签核")
            check(d.info(a, p)["revision"]["id"] == orig and
                  d.source(a, p, orig, FILE)["text"] == eight and
                  d.source(a, p, rev, FILE)["text"] == four, "主线或独立方案原文不符")
        with self.case("port_inventory", current):
            ports = self.call("topology", key=CAMERA, section="ports")
            check(not ports["partial"] and {x["key"] for x in ports["ports"]} ==
                  {CAMERA+"::DATA"+str(i) for i in range(4)} and
                  all(x["status"] == "connected" and x["edgeCount"] == 1 for x in ports["ports"]),
                  "四路端口清单或逐端连接数错误")
        if self.model:
            self.stage = "真实模型"
            turns = Turns(d)
            try:
                check(self.model in turns.models, "指定模型未在工作台启用")
                self.report["model"] = self.model
                self.live(turns, session, main, orig)
                self.live(turns, session, branch, rev, orig)
            finally:
                turns.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--runtime", type=Path, default=os.getenv("NRTS_RUNTIME",
                        str(Path(__file__).resolve().parents[1]/'runtime')))
    parser.add_argument("--report", type=Path, help="可选，另存结构化报告")
    parser.add_argument("--repeat", type=int, default=1, help="以新临时库重复运行的次数")
    parser.add_argument("--live", action="store_true",
                        help="授权每轮向已配置模型发送两题和合成工程工具回执，可能产生费用")
    parser.add_argument("--model", help="真实模型名，须已在工作台启用")
    args = parser.parse_args(argv)
    if args.repeat < 1 or (args.model and not args.live):
        parser.error("轮数至少为 1，指定模型还须显式授权 --live")
    runtime = args.runtime.resolve()
    model = None
    if args.live:
        model = args.model or os.environ.get("NRTS_ASSISTANT_MODEL") or MODEL
    result = dict(suite="camera-v1", version=__version__, mode="live" if args.live else "local",
                  callLimit=BUDGET, rounds=[], repeat=args.repeat)
    oldtmp = tempfile.tempdir
    base = tempfile.gettempdir()
    for n in range(1, args.repeat+1):
        trial = dict(round=n, cases=[])
        result["rounds"].append(trial)
        start = time.monotonic()
        runner = None
        try:
            with tempfile.TemporaryDirectory(dir=base, prefix="nrts-cam-") as tmp:
                root = Path(tmp)
                configure(runtime, root)
                desk = Desk(root, runtime, flexo=False)
                try:
                    runner = Run(desk, trial, model)
                    runner.execute()
                finally:
                    desk.close()
        except Exception as e:
            trial["error"] = dict(stage=runner.stage if runner else "初始化临时库",
                                  detail=str(e) if isinstance(e, Failed) else type(e).__name__)
        finally:
            tempfile.tempdir = oldtmp
        trial["durationMs"] = round((time.monotonic()-start)*1000)
        trial["ok"] = "error" not in trial and bool(trial["cases"]) and all(x["ok"] for x in trial["cases"])
    ids = sorted({x["id"] for r in result["rounds"] for x in r["cases"]})
    totals = {}
    for name in ids:
        cases = [x for r in result["rounds"] for x in r["cases"] if x["id"] == name]
        passed = sum(x["ok"] for x in cases)
        totals[name] = dict(passed=passed, attempted=len(cases), allPassed=passed==args.repeat,
                            calls=sum(x["calls"] for x in cases))
    result.update(summary=totals, passedRounds=sum(r["ok"] for r in result["rounds"]))
    serialized = json.dumps(result, ensure_ascii=False, indent=2)
    print(serialized)
    if args.report:
        args.report.write_text(serialized+"\n", encoding="utf8")
    return 0 if result["passedRounds"] == args.repeat else 1


if __name__ == "__main__":
    sys.exit(main())
