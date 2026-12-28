"""CLI for the isolated package, also usable from a configured NRTS source checkout."""
from __future__ import annotations
import argparse,sys,os,json,zipfile,hashlib
from pathlib import Path
from .workflow import generate,describe_error
from .input import Halt,check,unique_json
from .origin import RAIN
from .bench import simulation,spicepath
from .system import parse,validate_native
from .handoff import bind,inspect_packet
from .route import EXE as ROUTER
from .audit import audit
from .engine import synthesis
from ..electronics.runtime import Runtime
from ..electronics.client import EXE as EDITOR
from ..agent.executable import discover
from ..kernel import digest,Problem

def self_test(root,all_cases=False):
    rt=Runtime()
    check(rt.identity['current']['library']==dict(count=94,sha256='40f6ad5ea478c1d9905c35d86e7b2d06c4b6c34aac3907aa22b55eda79e369c7'),'library','本机标准库版本不同。')
    print('已识别两个系统模型内核和 94 份标准库文件。')
    check(ROUTER.is_file(),'router','缺少布线求解器。')
    print('已找到布线求解器和仿真器。',spicepath().name)
    check(EDITOR.is_file(),'client','未找到本机嘉立创专业版。')
    print('已定位编辑器。实际版本在重开候选工程时再次核对。')
    try:discover();print('已定位 Codex。联网提案需登录，本次未联网。')
    except Exception:print('未找到 Codex。离线模型复算可独立运行。')
    root=Path(root)
    inputs=json.loads((root/'bundle.json').read_bytes())
    for k in inputs if all_cases else ('A02',):
        x=inputs[k];project=root/'cases'/k
        receipt=inspect_packet(json.loads((project/'handoff.json').read_bytes()),project)
        from .origin import read_original
        d=parse(x['source'],basis=read_original()if x['design'].get('origin')else None)
        check(d==x['design']and receipt['snapshot']==x['revision']==digest(x['source'].encode()),'proposal','设计预览和模型不一致。')
        m=validate_native(x['source'],d,rt)
        check(len(m['bindings'])==x['info']['connectedPins'],'pin','实际接线数量不同。')
        sim,_=simulation(d)
        check(sim['checks']==x['simulate']['checks'],'test','本机数值与样本记录不同。')
        native=None;metrics=None
        if x['board']is not None:
            metrics=audit(d,x['board'])
            check(metrics['ok']and metrics['connected']==x['info']['networks'],'test','几何检查没有通过。')
            from .native_verify import replay_native
            native=unique_json((project/'editor.json').read_bytes())
            replay_native(project,d,x['board'],native)
        else:
            check(receipt['candidate']is None and receipt['blockingFailures']>0,'test','拦截记录异常。')
        from .rules import rulebook
        checkdata,body,law=rulebook(d,x['board'],metrics,sim,native,x['source'],rt)
        check(checkdata['agreed']==checkdata['checked'] and checkdata['verdicts']==x['checks']['verdicts']
            and digest(body.encode())==receipt['evidenceDigest'] and digest(law.encode())==receipt['ruleLibrary'],
            'test','两套内核的证据结果与发行记录不一致。')
        if k=='A02':
            b,g=synthesis(d,lambda s:None)
            check(g['ok'] and g['connected']==3,'route','布线实测未通过。')
        print(k,'引脚',x['info']['ports'],'电气检查',len(sim['checks']),'证据断言',checkdata['checked'],
             '阻断',checkdata['blockingFailed'],'诊断',checkdata['diagnosticFailed'],
             '工程重建与两种原生网表复核一致' if native else '已确认无候选板',flush=True)
    print('离线自检完成。未打开编辑器，未修改工程。')

def main(package=None,argv=None):
    parser=argparse.ArgumentParser(prog='NRTS',description='本机低压试验电路设计 · 只生成独立副本')
    p=parser.add_mutually_exclusive_group()
    p.add_argument('--serve',action='store_true',help='启动本机工作台')
    p.add_argument('--self-test',action='store_true',help='离线运行内核和求解器自检')
    p.add_argument('--verify-all',action='store_true',help='重算所有内置设计的数值、几何和连接')
    p.add_argument('--bind',type=Path,help='核验交接目录，需要 --context')
    p.add_argument('--model',type=Path,help='从本地 Circuit.sysml 生成修订')
    p.add_argument('--proposal','--json',type=Path,help='从本地逐脚提案生成')
    p.add_argument('--prompt',help='联网设计一段公开需求，需要 --online')
    p.add_argument('--prompt-file',type=Path,help='从公开需求文本生成，需要 --online')
    p.add_argument('--rainlily',action='store_true',help='从已核对的 F 盘原件重排')
    parser.add_argument('--context',type=Path,help='由工程管理宿主导出的当前上下文')
    parser.add_argument('--online',action='store_true',help='仅允许发送所提供的公开需求、目录及模型纠错信息')
    parser.add_argument('--out',type=Path,help='保存新项目的目录，必须尚不存在')
    parser.add_argument('--port',type=int,default=0,help='仅监听 127.0.0.1，默认分配空闲端口')
    parser.add_argument('--no-browser',action='store_true',help='只显示服务地址')
    opt=parser.parse_args(argv)
    try:
        if opt.online and opt.prompt is None and not opt.prompt_file:parser.error('--online 仅用于公开的文字需求。')
        if opt.bind:
            if not opt.context:parser.error('请提供工程管理上下文。')
            print(json.dumps(bind(opt.bind,lambda:unique_json(opt.context.read_bytes())),ensure_ascii=False,indent=2));return 0
        if opt.self_test or opt.verify_all:
            check(package is not None,'package','请使用发行包中的 start.py。')
            self_test(package,opt.verify_all);return 0
        kw={}
        if opt.model:kw=dict(mode='model',source=opt.model.read_text(encoding='utf-8-sig'))
        elif opt.proposal:kw=dict(mode='proposal',proposal=unique_json(opt.proposal.read_bytes()))
        elif opt.prompt is not None or opt.prompt_file:
            if not opt.online:parser.error('尚未确认联网提交文字。请为公开需求附加 --online。')
            kw=dict(mode='online',prompt=opt.prompt_file.read_text(encoding='utf-8-sig')if opt.prompt_file else opt.prompt,
                    online_consent=True)
        elif opt.rainlily:kw=dict(mode='rainlily')
        else:
            check(package is not None,'package','本机网页请通过发行包中的 start.py 启动。')
            check(0<=opt.port<65536,'port','端口值无效。')
            from .server import serve
            serve(package,port=opt.port,auto_open=not opt.no_browser)
            return 0
        if not opt.out:parser.error('请用 --out 指定新的项目目录。')
        dest=opt.out.resolve()
        check(not package or not dest.is_relative_to(Path(package).resolve()),'path','新项目请保存到发行包之外。')
        data=generate(dest=dest,stage=lambda text:print(text,flush=True),**kw)
        print(json.dumps(dict(revision=data['revision'],components=data['info']['parts'],
            networks=data['info']['networks'],readyForReview=data['host']['eligible'],native=data['host']['nativeChecked'],
            blocked=data['checks']['blockingFailed'],diagnostic=data['checks']['diagnosticFailed'],
            decision='待人工复核',output=str(dest)),ensure_ascii=False))
        return 0 if data['host']['eligible'] else 3
    except (Problem,Halt,ValueError,KeyError,OSError,RuntimeError)as e:
        print(describe_error(e),file=sys.stderr)
        return 2
if __name__=='__main__':raise SystemExit(main())
