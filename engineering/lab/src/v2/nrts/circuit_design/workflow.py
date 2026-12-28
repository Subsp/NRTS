"""Explicit entry points. A model revision is always local and never sent to the provider."""
from __future__ import annotations
import json,hashlib,tempfile,copy,os
from pathlib import Path
from .engine import build
from .export import write,seal,export_design,portable
from .drawing import attach
from .origin import RAIN,read_original
from .input import Halt,check,unique_json,validate
from .language import propose
from .system import parse,emit
from .bench import simulation
from ..kernel import Problem,digest

def feedback(design):
    """Return narrowly scoped numeric feedback from isolated, public-design benches."""
    parse(emit(design))
    data,_=simulation(design)
    faults=[dict(test=q['label'],observed=q['measured'],low=q['low'],high=q['high'],unit=q['unit'],
                 condition=q.get('detail',''))for q in data['checks'] if not q['ok']]
    check(not faults,'failedTest','电气试验未通过。按原目标修改电路，不得放宽用户条件、改变激励或删除目标。',faults[:12])
    check(data['goals']==data['evaluatedGoals'],'untested','目标无法验证。请检查测试激励与器件能力，不得删除用户要求。',data['unverified'][:10])

def describe_error(err):
    if isinstance(err,Halt):
        extra=''
        if err.code=='sysml'and err.details and isinstance(err.details[0],dict)and 'line'in err.details[0]:
            extra=' 首处差异在去空行与整行注释后的第 '+str(err.details[0]['line'])+' 行。'
        return err.message+extra
    if isinstance(err,Problem):return '本机检查没有完成。'+str(getattr(err,'code',''))+'，请复查运行环境、模型语法和编辑器版本。'
    if isinstance(err,FileNotFoundError):return '缺少本机输入或运行组件。请核对仿真器、嘉立创专业版安装和 NRTS_EDITOR 设置，重启工作台后重试。'
    if isinstance(err,KeyError):return '缺少输入字段或运行配置。请核对模型与安装说明。'
    if isinstance(err,PermissionError):return '当前账户没有访问指定工程或工具的权限。'
    return '本机执行中止，未改动已有工程。错误类别 '+type(err).__name__

def generate(*,dest,mode,prompt=None,source=None,proposal=None,base=None,rain=RAIN,
             stage=lambda s:None,rt=None,native=True,work=None,online_consent=False):
    dest=Path(dest)
    check(not dest.exists(),'exists','新工程目录已存在，请指定空闲的新位置。')
    basis=None;d=None;parent=None
    if mode=='online':
        check(online_consent is True and base is None and source is None and proposal is None,
              'consent','在线生成只接受明确同意提交的公开需求。')
        d,receipt=propose(prompt,feedback=feedback,onstage=stage)
        request=prompt
    elif mode=='rainlily':
        stage('只读核对 F 盘原件与逐脚网络')
        d=read_original(rain);basis=copy.deepcopy(d)
        request='保留已核对的原始工程拓扑，在空白双层板重新求解。'
        receipt=dict(mode='archive',original=d['origin'],protected=True,online=False)
    elif mode=='repair':
        check(base and not base['design'].get('origin') and source is None and not online_consent,
              'origin','仅支持本机已拦截的非原板电路。')
        from .repair import recheck
        stage('从已拦截修订重建上拉约束，复算标称值与电阻偏差')
        plan,points=recheck(base)
        source=plan['source'];parent=plan['predecessor']
        request='只修改超限网络上的独立上拉电阻。保持原负载、速率、供电、目标、封装和引脚连接，复算电阻偏差 ±5%。'
        receipt=dict(mode='local-repair',online=False,reviewNote=request,verification=points,
                     repair={k:v for k,v in plan.items()if k!='source'})
    elif mode=='model':
        check(type(source)is str and len(source.encode('utf8'))<=480000,'size','模型文件过大或未提供。')
        source=source.replace('\r\n','\n').removeprefix('\ufeff')
        stage('读取并核对系统模型副本')
        if (base and base['design'].get('origin')) or 'attribute sourceDigest 'in source:
            basis=read_original(rain)
        parsed=parse(source,basis=basis)
        if base:
            parent=base['revision'];prev=base['design']
            check(parsed['identity']==prev['identity'] and parsed.get('origin')==prev.get('origin'),
                  'identity','修订与所选设计的身份不一致，请在对应项目上编辑。')
            if basis:
                check(all(parsed[k]==prev[k]for k in parsed if k not in ('width','height','trace','gap','keepouts','locks','widths')),
                      'origin','原板重排只允许修改几何约束。')
        request='从本机系统模型生成新的验证记录。'
        receipt=dict(mode='local-model',protected=basis is not None,online=False,inputHash=digest(source.encode()))
    elif mode=='proposal':
        d=validate(proposal)
        request='从本机结构化逐脚提案生成候选。'
        receipt=dict(mode='local-proposal',online=False)
    else:raise Halt('mode','未识别的生成入口。')
    if parent:
        receipt['requestHash']=base['handoff']['requirementVersion']
        receipt['baseRevision']=parent
    else:receipt.setdefault('requestHash',digest(request.encode()))
    with tempfile.TemporaryDirectory(prefix='nd-',dir=work,ignore_cleanup_errors=True)as tmp:
        case=build(d,source=source,basis=basis,rt=rt,native_root=Path(tmp),stage=stage,native=native)
    if basis:check(digest(Path(rain).read_bytes())==basis['origin'],'stale','原板资料在执行期间发生了变化。')
    stage('生成工程副本与交接记录')
    # Stage in a sibling directory. An interrupted export cannot create a partial delivery.
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='nrts-out-',dir=dest.parent) as tmp:
        out=Path(tmp)/'project'
        data=attach(export_design(case,out,request=request,receipt=receipt,parent=parent),out)
        seal(out)
        check(not dest.exists(),'exists','目标位置已有内容，取消导出。')
        out.rename(dest)
    return data
