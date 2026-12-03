"""Measure three independent reader workers. Test originals live in a temporary directory."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"智能体"))
from reader import Source


def worker(path):
    class Counters(ctypes.Structure):
        _fields_=[("cb",ctypes.c_uint32),("faults",ctypes.c_uint32)]+[(name,ctypes.c_size_t) for name in
               ("peak","working","pagedPeak","paged","nonpagedPeak","nonpaged","page","pagePeak","private")]
    clock=time.perf_counter()
    src=Source(Path(path))
    c=Counters();c.cb=ctypes.sizeof(c)
    measure=ctypes.windll.psapi.GetProcessMemoryInfo
    measure.argtypes=[ctypes.c_void_p,ctypes.POINTER(Counters),ctypes.c_uint32]
    if not measure(ctypes.c_void_p(-1),ctypes.byref(c),c.cb): raise ctypes.WinError()
    return dict(count=src.count,peakWorkingSet=c.peak,seconds=time.perf_counter()-clock)


def run():
    with tempfile.TemporaryDirectory(prefix="nrts-limits-") as base:
        tmp=Path(base);file=tmp/"text.txt"
        for data,expected in [(b"",0),("相机\n说明".encode("utf-16"),2),("相机".encode("utf-8-sig"),1),(b"abc",1)]:
            file.write_bytes(data);assert Source(file).count==expected
        for data in ("相机".encode("gbk"),"NX1".encode("utf-16-le")):
            file.write_bytes(data)
            try: Source(file)
            except ValueError as error: assert "UTF-" in str(error)
            else: raise AssertionError("ambiguous encoding accepted")
        line=b"x"*1023+b"\n"
        file.write_bytes(line*(10*1024))
        with ThreadPoolExecutor(max_workers=3) as pool:
            def invoke(_):
                return json.loads(subprocess.check_output([sys.executable,"-B",__file__,"--worker",str(file)],text=True,encoding="utf-8"))
            workers=list(pool.map(invoke,range(3)))
        assert all(w["count"]==10240 for w in workers)
        for size in (100,300):
            with file.open("wb") as stream: stream.truncate(size*1024*1024)
            try: Source(file)
            except ValueError as error: assert "64 MiB" in str(error)
            else: raise AssertionError("oversize accepted")
        print(json.dumps(dict(test="VAL-03",workers10MiB=workers,rejectedMiB=[100,300],encodings="empty,bom,utf8,utf16; GBK and ambiguous UTF16 actionable"),ensure_ascii=False))
if __name__=="__main__":
    if len(sys.argv)>1:
        print(json.dumps(worker(sys.argv[-1])))
    else:
        run()
