"""Local workbench entry and deterministic engineering replay."""
from __future__ import annotations
import argparse
import os
import sys
from pathlib import Path
import tempfile
from ..kernel import Problem,require,packed,digest
from . import BASE
from .bundle import bundle_study, inspect_archive
from .evidence import Basis
from .handoff import export,Receiver,pins
from .runtime import Runtime
from .server import serve,explain
from .snapshot import read
from .study import Study,CANDIDATE,write
from .client import EXE


def setup(package,temp):
    # Use the validated workbench and the packaged successor as distinct runtimes.
    deps=Path(os.environ.get('NRTS_DEPS',package/'deps'))
    env=dict(NRTS_STORAGE=temp/'store',SYSMLV2_CACHE_DIR=temp/'cache',TEMP=temp,TMP=temp)
    os.environ.update({k:str(v)for k,v in env.items()})
    tempfile.tempdir=str(temp)
    defaults=dict(NRTS_LIB=deps/'sysml2/library',
        NRTS_SYSML=deps/'toolkit/sysmlv2-0.13.1-x86_64-pc-windows-msvc/sysmlv2.exe',
        NRTS_OPENSYSML=package/'tools/sysml.exe')
    for key,value in defaults.items():
        if value.exists():
            os.environ[key]=str(value)
    rt=Runtime()
    expect=read(package/'study/evidence/study.json')
    require(rt.identity==expect['identity'],'eda.runtime','library version')
    return rt


def output_directory(p,basis,package):
    p=Path(p).resolve()
    require(not p.exists() and not p.is_relative_to(package)
           and all(not p.is_relative_to(v.parent)for v in basis.paths.values()),
           'eda.output','output must be a new directory outside the source and package')
    return p


def run(package,work,options):
    package=Path(package).resolve(strict=True)
    record=package/'study'
    rt=setup(package,work)
    expected=read(record/'interface/pins.json')
    if options.bind:
        from .manager import inspect_for_manager
        def read_current():
            path=options.bind
            require(path.is_file() and not path.is_symlink() and path.stat().st_size<=2*1024**2,
                    'eda.input','expected a local project context')
            return read(path)
        attachment=inspect_for_manager(record,Basis.read(),expected,read_current,runtime=rt)
        print(packed(attachment.model_dump(mode='json')),flush=True)
        return 0
    print('四工位控制板 · 隔离工作台　基线 '+BASE[:7],flush=True)
    print('正在核对 F 盘原件、模型和工具版本，请稍候。',flush=True)
    if options.verify or options.replay or options.archive:
        basis=Basis.read()
        if options.archive:
            receipt=inspect_archive(options.archive,basis,read(options.pins)if options.pins else expected,
                        runtime=rt,parent=work)
        else:
            receipt=Receiver().inspect(record,basis,expected,runtime=rt if options.replay else None)
        print('复核完成。已重建试验归档及几何测量，原件未变动。',flush=True)
        if options.replay or options.archive:
            print('两种建模工具均已重新求值，包含未定实例对照。')
        print('连接',receipt['links'],'条，检查',receipt['checks'],'项。仍待评审，未批准发布。')
        print('交接摘要',receipt['submission'])
    elif options.rebuild:
        from .server import JOBS
        basis=Basis.read()
        target=output_directory(options.rebuild,basis,package)
        require(basis.hashes==read(record/'evidence/source.json')['files'],'source.stale','revision')
        require(digest(EXE.read_bytes())==read(record/'evidence/study.json')['clientHash'],'eda.client_version','drift')
        s=Study(work/'new',basis,progress=lambda k:print(JOBS.get(k,k),flush=True))
        s.start()
        s.repour()
        groups=s.search(options.margin)
        print('各组可选数',*[g['feasible']for g in groups],flush=True)
        if not all(x['feasible']for x in groups):
            print('指定留量下无组合。已停止，不写出候选。')
            return 3
        s.trial()
        s.propose()
        s.repeat()
        s.evaluate(rt)
        s.save()
        p=export(s.root,basis)
        Receiver().inspect(s.root,basis,pins(p))
        target.mkdir(parents=True)
        write(target/CANDIDATE,(s.out/CANDIDATE).read_bytes())
        write(target/'pins.json',pins(p))
        bundle_study(s.root,target/'OpenSysML-review.zip')
        print('本次为固定步骤复算。所有结果仅供评审，原件未变动。')
        print('与交付候选完全相同' if p.ChangeSet.candidate==expected['candidate']else'另一个试验副本')
        print(target)
    else:
        serve(package,work,open_browser=not options.no_browser)
    return 0


def main(package=None,args=None):
    p=argparse.ArgumentParser(description='核查、重放或以新建的临时工程打开本机工作台。',allow_abbrev=False)
    if package is None:
        p.add_argument('--package',type=Path,default=Path.cwd())
    else:
        p.set_defaults(package=package)
    p.add_argument('--no-browser',action='store_true',help='仅显示本机地址，保持服务运行')
    action=p.add_mutually_exclusive_group()
    action.add_argument('--verify',action='store_true',help='核对实测包、F 盘文件、归档与几何')
    action.add_argument('--replay',action='store_true',help='重新执行全部建模检查和未定实例对照')
    action.add_argument('--archive',type=Path,metavar='FILE',help='复核单独导出的交接压缩包')
    action.add_argument('--bind',type=Path,metavar='CONTEXT',help='按本机工程管理上下文只读绑定交付方案，输出待评审记录')
    action.add_argument('--rebuild',type=Path,metavar='NEW_FOLDER',help='在新的本机临时副本重做板级检查，不使用在线模型')
    p.add_argument('--pins',type=Path,help='接收其他版本时传入调用方独立确认的 pins.json')
    p.add_argument('--margin',type=int,default=10,help='重做时每组定位孔额外留量，单位为微米，范围为 0 至 50')
    opts=p.parse_args(args)
    if not 0<=opts.margin<=50 or (opts.pins and not opts.archive):
        p.error('请检查留量及独立校验文件的用法。')
    try:
        with tempfile.TemporaryDirectory(prefix='nrts-eda-')as folder:
            return run(opts.package,Path(folder).resolve(),opts)
    except KeyboardInterrupt:
        return 130
    except FileNotFoundError as exc:
        print('缺少所需的本机文件，无法沿用旧结论。请核对运行说明和文件位置。',file=sys.stderr)
        print(exc.filename or '',file=sys.stderr)
    except Problem as exc:
        print(explain(exc),'（'+exc.code+'）',file=sys.stderr)
    except Exception as exc:
        print('复核没有完成。请确认文件完整、版本匹配、目录可读写。',type(exc).__name__,file=sys.stderr)
    return 2

if __name__=='__main__':
    raise SystemExit(main())
