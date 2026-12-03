"""Windows desktop probes, using a private desktop and disposable project data."""
import argparse
import ctypes as ct
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def fixture(path, n, relation_count, docs):
    # A board contains ten units; normal browsing expands one board at a time.
    groups = max(1, (n-1)//11)
    parts = []
    def part(directory, label, ports):
        directory.mkdir(parents=True, exist_ok=True)
        save(directory/"对象.json", dict(id=label,name=label,ports=ports))
    part(path, "root", [])
    boards = [path/f"board{i:03}" for i in range(groups)]
    for board in boards:
        part(board, board.name, [])
    for i in range(n-groups-1):
        directory = boards[i%groups]/f"unit{i:04}"
        part(directory, directory.name, [dict(id=f"p{j}",name=f"P{j}",side=("left","right")[j%2],dimension="电子") for j in range(6)])
        parts.append(directory)
    edges = []
    for k in range(relation_count):
        i, j = k%len(parts), k//len(parts)
        a, b = parts[i], parts[(i+groups)%len(parts)]
        edges.append(dict(id=f"e{k}",name="连接",dimension="电子",
                          **{"from":dict(node=a.name,port=f"p{j%6}"),"to":dict(node=b.name,port=f"p{(j+1)%6}")}))
    save(path/"关系.json",dict(edges=edges))
    save(path/"视图.json",dict(positions={},folded=[d.name for d in boards]))
    (path/"说明.txt").write_text("NX1 operating supply is 3.3 V.",encoding="utf-8")
    for k in range(docs-1):
        (parts[k%len(parts)]/f"source{k}.txt").write_text(f"source {k}",encoding="utf-8")


def private_run(exe, args, timeout=120, window_labels=(), on_timeout=None):
    user = ct.WinDLL("user32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    class Startup(ct.Structure):
        _fields_ = [("size", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR)] + [
            (key, w.DWORD) for key in "x y width height cols rows fill flags".split()] + [
            ("show", w.WORD), ("extra",w.WORD),("data",ct.c_void_p),("hin",w.HANDLE),("hout",w.HANDLE),("herr",w.HANDLE)]
    class Child(ct.Structure):
        _fields_ = [("proc", w.HANDLE), ("thread",w.HANDLE),("pid",w.DWORD),("tid",w.DWORD)]
    user.CreateDesktopW.argtypes=[w.LPCWSTR,w.LPCWSTR,ct.c_void_p,w.DWORD,w.DWORD,ct.c_void_p]
    user.CreateDesktopW.restype=w.HANDLE
    kernel.CreateProcessW.argtypes=[w.LPCWSTR,w.LPWSTR,ct.c_void_p,ct.c_void_p,w.BOOL,w.DWORD,ct.c_void_p,w.LPCWSTR,ct.POINTER(Startup),ct.POINTER(Child)]
    kernel.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD]
    kernel.TerminateProcess.argtypes=[w.HANDLE,w.UINT]
    kernel.GetExitCodeProcess.argtypes=[w.HANDLE,ct.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes=[w.HANDLE];user.CloseDesktop.argtypes=[w.HANDLE]
    name = "nrts-test-"+uuid.uuid4().hex
    desktop = user.CreateDesktopW(name,None,None,0,0x1ff,None)
    if not desktop:
        raise ct.WinError(ct.get_last_error())
    try:
        si=Startup();si.size=ct.sizeof(si);si.desktop=name;p=Child()
        command=ct.create_unicode_buffer(subprocess.list2cmdline([str(exe),*map(str,args)]))
        if not kernel.CreateProcessW(str(exe),command,None,None,False,0,None,str(exe.parent),ct.byref(si),ct.byref(p)):
            raise ct.WinError(ct.get_last_error())
        kernel.CloseHandle(p.thread)
        try:
            if window_labels:
                confirm_window(user, desktop, p.pid, window_labels)
            if kernel.WaitForSingleObject(p.proc,timeout*1000)!=0:
                try:
                    if on_timeout is not None:
                        on_timeout(p.pid)
                finally:
                    kernel.TerminateProcess(p.proc,3);kernel.WaitForSingleObject(p.proc,3000)
                raise TimeoutError("isolated probe timed out: "+str(args))
            code=w.DWORD();kernel.GetExitCodeProcess(p.proc,ct.byref(code));return code.value
        finally:
            kernel.CloseHandle(p.proc)
    finally:
        user.CloseDesktop(desktop)


def confirm_window(user, desktop, pid, labels):
    import time
    callback=ct.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    user.EnumDesktopWindows.argtypes=[w.HANDLE,callback,w.LPARAM]
    user.EnumChildWindows.argtypes=[w.HWND,callback,w.LPARAM]
    user.GetWindowThreadProcessId.argtypes=[w.HWND,ct.POINTER(w.DWORD)]
    user.SendMessageTimeoutW.argtypes=[w.HWND,w.UINT,w.WPARAM,ct.c_void_p,w.UINT,w.UINT,ct.POINTER(ct.c_size_t)]
    user.PostMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
    def title(h):
        buf=ct.create_unicode_buffer(2048);got=ct.c_size_t()
        user.SendMessageTimeoutW(h,13,len(buf),buf,2,120,ct.byref(got))
        return buf.value
    limit=time.monotonic()+20;observed=set()
    while time.monotonic()<limit:
        top=[]
        @callback
        def visit(h,_):
            owner=w.DWORD();user.GetWindowThreadProcessId(h,ct.byref(owner))
            if owner.value==pid: top.append(h)
            return True
        user.EnumDesktopWindows(desktop,visit,0)
        for h in top:
            if not title(h).startswith("NRTS"): continue
            values=[title(h)]
            @callback
            def child(k,_):
                values.append(title(k));return True
            user.EnumChildWindows(h,child,0)
            observed.update(v for v in values if v)
            if all(any(word in v for v in values) for word in labels):
                user.PostMessageW(h,0x10,0,0);return
        time.sleep(.08)
    for h in top: user.PostMessageW(h,0x10,0,0)
    raise AssertionError((labels,sorted(observed)[:20]))


def compare_render(project):
    from PIL import Image, ImageChops, ImageStat
    import pypdfium2 as pdf
    stats = []
    with pdf.PdfDocument(project/"cases.pdf") as doc:
        for i,page in enumerate(doc):
            with Image.open(project/f"desktop-{i+1}.png") as native:
                reference=page.render(scale=360/page.get_width()).to_pil().convert("RGB").resize(native.size)
                delta=ImageChops.difference(native.convert("RGB"),reference)
                mean=max(ImageStat.Stat(delta).mean)
                assert mean < 4.0,(i,mean)
                stats.append(mean)
    save(project/"render-comparison.json",stats)


def run(base, quick=False, core_only=False):
    base=base.resolve();base.mkdir(parents=True,exist_ok=True)
    target=Path(tempfile.mkdtemp(prefix="desktop-",dir=base))
    for name in ("建模规范","智能体"):
        shutil.copytree(ROOT/name,target/name,ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("NRTS.exe","NRTS.exe.config","pdfium.dll","发行清单.json"):
        shutil.copy2(ROOT/name,target/name)
    cc=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    exe=target/"WorkbenchChecks.exe"
    shutil.copy2(ROOT/"NRTS.exe.config",str(exe)+".config")
    subprocess.run([str(cc),"/nologo","/nowarn:0649","/codepage:65001","/platform:x64","/target:winexe","/main:WorkbenchChecks","/optimize+",
                    "/out:"+str(exe),"/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll","/reference:System.Web.Extensions.dll",
                    "/reference:Microsoft.CSharp.dll",str(HERE/"WorkbenchChecks.cs"),*map(str,sorted((ROOT/"源码").glob("*.cs")))],check=True)
    release=target/"clean-release"
    metadata=json.loads((ROOT/"发行清单.json").read_text(encoding="utf-8-sig"))
    import hashlib
    for name in [*metadata["files"],"发行清单.json"]:
        file=release/name;file.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,file)
        if name in metadata["files"]: assert hashlib.sha256(file.read_bytes()).hexdigest()==metadata["files"][name]
    sample=target/"minimal-project";save(sample/"对象.json",dict(id="minimal",name="独立启动验证",ports=[]))
    assert private_run(release/"NRTS.exe",[],window_labels=("新建工程","打开工程"))==0
    assert private_run(release/"NRTS.exe",[sample],window_labels=("独立启动验证","一键建立"))==0
    (release/"建模规范"/"拓扑语义.json").rename(release/"hidden-rules.json")
    assert private_run(release/"NRTS.exe",[sample],window_labels=("发行包缺少","拓扑语义.json","新建工程"))==0
    save(base/"standalone.json",dict(no_arguments="welcome",valid_project="workbench",missing_rules="named diagnostics",checksums=len(metadata["files"])))
    cases=[("core",0,0), (50,100,10)]
    if core_only:
        cases=cases[:1]
    elif not quick:
        cases += [(200,500,100),(1000,2000,1000)]
    for n,edges,docs in cases:
        project=target/f"project-{n}";log=base/f"desktop-{n}.jsonl"
        if log.exists():
            raise FileExistsError(log)
        args=[project, log]
        if n=="core":
            args.append("core")
            project.mkdir()
            import pypdfium2 as pdf
            shutil.copyfile(HERE/"fixtures"/"cases.pdf",project/"cases.pdf")
            with pdf.PdfDocument(project/"cases.pdf") as doc:
                save(project/"expected.json",[page.get_textpage().get_text_bounded() for page in doc])
        else:
            fixture(project,n,edges,docs)
        code=private_run(exe,args,180)
        content=log.read_text(encoding="utf-8-sig") if log.exists() else "no report"
        print(n,content[-1050:],flush=True)
        if code: raise RuntimeError(content[-4500:])
        if n=="core":
            compare_render(project)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--work",type=Path)
    ap.add_argument("--quick",action="store_true")
    ap.add_argument("--core-only",action="store_true")
    opts=ap.parse_args()
    run(opts.work or Path(tempfile.mkdtemp(prefix="nrts-qa-")),opts.quick,opts.core_only)
