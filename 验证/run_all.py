"""Run the release gate offline on Windows x64. Logs and fixtures go in a new directory."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent


def run(base, office=False):
    env={**os.environ,"PYTHONIOENCODING":"utf-8","PYTHONDONTWRITEBYTECODE":"1","LAYERDESK_PYTHON":sys.executable}
    jobs=[
        ("copy_contract",[]),("copy_windows",[str(base/"copy-windows")]),("test_language_contract",[]),("identity_regression",[]),("evidence_tests",[]),("generation_failures",[]),
        ("storage_regression",["--work",str(base/"storage")]),
        ("source_revision_reader",[]),("source_version_regression",["--work",str(base/"source-versions")]),
        ("native_input_contract",[]),
        ("canvas_workflow",[str(base/"canvas-workflow")]),
        ("graph_draft_regression",["--work",str(base/"graph-draft")]),
        ("graph_workbench",[str(base/"graph-workbench")]),
        ("reader_limits",[]),("large_readers",["--log",str(base/"large-readers.json")]),("environment_contract",[]),("build_trace",[]),("easyeda_regression",[]),("window_lifecycle",["--log",str(base/"window-races.json")]),("interaction_probe",[str(base/"interactions")]),("geometry_regression",["--log",str(base/"geometry.json")]),
        ("workbench_regression",["--work",str(base/"desktop")])]
    if office:jobs.append(("office_regression",["--log",str(base/"office.json")]))
    outcomes=[]
    for name,args in jobs:
        start=time.monotonic();print("运行 "+name,flush=True)
        with (base/(name+".log")).open("wb") as log:
            completed=subprocess.run([sys.executable,"-B",str(HERE/(name+".py")),*args],
                                     cwd=HERE.parent,stdout=log,stderr=subprocess.STDOUT,env=env)
        outcomes.append(dict(name=name,passed=completed.returncode==0,seconds=round(time.monotonic()-start,2)))
        (base/"results.json").write_text(json.dumps(outcomes,ensure_ascii=False,indent=2),encoding="utf-8")
        print(outcomes[-1],flush=True)
        if completed.returncode:
            details=(base/(name+".log")).read_text(encoding="utf-8-sig",errors="replace")
            print(details[-14000:],flush=True)
    print(base)
    return int(not all(row["passed"] for row in outcomes))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,help="Use a new results directory")
    parser.add_argument("--office",action="store_true",help="Include live PowerPoint ownership tests on an idle machine")
    args=parser.parse_args()
    if args.work:
        base=args.work.resolve();base.mkdir(parents=True,exist_ok=False)
    else:
        base=Path(tempfile.mkdtemp(prefix="nrts-release-gate-"))
    sys.exit(run(base,args.office))
