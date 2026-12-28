"""Trusted desktop entry. Only this process accepts a filesystem path."""
import argparse
import json
import os
from pathlib import Path

from . import agent_mode
from .intake import _plain
from .kernel import Problem, digest, packed, require
from .library import Library, _child, _identity
from .store import Workspace


def local_directory(value):
    path = Path(value).absolute()
    require(path.name and (os.name != "nt" or not path.drive.startswith("\\\\")),
            "launch.folder", "select a local project directory")
    require(path.is_dir() and all(_plain(p.lstat()) and not p.is_symlink()
                                 for p in (path, *path.parents)) and path.resolve(strict=True) == path,
            "launch.folder", "linked or missing directory")
    return path.resolve(strict=True)


def prepare(source, storage, *, editable_units=(), share_files=(), share_names=False):
    """Pin the chosen folder by path AND file identity. Do not create anything beneath it."""
    from .model_seed import policy
    editable_units=policy(editable_units)
    source = local_directory(source)
    storage = local_directory(storage)
    require(not storage.is_relative_to(source) and not source.is_relative_to(storage / "imports"),
            "launch.overlap", "choose a separate source directory")
    identity = _identity(source)
    token = digest(packed([os.path.normcase(str(source)), identity]).encode())[:32]
    (storage / "imports").mkdir(exist_ok=True)
    home = _child(storage, "imports", True)
    target = home / token
    spec = dict(projects=[dict(name=source.name[:80], folder="draft", draft=True, versions=True)], sources=[])
    fresh = not target.exists()
    if fresh:
        target.mkdir()
    target = _child(home, token, True)
    if fresh:
        Workspace(target / "draft")
        with (target / "library.json").open("x", encoding="utf-8") as f:
            f.write(packed(spec))
    manifest = _child(target, "library.json")
    require(manifest.stat().st_size <= 65536 and manifest.read_text("utf-8") == packed(spec),
            "launch.config", "import workspace manifest mismatch")
    library = Library(manifest, target / "draft")
    library.project_workbench = True
    project = library.projects[library.default]
    project.update(inbox=source.name, inbox_id=identity, approved=source, authoring=["Workshop.sysml"], behavior=True,
                   model_editable=editable_units)
    if share_files or share_names:
        from .engineering_files import category,READABLE
        from .intake import resolve,identity as document_id,_read
        grants,designs,probes={},{},{}
        for value in share_files:
            parts=value.replace("\\","/").split("/")
            require(all(p and p not in (".","..") and ":" not in p for p in parts),"launch.share","relative file required")
            file=resolve(library,library.default,parts)
            ext=file.suffix.lower()
            if ext in (".epro",".epro2"):
                dest,limit=designs,40
            elif category(value) in READABLE|{"code"}:
                dest,limit=probes,8
            elif ext in (".md",".txt",".csv",".xlsx",".docx",".pdf",".pptx"):
                dest,limit=grants,24
            else:
                raise Problem("launch.share","unsupported source")
            require(file.is_file() and file.stat().st_size<=limit*1024**2,"launch.share","source too large")
            dest[document_id(parts)]=digest(_read(library,library.default,parts,limit*1024**2))
        project.update(excerpt_grants=grants,share_names=bool(share_names),
                       design_grants=designs,probe_grants=probes)
    for p in library.projects.values():
        if p.get("parent")==library.default:
            from .variants import AUTHORITY
            p.update({a:project[a] for a in AUTHORITY if a in project})
    return library


def choose():
    import tkinter
    from tkinter import filedialog
    window = tkinter.Tk()
    try:
        window.withdraw()
        return filedialog.askdirectory(parent=window, title="选择原始工程资料目录 · 只读", mustexist=True)
    finally:
        window.destroy()


def choose_context(source):
    """A native picker, never a browser-supplied grant. Cancel aborts this launch."""
    import tkinter
    from tkinter import filedialog,messagebox
    root=Path(source).resolve(strict=True)
    window=tkinter.Tk()
    window.withdraw()
    try:
        chosen=[]
        while True:
            files=filedialog.askopenfilenames(parent=window,initialdir=root,
                title="选择允许在线分析的工程文件（可多选）")
            if not files:
                return None
            if any(not Path(f).is_relative_to(root) for f in files):
                messagebox.showwarning("范围不符","只能选择当前工程目录内的文件。",parent=window)
                continue
            chosen=list(dict.fromkeys([*chosen,*(Path(f).relative_to(root).as_posix() for f in files)]))
            if not messagebox.askyesno("已选 "+str(len(chosen))+" 份","继续从其他子目录选择吗？",
                                       default="no",parent=window):
                break
        prompt=("本次启动允许在线模型在提问时读取下列文件的文档、代码或机械文本摘录，电路设计仅开放板名、器件与网络标签。"
                "文件内容变化后授权失效。请排除密钥和不允许外发的资料。\n\n"+"\n".join(chosen))
        if not messagebox.askokcancel("确认本次资料范围",prompt,parent=window,default="cancel"):
            return None
        names=messagebox.askyesno("工程对象名称","同时允许在线模型读取工程中的对象名称吗？",
                                   default="no",parent=window)
        return chosen,names
    finally:
        window.destroy()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Open a local, isolated native engineering draft")
    parser.add_argument("--source", type=Path, help="read-only folder, selected on this host")
    parser.add_argument("--share-file",action="append",default=[],metavar="RELATIVE_PATH",
                        help="share excerpts of this file snapshot or board labels for this launch")
    parser.add_argument("--choose-context",action="store_true",help="pick files to share for this launch only")
    parser.add_argument("--share-names",action="store_true",help="share model object names during this launch")
    parser.add_argument("--editable-unit", action="append", default=[], metavar="FILE.sysml",
                        help="allow typed edits to this imported copy only, repeat for other top-level files")
    parser.add_argument("--storage", type=Path, default=os.environ.get("NRTS_STORAGE"))
    parser.add_argument("--check", action="store_true", help="check dependencies without selecting a folder")
    parser.add_argument("--no-browser", action="store_true")
    agent_mode.add_option(parser)
    args = parser.parse_args(argv)
    if not args.storage:
        parser.error("specify --storage or set NRTS_STORAGE")
    if args.check:
        import tkinter
        from . import web
        local_directory(args.storage)
        require(Path(os.environ.get("NRTS_SYSML", "")).is_file()
                and Path(os.environ.get("NRTS_LIB", "")).is_dir(), "launch.runtime", "toolkit not found")
        from .versions import git_executable
        provider = agent_mode.check_label(agent_mode.create(args.agent))
        print("NRTS ready", tkinter.TkVersion, web.__name__)
        print("Local Git versions:", "available" if git_executable() else "Git not found")
        print(provider)
        return
    source = args.source or choose()
    if not source:
        return
    if args.choose_context:
        if args.share_file or args.share_names or args.agent=="local":
            parser.error("--choose-context needs online mode without preset grants")
        chosen=choose_context(source)
        if not chosen:
            return
        args.share_file,args.share_names=chosen
    agent = agent_mode.create(args.agent)
    lib = prepare(source, args.storage, editable_units=args.editable_unit,
                  share_files=args.share_file,share_names=args.share_names)
    from .web import serve
    serve(lib.workspace(lib.default), not args.no_browser, library=lib, agent=agent, local=args.agent=="local")


if __name__ == "__main__":
    try:
        main()
    except (OSError, Problem) as e:
        print(json.dumps(dict(error=getattr(e, "code", "launch.io"),
                              detail=getattr(e, "details", "无法打开目录，请检查访问权限。")), ensure_ascii=False))
        raise SystemExit(1)
