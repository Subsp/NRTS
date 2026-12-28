"""Windows offline source-revision and coherent-topology transaction regression."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]


def run(work):
    binary = work / "SourceVersionProbe.exe"
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([str(compiler), "/nologo", "/nowarn:0649", "/codepage:65001", "/define:NRTS_STORAGE_PROBE",
                    "/target:exe", "/platform:x64", "/main:NrtsSourceVersionProbe.Program", "/out:" + str(binary),
                    "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll", "/reference:System.Web.Extensions.dll",
                    "/reference:Microsoft.CSharp.dll",
                    *map(str, sorted((REPO / "源码").glob("*.cs"))), str(REPO / "验证/SourceVersionProbe.cs")], check=True)
    shutil.copytree(REPO / "建模规范", work / "建模规范")
    results = []

    def call(operation, root):
        subprocess.run([binary, operation, root], check=True, timeout=30)

    def fixture(name, legacy=False):
        root = work / name
        call("init-legacy" if legacy else "init", root)
        return root

    def snapshot(root):
        names = {"对象.json", "关系.json", "维度.json", "视图.json", ".nrts-sources.json", ".nrts-topology.json"}
        return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in root.rglob("*") if p.is_file() and p.name in names}

    def paused(root, operation, step):
        signal = work / (root.name + ".signal")
        env = {**os.environ, "NRTS_TEST_BARRIER": str(signal), "NRTS_TEST_STEP": step}
        process = subprocess.Popen([binary, operation, root], env=env)
        deadline = time.monotonic() + 20
        while not signal.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(.02)
        if not signal.exists():
            process.kill()
            process.wait()
            raise AssertionError("Did not reach " + step)
        return process

    for operation in ["sources", "alias", "roundtrip", "later-edit", "source-pending", "tamper", "parameters", "missing-catalog"]:
        call(operation, fixture(operation))
        results.append(operation)

    call("format", fixture("format", legacy=True))
    results.append("legacy opens without migration; first revision publishes format gate")
    root = fixture("kill-format", legacy=True)
    original = snapshot(root)
    process = paused(root, "enable", "source-format-written")
    process.kill()
    process.wait()
    call("reopen", root)
    assert snapshot(root) == original
    results.append("format gate + source selection crash/reopen")

    with tempfile.TemporaryDirectory(prefix="nrts source alias-") as directory:
        root = Path(directory).resolve() / "project with long folder name"
        call("init-legacy", root)
        get_short = ctypes.windll.kernel32.GetShortPathNameW
        get_short.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
        get_short.restype = ctypes.c_uint32
        buffer = ctypes.create_unicode_buffer(32768)
        length = get_short(str(root), buffer, len(buffer))
        assert 0 < length < len(buffer), "Cannot resolve the existing test project's short path"
        if buffer.value.casefold() == str(root).casefold():
            results.append("short-path lock: skipped (test volume does not expose an 8.3 alias)")
        else:
            subprocess.run([binary, "path-alias", root, buffer.value], check=True, timeout=30)
            first = paused(root, "hold-lock", "source-lock-held")
            second = subprocess.Popen([binary, "acquire-lock", buffer.value])
            try:
                time.sleep(.4)
                assert second.poll() is None, "Short-path spelling bypassed the project lock"
                (work / (root.name + ".signal.release")).touch()
                assert first.wait(timeout=10) == 0 and second.wait(timeout=10) == 0
            finally:
                for process in (first, second):
                    if process.poll() is None:
                        process.kill()
                        process.wait()
            results.append("two processes share the same lock through long and 8.3 project paths")

    for step in ["object-written", "version-recorded", "version-index-written"]:
        root = fixture("kill-apply-" + step)
        original = snapshot(root)
        process = paused(root, "apply", step)
        process.kill()
        process.wait()
        assert (root / ".nrts-transaction.json").exists()
        call("reopen", root)
        assert snapshot(root) == original, step
        assert not (root / ".nrts-transaction.json").exists()
        results.append("apply crash/reopen: " + step)

    for step in ["version-undo-written", "version-undo-index-written"]:
        root = fixture("kill-undo-" + step)
        call("apply", root)
        original = snapshot(root)
        process = paused(root, "undo", step)
        process.kill()
        process.wait()
        assert (root / ".nrts-transaction.json").exists()
        call("reopen", root)
        assert snapshot(root) == original, step
        results.append("undo crash/reopen: " + step)

    (work / "source-version-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, help="New directory for isolated fixtures and logs")
    args = parser.parse_args()
    if args.work:
        args.work.mkdir(parents=True, exist_ok=False)
        run(args.work.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="nrts-source-version-") as directory:
            run(Path(directory))
