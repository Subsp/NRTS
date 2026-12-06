"""Build a clean B5-F source archive and run disposable offline verification."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
from pathlib import Path
from shutil import which, copyfile
from zipfile import ZipFile
import argparse
import json
import os
import subprocess
import sys
from time import monotonic


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def run(repo, freeze, history):
    freeze.mkdir(parents=True, exist_ok=False)
    source,release,raw,temp,archive=(freeze/name for name in ("s","release","raw","temp","source.zip"))
    raw.mkdir()
    temp.mkdir()

    def git(*args):
        return subprocess.check_output(["git","-C",str(repo),*args])

    head=git("rev-parse","HEAD").decode("ascii").strip()
    assert not git("status","--porcelain")
    baseline="8cca4eb3520bfe2c97bf28a1a58a80fdbd5b3952"
    git("merge-base","--is-ancestor",baseline,head)
    git("merge-base","--is-ancestor","28bd57ba17178e7c7779f1de8d160b365488ff64",head)
    assert not git("diff","--name-only",baseline,head,"--","源码","智能体/shadow_contract.py",
                   "智能体/shadow-tool-contract.json","智能体/shadow_runtime.py")
    git("archive","--format=zip","-o",str(archive),head)
    with ZipFile(archive) as bundle:
        bundle.extractall(source)
    env=dict(os.environ,TEMP=str(temp),TMP=str(temp),LAYERDESK_PYTHON=sys.executable,
             PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8")

    def invoke(label,argv,timeout=500):
        tick=monotonic()
        with (raw/(label+".log")).open("wb") as log:
            try:
                status=subprocess.run(list(map(str,argv)),env=env,cwd=source,stdout=log,stderr=subprocess.STDOUT,
                                      timeout=timeout).returncode
            except subprocess.TimeoutExpired:
                status=124
        (raw/(label+".exit")).write_text(str(status)+"\n",encoding="ascii")
        row=dict(name=label,status="PASS" if status==0 else "FAIL",exitCode=status,
                 wallTimeMs=int((monotonic()-tick)*1000))
        print(row,flush=True)
        return row

    command=[which("pwsh"),"-NoProfile","-File",source/"构建发行.ps1","-Destination",release]
    build=invoke("build",command)
    assert build["exitCode"]==0
    manifest=read(release/"发行清单.json")
    for name,fingerprint in manifest["sources"].items():
        assert sha256(git("show",head+":源码/"+name)).hexdigest()==fingerprint,name
    for name,fingerprint in manifest["files"].items():
        assert sha(release/name)==fingerprint,name
        if name.startswith("智能体/"):
            assert sha256(git("show",head+":"+name)).hexdigest()==fingerprint,name
    assert {p.relative_to(release).as_posix() for p in release.rglob("*") if p.is_file()}==set(manifest["files"])|{"发行清单.json"}
    prohibited=("ShadowFixture","NRTS_SHADOW_FIXTURE","B4RemediationProbe","FakeReviewBackend","CoordinationProbe",
                "ManagedProjectProbe","HypothesisCoreDriver","fixture-public-key","B5-SECRET-NEVER-A-KEY")
    binaries={name:sha(release/name) for name in ("NRTS.exe","层图工作台.exe")}
    assert len(set(binaries.values()))==1
    for name in binaries:
        data=(release/name).read_bytes()
        assert all(mark.encode() not in data and mark.encode("utf-16-le") not in data for mark in prohibited)
    copyfile(release/"发行清单.json",freeze/"B5-F-release-manifest.json")
    save(freeze/"B5-F-build-provenance.json",dict(status="PASS", frozenCommit=head,
         priorProviderCommit=baseline, B5D="e95d6f445c36613361ae059f462b9a41bb40b3e7",
         B4="28bd57ba17178e7c7779f1de8d160b365488ff64", archiveSha256=sha(archive), compiler=manifest["compiler"],
         executables=binaries, releaseFilesVerified=len(manifest["files"]), compiledSourcesVerified=len(manifest["sources"]),
         agentFilesMatchedToGit=sum(x.startswith("智能体/") for x in manifest["files"]),
         detectedTestSymbols=0, releaseDirectory=str(release), buildCommand=list(map(str, command))))

    tests=source/"验证"
    jobs=[
        ("headless","run_all",["--headless","--work",freeze/"h"],650),
        ("benchmark-replay","B5F/benchmark_replay",["--work",freeze/"r","--history",history],360),
        ("b4-write-boundary","b4_remediation_regression",["--work",freeze/"b4"],360),
        ("b3-hypothesis-evaluation","hypothesis_evaluation_regression",["--work",freeze/"he","--evaluate"],240),
        ("b3-dependency","dependency_regression",["--work",freeze/"dp"],240),
        ("b3-issue","durable_issue_regression",["--work",freeze/"di"],240),
    ]
    def check(job):
        label,module,args,timeout=job
        return invoke(label,[sys.executable,"-B",tests/(module+".py"),*args],timeout)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(check,jobs))
    available=(freeze/"h/results.json").is_file()
    suites=read(freeze/"h/results.json") if available else []
    for suite in suites:
        if "exitCode" in suite:
            name=Path(suite["name"]).name
            (freeze/"h"/(name+".exit")).write_text(str(suite["exitCode"])+"\n",encoding="ascii")
    report=dict(status="PASS" if all(r["exitCode"]==0 for r in results) else "FAIL",
                frozenCommit=head, tests=results,headless=suites,liveModelCalls=0,realProjectAccess=0)
    save(freeze/"B5-F-regression-results.json",report)
    if (freeze/"r/receipts/b5d-full.json").exists():
        capture=read(freeze/"r/receipts/b5d-full.json")
        assert capture["formalBefore"]==capture["formalAfter"] and len(capture["formalBefore"])==11
        save(freeze/"B5-F-integrity.json",dict(status="PASS", algorithm="SHA-256", sourceArchive=sha(archive),
             releaseManifest=sha(freeze/"B5-F-release-manifest.json"), executables=binaries,
             syntheticFormalBefore=capture["formalBefore"], syntheticFormalAfter=capture["formalAfter"],
             benchmarkScopeMonitor=capture["scopeMonitor"], productionGitDiff=[], realProjectAccess=0))
    return int(any(r["exitCode"]!=0 for r in results))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",required=True,type=Path)
    p.add_argument("--work",required=True,type=Path)
    p.add_argument("--history",required=True,type=Path)
    args=p.parse_args()
    sys.exit(run(args.repo,args.work,args.history))
