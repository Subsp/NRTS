"""Read-only integration with nrts.electronics.manager.ManagementContext. No remote writes."""
from __future__ import annotations
import json, hashlib, re
from pathlib import Path
from ..electronics.manager import ManagementContext,ManagerRef
from ..electronics.evidence import fingerprint
from ..kernel import digest
from .input import check,Halt,unique_json
from .system import parse
from .parts import networks

def packet(project,receipt=None,parent=None):
    r=project
    rows=[]
    for q in r.receiver['bindings']:
        ref,pin=q['pin'].split('.')
        ends=[[ref,'p'+pin],['nets','n_'+q['net']]]
        rows.append(dict(qualifiedName=q['path'],local=q['id'],line=q['line'],endpoints=ends,endpointHash=fingerprint(ends)))
    revision=r.rev
    condition='双层几何与低压试验台架'
    obj=dict(contract='nrts.circuit-design/1.0.0',
         snapshot=revision,requirementVersion=(receipt or {}).get('requestHash') or fingerprint(r.d['purpose']),
         sourceGraph=r.receiver['graphHash'],configuration=r.d['identity'],revision=revision[:16],
         condition=condition,bindings=rows,model='Circuit.sysml',evidence='CircuitEvidence.sysml',
         verification=fingerprint(r.rules),ruleLibrary=digest(r.law.encode()),evidenceDigest=digest(r.ruletext.encode()),
         candidate=digest(r.archive) if r.archive and r.preview['eligible'] else None,
         predecessor=parent,sourceArchive=r.d.get('origin'),receiver=ManagerRef(projectId=None,branchId=None,commitId=None,elementId=None).model_dump(),
         diagnosticFailures=r.rules['diagnosticFailed'],blockingFailures=r.rules['blockingFailed'],
         decision='pending-human-review',writeAllowed=False,releaseAllowed=False)
    obj['submission']=fingerprint(obj)
    return obj
def inspect_packet(p,root):
    try:return _inspect(p,Path(root))
    except (OSError,KeyError,TypeError,AttributeError,IndexError,UnicodeError)as e:
        raise Halt('packet','交接包不完整或文件格式不正确。') from e

def _load(root,name):
    path=root/name
    check(path.is_file()and not path.is_symlink()and path.resolve().parent==root.resolve(),
          'file','缺少交接文件或存在外部引用。',[name])
    return unique_json(path.read_bytes())
def _inspect(p,root):
    check(p.get('contract')=='nrts.circuit-design/1.0.0' and p.get('decision')=='pending-human-review'
          and p.get('releaseAllowed') is False and p.get('writeAllowed') is False and
          fingerprint({k:v for k,v in p.items()if k!='submission'})==p['submission'],'packet','交接凭据不一致。')
    for key,name in [('snapshot','Circuit.sysml'),('ruleLibrary','UnifiedRules.sysml'),('evidenceDigest','CircuitEvidence.sysml'),('candidate','Board.epro2')]:
        path=root/name
        if p[key]is None:check(not path.exists(),'extra','出现未登记候选。');continue
        check(path.is_file() and not path.is_symlink() and digest(path.read_bytes())==p[key],'file','交接文件变动。',[name])
    rules=_load(root,'checks.json')
    cases=rules['verdicts']
    check(rules['checked']==len(cases)==rules['agreed'] and all(r['agreed']for r in cases)
          and rules['passed']==sum(1 for r in cases if r['ok'])
          and p['blockingFailures']==rules['blockingFailed']==sum(1 for r in cases if r['blocking'] and not r['ok'])
          and p['diagnosticFailures']==rules['diagnosticFailed']==sum(1 for r in cases if not r['blocking'] and not r['ok'])
          and not (p['blockingFailures'] and p['candidate']), 'check','失败约束与交接状态不一致。')
    check(fingerprint(rules)==p['verification'] and rules['design']==p['snapshot'] and rules['evidence']==p['evidenceDigest']
          and rules['library']==p['ruleLibrary'],'check','约束结果与当前设计不匹配。')
    rec=_load(root,'receiver.json')
    check(rec['mode']=='read-only'and rec['allowWrite'] is False and p['revision']==p['snapshot'][:16]
          and all(p['receiver'].get(k) is None for k in ('projectId','branchId','commitId','elementId')),
          'receiver','无效的本地接收端状态。')
    source=(root/'Circuit.sysml').read_bytes().decode('utf8')
    check('attribute designKey : String = "'+p['configuration']+'";' in source,'identity','模型与交接身份不同。')
    resolved={}
    for lineno,statement in enumerate(source.splitlines(),1):
        match=re.fullmatch(r'connection (wire_\w+) connect (\w+)\.p(\d+) to nets\.n_(\w+);',statement.strip())
        if match:
            name,ref,pin,net=match.groups()
            key='Circuit::'+name
            check(key not in resolved and name=='wire_'+ref+'_'+pin,'binding','连接名重复或不符合规范。')
            resolved[key]=(ref+'.'+pin,net,lineno)
    check(rec['modelHash']==p['snapshot'] and rec['graphHash']==p['sourceGraph'],'receiver','图版本不同。')
    by={t['qualifiedName']:t for t in p['bindings']}
    check(len(by)==len(p['bindings'])==len(rec['bindings'])==len({row['path']for row in rec['bindings']})
          ==len({row['id']for row in rec['bindings']}) and set(by)==set(resolved),'bindings','交接存在重复或缺失绑定。')
    for row in rec['bindings']:
        q=by[row['path']];owner,pin=row['pin'].split('.')
        check(resolved[row['path']]==(row['pin'],row['net'],row['line']),'binding','图中端点与设计模型原文不同。')
        check(q['endpointHash']==fingerprint(q['endpoints']) and q['endpoints']==[[owner,'p'+pin],['nets','n_'+row['net']]]
              and q['line']==row['line'] and q['local']==row['id'],'binding','出现错误的端点归属。')
    return p
def bind(root,read_current):
    """read_current is a trusted host callback. It cannot come from an online proposal."""
    first=ManagementContext.model_validate(read_current()).model_copy(deep=True)
    before=first.key()
    p=inspect_packet(_load(Path(root),'handoff.json'),root)
    for k in ('snapshot','submission','requirementVersion','sourceGraph','configuration','revision','condition'):
        check(p[k]==getattr(first,k),'revision','工程管理上下文与提交内容不匹配。')
    expect=first.elementsByQualifiedName
    check(set(expect)=={q['qualifiedName']for q in p['bindings']},'coverage','工程管理端连接覆盖不足。')
    verified=[]
    for q in p['bindings']:
        other=expect[q['qualifiedName']]
        check(other.endpointHash==q['endpointHash'],'binding','工程管理端接点身份发生变化。')
        verified.append(dict(path=q['qualifiedName'],element=other.elementId,endpoints=other.endpointHash))
    check(ManagementContext.model_validate(read_current()).key()==before,'race','复核期间分支发生变化。')
    check(inspect_packet(_load(Path(root),'handoff.json'),root)['submission']==first.submission,
          'race','复核期间本地修订发生变化。')
    return dict(contract='nrts.circuit-design-attachment/1.0.0',submission=p['submission'],links=len(verified),
        bindingHash=fingerprint(verified),contextHash=first.key(),decision='pending-human-review',
        receiver=ManagerRef(projectId=first.projectId,branchId=first.branchId,commitId=first.commitId,
                          elementId=first.rootElementId).model_dump(),releaseAllowed=False,writeAllowed=False)
