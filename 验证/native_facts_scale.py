"""Measure separate Python and native processes on a deterministic large design."""
import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from native_facts_regression import ROOT, PCB, line, zip_bytes
from native_facts import canonical


class MemoryCounters(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                *((name, ctypes.c_size_t) for name in ("peakWorking", "working", "quotaPeakPaged", "quotaPaged",
                                                      "quotaPeakNonPaged", "quotaNonPaged", "pagefile", "peakPagefile"))]


def measure(args):
    kernel32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    psapi.GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD)
    begin = time.perf_counter()
    with subprocess.Popen(args) as process:
        handle = kernel32.OpenProcess(0x410, False, process.pid)
        peak = 0
        try:
            while process.poll() is None:
                row = MemoryCounters()
                row.cb = ctypes.sizeof(row)
                if handle and psapi.GetProcessMemoryInfo(handle, ctypes.byref(row), row.cb):
                    peak = max(peak, row.peakWorking)
                if time.perf_counter() - begin > 120:
                    process.kill()
                    raise TimeoutError("native facts large design exceeded 120 seconds")
                time.sleep(0.02)
            assert process.returncode == 0 and peak > 0, (process.returncode, peak)
        finally:
            if handle:
                kernel32.CloseHandle(handle)
    return {"seconds": round(time.perf_counter()-begin, 3), "peakWorkingSetBytes": peak}


def run(work):
    limit = 12000
    rows = [line("DOCHEAD", {"docType": "PCB", "uuid": PCB}), line("NET", {}, canonical(["NET","N"]))]
    rows.append(line("COMPONENT", {}, "component"))
    rows.extend(line("PAD_NET", {"padNet":"N"}, canonical(["PAD_NET","component",str(n),"p"+str(n)]))
                for n in range(limit))
    source = work / "large.epro2"
    source.write_bytes(zip_bytes({"project2.json":"{}", "large.epru":"".join(rows)}))
    released = work / "python.json"
    independent = work / "csharp.json"
    py = measure([sys.executable, "-B", str(ROOT/"智能体/native_facts.py"), str(source),
                  str(released), "--project", "scale", "--document", "fixture"])
    native = measure([str(ROOT/"NRTS.exe"), "--native-facts-export", str(source), "scale", "fixture", str(independent)])
    assert released.read_bytes() == independent.read_bytes()
    data = json.loads(released.read_text(encoding="ascii"))
    assert len([e["id"] for e in data["entities"] if e["kind"]=="Pad"]) == limit
    for predicate in ("componentOwnsPad","padOnNet"):
        assert len({f["factId"] for f in data["facts"] if f["predicate"]==predicate}) == limit
    summary = {"status":"PASS","pads":limit,"sourceBytes":source.stat().st_size,"packageBytes":released.stat().st_size,
               "fingerprint":data["fingerprint"],"python":py,"csharp":native}
    (work/"results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    if args.work:
        args.work.mkdir(parents=True)
        run(args.work)
    else:
        with tempfile.TemporaryDirectory(prefix="nrts-facts-scale-") as folder:
            run(Path(folder))
