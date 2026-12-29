"""Simulated turn results test the live grader without invoking a model."""
from contextlib import redirect_stderr
from io import StringIO
from unittest import TestCase

import tool_scenarios as scenarios


def sample(cut=False):
    if cut:
        message = "删除连接：Wire4、Wire5、Wire6、Wire7"
        data = dict(partial=False, changesLimited=False, version=2, baseVersion=1,
                    counts={"connectionsRemoved": 4}, rows=[
                        dict(kind="connectionRemoved", key=wire, source=port, target=target)
                        for wire, port, target in scenarios.expected_links(range(4, 8))])
    else:
        message = "接线：DATA6、Wire6、RX6"
        data = dict(connections=[dict(name="Imaging::Wire6", source=scenarios.PORT,
                                      target="Imaging::FPGA::RX6", file="Camera.sysml", line=33)])
    return dict(ok=True, kind="finding", message=message,
                events=[dict(receipt=1, ok=True, tool="difference" if cut else "topology")],
                scope=dict(version=2 if cut else 1, baseVersion=1 if cut else None),
                citations=[dict(receipt=1, content=data)])


class Grader(TestCase):
    def test_correct_facts(self):
        for cut in (True, False):
            scenarios.score_answer(sample(cut), cut)

    def test_wrong_endpoint_or_deleted_set(self):
        for cut, wrong in ((False, "接线：DATA6、Wire6、RX7"),
                           (True, "删除连接：Wire4、Wire5、Wire5、Wire7")):
            with self.subTest(wrong=wrong), self.assertRaises(scenarios.Failed):
                scenarios.score_answer(dict(sample(cut), message=wrong), cut)

    def test_unproven_claim(self):
        for change in ("receipt", "status", "source", "revision", "overreach"):
            trial = sample()
            if change == "receipt":
                trial["citations"][0]["receipt"] = 9
            elif change == "status":
                trial["events"][0]["ok"] = False
            elif change == "source":
                trial["citations"][0]["content"]["connections"][0]["target"] = "Imaging::FPGA::RX7"
            elif change == "revision":
                trial["scope"]["version"] = 2
            else:
                trial["events"].append(dict(tool="preview", receipt=2, ok=True))
            with self.subTest(change=change), self.assertRaises(scenarios.Failed):
                scenarios.score_answer(trial, False)

    def test_truncated_evidence(self):
        trial = sample(True)
        trial["citations"][0]["content"]["partial"] = True
        with self.assertRaises(scenarios.Failed):
            scenarios.score_answer(trial, True)

    def test_live_requires_explicit_flag(self):
        for args in (["--li"], ["--model", "example"]):
            with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                scenarios.main(args)
            self.assertEqual(exc.exception.code, 2)
