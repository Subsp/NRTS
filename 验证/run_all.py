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


def run(base, office=False, headless=False):
    env={**os.environ,"PYTHONIOENCODING":"utf-8","PYTHONDONTWRITEBYTECODE":"1","LAYERDESK_PYTHON":sys.executable}
    jobs=[
        ("copy_contract",[]),("copy_windows",[str(base/"copy-windows")]),("test_language_contract",[]),("identity_regression",[]),("evidence_tests",[]),("generation_failures",[]),("agent_runtime_regression",[]),("agent_workspace_regression",[]),
        ("storage_regression",["--work",str(base/"storage")]),
        ("reader_limits",[]),("large_readers",["--log",str(base/"large-readers.json")]),("environment_contract",[]),("build_trace",[]),("easyeda_regression",[]),("window_lifecycle",["--log",str(base/"window-races.json")]),("interaction_probe",[str(base/"interactions")]),("geometry_regression",["--log",str(base/"geometry.json")]),
        ("workbench_regression",["--work",str(base/"desktop")])]
    jobs.extend([("issue_evidence_regression",[]),("candidate_issue_regression",[]),
                 ("native_facts_regression",["--work",str(base/"native-facts")]),
                 ("native_facts_scale",["--work",str(base/"native-facts-scale")]),
                 ("knowledge_core_regression",["--work",str(base/"knowledge-core")]),
                 ("knowledge_store_regression",["--work",str(base/"knowledge-store")]),
                 ("knowledge_b2_regression",["--work",str(base/"knowledge-b2")]),
                 ("issue_loop_scenarios",["--release",str(HERE.parent),"--work",str(base/"issue-loops")])])
    jobs.extend([("shadow_contract_regression",[]),("shadow_audit_regression",[]),
                 ("model_provider_regression",["--work",str(base/"model-provider")]),
                 ("shadow_integration_regression",["--work",str(base/"b5")])])
    jobs.extend((name, []) for name in ("B5F/benchmark_spec_regression", "B5F/benchmark_evaluator_regression",
                                      "B5F/other_provider_regression"))
    if office:jobs.append(("office_regression",["--log",str(base/"office.json")]))
    desktop={"copy_windows","window_lifecycle","interaction_probe","geometry_regression","workbench_regression","office_regression"}
    outcomes=[]
    for name,args in jobs:
        if headless and name in desktop:
            outcomes.append(dict(name=name,passed=None,status="SKIPPED",reason="requires desktop"))
            continue
        start=time.monotonic();print("运行 "+name,flush=True)
        with (base/(Path(name).name+".log")).open("wb") as log:
            completed=subprocess.run([sys.executable,"-B",str(HERE/(name+".py")),*args],
                                     cwd=HERE.parent,stdout=log,stderr=subprocess.STDOUT,env=env)
        outcomes.append(dict(name=name,passed=completed.returncode==0,exitCode=completed.returncode,seconds=round(time.monotonic()-start,2)))
        (base/"results.json").write_text(json.dumps(outcomes,ensure_ascii=False,indent=2),encoding="utf-8")
        print(outcomes[-1],flush=True)
    print(base)
    (base/"results.json").write_text(json.dumps(outcomes,ensure_ascii=False,indent=2),encoding="utf-8")
    return int(any(row["passed"] is False for row in outcomes))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,help="Use a new results directory")
    parser.add_argument("--office",action="store_true",help="Include live PowerPoint ownership tests on an idle machine")
    parser.add_argument("--headless",action="store_true",help="Skip only Windows desktop interaction and rendering suites")
    args=parser.parse_args()
    if args.work:
        base=args.work.resolve();base.mkdir(parents=True,exist_ok=False)
    else:
        base=Path(tempfile.mkdtemp(prefix="nrts-release-gate-"))
    sys.exit(run(base,args.office,args.headless))
