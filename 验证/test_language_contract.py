"""Offline checks for display-language independence on the real Python entry points."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"智能体"))
import generate as g
import layer_build as layer
import policy
import slides
from diagnostics import DiagnosticError, ReviewIssues
from reader import Reader, TOOLS
from review_context import prior_decisions


class LanguageContract(unittest.TestCase):
    def test_progress_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertEqual(layer.model_activity(root)[0],"starting")
            for line, code in [("ERROR: unauthorized (401)","service.authentication"),
                               ("ERROR: 429 rate limit","service.rate_limit"),
                               ("ERROR: Reconnecting","service.reconnecting"),
                               ("ERROR: unavailable","service.error"),
                               ("tool literature.read_text","reading")]:
                (root/"cli.log").write_text(line,encoding="utf-8")
                self.assertEqual(layer.model_activity(root)[0],code)
            exc=DiagnosticError("reading.group_failed","独立的操作说明")
            for message in ["正在重连","改成完全不同的描述"]:
                with patch.object(layer,"model_activity",return_value=("service.rate_limit",message)):
                    self.assertEqual(layer.job_code(root,exc,"job.failed"),"service.rate_limit")
                    self.assertIn(message,layer.job_error(root,exc))
                with patch.object(layer,"model_activity",return_value=("reading","模型服务登录验证失败")):
                    self.assertEqual(layer.job_code(root,exc,"job.failed"),"reading.group_failed")
                    self.assertEqual(layer.job_error(root,exc),str(exc))
            timeout=subprocess.TimeoutExpired("fixture",900)
            self.assertEqual(layer.job_code(root,timeout,"job.failed"),"model.timeout")
            self.assertIn(str(root),layer.job_error(root,timeout))
            self.assertIn("15",layer.job_error(root,timeout))
        out=io.StringIO()
        with redirect_stdout(out):
            layer.emit("partial","任意措辞",1,4,"draft.json",errorCode="layer.partial")
        self.assertEqual(json.loads(out.getvalue()),dict(stage="partial",text="任意措辞",done=1,total=4,
            result="draft.json",errorCode="layer.partial"))

    def test_slide_timeout_and_cancel_are_distinct(self):
        for cancelled,code in [(False,"slides.timeout"),(True,"slides.cancelled")]:
            with self.subTest(code=code), tempfile.TemporaryDirectory() as tmp:
                marker=Path(tmp)/"cancel"
                if cancelled:marker.touch()
                worker=MagicMock()
                worker.communicate.side_effect=[subprocess.TimeoutExpired("worker",0.25),(None,b"")]
                with patch.dict(os.environ,{"NRTS_SLIDE_CANCEL":str(marker)}),patch.object(slides.subprocess,"Popen") as popen:
                    popen.return_value.__enter__.return_value=worker
                    with self.assertRaises(DiagnosticError) as result:
                        slides.render(b"synthetic fixture",timeout=0 if not cancelled else 180)
                    self.assertEqual(result.exception.code,code)
                    self.assertTrue(marker.exists())

    def test_toolbar_reuse_with_changed_rules_or_prompts(self):
        prompts={"取证提示.md":"general","子对象细化提示.md":"refine"}
        def token(dim,version="1.6",**changes):
            return layer.key(layer.synthesis_policy({"version":version},dim,{**prompts,**changes}))
        for dim in ["示意图","电子","自定义"]:
            self.assertNotEqual(token(dim),token(dim,"1.5"))
            self.assertNotEqual(token(dim),token(dim,**{"取证提示.md":"revised"}))
            self.assertEqual(token(dim)==token(dim,**{"子对象细化提示.md":"revised"}),dim=="示意图")
        self.assertTrue(policy.PREVIOUS_DEFAULTS)

    def test_legacy_proposal_enums_and_facts(self):
        rules=g.project_rules(None)
        schema,_=g.proposal_schema(True,"电子",rules["dimensions"]["电子"])
        ports=schema["properties"]["ports"]["items"]["properties"]
        self.assertEqual(ports["terminalKind"]["enum"],["单脚","同用途脚组","网络或边界"])
        self.assertEqual(g.edge["properties"]["claimLevel"]["enum"],["","设计交付","运行观测"])
        self.assertIn("运行收发",g.PROOF_ROLES)
        tools={t["name"]:t for t in TOOLS}
        self.assertEqual(set(tools["read_text"]["inputSchema"]["properties"]),{"doc","start","end","offset"})
        self.assertIn("nextOffset",tools["read_text"]["description"])
        self.assertIn("0–1000",tools["view_page"]["description"])
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            data={k:[] for k in schema["properties"]}
            data["deferred"]=[dict(reason="资料中出现“冲突”二字",evidence=[]),
                              dict(reason="两个明示工况互斥",evidence=[],category="conflict")]
            g.save(folder/"proposal.json",data)
            clean,errors=g.model_rows(folder,schema)
            self.assertFalse(errors)
            self.assertEqual([n["category"] for n in clean["deferred"]],["unresolved","conflict"])
            self.assertNotIn("category",g.read_json(folder/"proposal.json")["deferred"][0])
            old={"scope":"板 A","dimension":"机械","deferred":[],"selectionRows":[]}
            old_file=folder/"旧草稿.json";g.save(old_file,old)
            state=folder/"复核状态.json"
            g.save(state,{"excluded":{"note-old":"保留  原结论"},"accepted":[],"history":[]})
            before=state.read_bytes()
            result={**old}
            prior_decisions(old_file,result)
            self.assertTrue(Path(result["previousArchive"]).samefile(old_file))
            self.assertEqual(state.read_bytes(),before)

    def test_real_candidate_and_raw_citation(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);source=folder/"ISP--原图（调式）  rev.A.txt"
            quoted="ISP v2  P$1  10 μA  · 调式"
            source.write_text(quoted,encoding="utf-8")
            doc={"id":"T1","owner":"root","file":source.name,"path":str(source),"documentId":"doc-a",
                 "readable":True,"digest":g.file_digest(source)}
            catalog={"scope":"root","documents":[doc],"objects":[{"id":"root","name":"ISP","ports":[],
                "nameSources":[{"versionScope":{"component":"ISP","revision":"v1"}}]}]}
            event=json.loads(Reader(catalog,folder).call("read_text",{"doc":"T1","start":1})[0]["text"])
            proof={"id":"p","read_id":event["read_id"],"start":1,"end":1,"text":quoted,"observation":"原文", "roles":[],
                   "versionScope":{"component":"ISP","revision":"v2","anchor":"p"}}
            proposal={"evidence":[proof],"ports":[{"owner":"@module","name":"P$1","dimension":"机械","evidence":["p"]}],
                      "edges":[],"deferred":[{"category":"unresolved","reason":"说明提到“冲突”二字","evidence":[]}]}
            contract=g.select_dimension(g.project_rules(None),"机械")
            add=ReviewIssues.add
            for language in ["材料记载互斥","该版本与现有构型冲突"]:
                def relabel(self,code,message,conflict=False):
                    return add(self,code,language if code=="version.conflict" else message,conflict)
                with patch.object(ReviewIssues,"add",relabel):
                    report=g.validate(proposal,[event],catalog,contract)
                self.assertFalse(report["ports"])
                self.assertEqual([n["category"] for n in report["deferred"]],["conflict","unresolved"])
                rejected=report["deferred"][0]
                self.assertEqual(rejected["issueCode"],"version.conflict");self.assertIn(language,rejected["issues"])
                p=rejected["evidence"][0]
                self.assertEqual((p["doc"],p["documentId"],p["text"],p["location"],p["sha256"]),
                                 (source.name,"doc-a",quoted,"第1-1行",doc["digest"]))
            self.assertEqual(source.read_text(encoding="utf-8"),quoted)
            with self.assertRaisesRegex(ValueError,"0–1000"):
                Reader(catalog,folder).call("view_page",{"doc":"T1","page":1,"region":[3,2,0,4]})


if __name__=="__main__":
    unittest.main(verbosity=2)

