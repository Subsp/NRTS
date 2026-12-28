"""User-selected copies and revision-bound observations. No implicit approvals or writable system paths."""
from __future__ import annotations
import json,os
from pathlib import Path
from .vault import (audit,branch,project,revision,rows,one,title,decode,demand,safe_name,
                    safe_set,fingerprint,digest,manifest,ancestry,stamp,guid)
BUILTIN=Path(__file__).parent/'samples'
INTERNAL={'lanes':'base.sysml','rig':'instrument.sysml'}
VARIANTS={'cut':'裁减为四路','swap8':'八路成对换线','swap26':'跨组交换第二、第六号线','mixed':'增加抽头并改接第二号线'}
CASES={
    'budget':('供电分配 · 余量核算','构造模型','从相机、处理器和风扇三条供电路径核算系统余量。在独立方案提高处理器负载，再修订电源容量。'),
    'imaging':('相机平台 · 采集工况','工程副本','调整采集分辨率与补齐宽度，验证两处联动。区分两组同名高度参数。'),
    'paired':('相机平台 · 板级接线','配对原件','在三个版图中查找相同网络，核对归网与端点。试换线后检查哪些结论必须重做。'),
    'lanes':('并行设计 · 八路相机','构造模型','在共同起点分别裁减通道、交换接线。处理已经删除的端口，保留其余可用改动。'),
    'rig':('采集链 · 助手核验','构造模型','可公开的测试数据。跟踪两条信号路径，检查同名采样位宽，联合预演并选择部分修改。'),
    'rain':('Rainlily · 四工位台架','工程副本','检查四份模型的关联和工况。从电子设计试验选择定位孔避让余量并重读原件。'),
    'circuit':('四路采集板 · 器件设计','设计候选','检查引脚与网络、调节负载及上拉参数。对比原理图、版图与电路复核记录。'),
    'valve':('阀门控制 · 压力联锁','构造模型','改变压力并回放开阀、关阀信号。对比联锁阻止开启、保持开启和关闭后停止。'),
    'motion':('控制回路 · 启停要求','构造模型','按事件顺序回放驱动器。分别试验只启动与启动后停止，再检查是否返回空闲。'),
    'register':('驱动联调架 · 登记表建模','工程表格','从设备表、接线表与两张参数表生成系统模型。按原始行定位电压和位宽冲突，再在独立方案中协同修改。'),
    'apollo':('Apollo 11 · 登月舱','公开工程','追踪下降级用电负载到登月舱总负载，核对表达式引用和多文件改动范围。')
}
def local_home():
    v=os.environ.get('NRTS_STUDIO_HOME')
    return Path(v).resolve() if v and Path(v).is_absolute() else None

PUBLIC={'lanes','rig','valve','motion','register','apollo','budget'}
def case_home(key):
    home=local_home()
    if key in PUBLIC and not (home and (home/'examples'/(key+'.json')).is_file()):
        return Path(__file__).resolve().parents[3]
    return home

def read_case(key):
    demand(isinstance(key,str) and key in CASES,'请选择已登记的工程。')
    if key in INTERNAL:
        data={'Camera.sysml' if key=='lanes' else 'Acquisition.sysml':(BUILTIN/INTERNAL[key]).read_bytes()}
    else:
        home=case_home(key)
        demand(home,'此设备未配置本机样本库。可手动导入工程。')
        dest=home/'examples'/key
        index=json.loads(dest.with_suffix('.json').read_text('utf8'))
        demand(isinstance(index,dict) and 0<len(index)<=250,'本机样本清单无效。')
        data={}
        for name,sha in index.items():
            item=(dest/safe_name(name)).resolve()
            demand(item.is_relative_to(dest.resolve()) and item.stat().st_size<=96*1024**2,'样本超出已登记范围。')
            buf=item.read_bytes()
            demand(digest(buf)==sha,'原件与登记时不同，停止导入。')
            data[name]=buf
    safe_set(data,key!='register')
    return data

def rules_for(key):
    if key=='budget':
        return [dict(label='三路供电后至少保留 10 瓦余量', key='PowerBudget::source::availableWatts',
                     op='>=', value='10', terms=[dict(key=f'PowerBudget::{part}::demandWatts',sign='-')
                     for part in ('camera','processor','fan')])]
    if key=='apollo':
        lower='TechnicalComponentsPackage::LunarModuleDescentStage::'
        upper='TechnicalComponentsPackage::LunarModuleAscentStage::'
        return [dict(label='登月舱两级名义功率余量大于零（工程复算）',key=lower+'powerGenerated',op='>',value='0',
                     terms=[dict(key=upper+'powerGenerated',sign='+'),dict(key=lower+'powerLoad',sign='-'),
                            dict(key=upper+'powerLoad',sign='-')])]
    if key=='imaging':
        root='ReportedSimulation::AXU5EVB_P_Test::'
        return [dict(label='补齐宽度等于有效宽度加 8 像素',key=root+'networkInput::paddedWidthPixels',op='=',other=root+'simulatedSensor::widthPixels',shift='8'),
                dict(label='示例工况要求两端高度一致',key=root+'simulatedSensor::heightPixels',op='=',other=root+'networkInput::heightPixels'),
                dict(label='分类位宽不超过存储位宽',key='ReportedLogic::processing::classifierBits',op='<=',other='ReportedLogic::processing::memoryBits')]
    if key=='rig':
        return [dict(label='有效宽度小于或等于接收宽度',key='AcquisitionRig::source::width',op='<=',other='AcquisitionRig::converter::paddedWidth'),
                dict(label='采样位宽一致',key='AcquisitionRig::source::sampleBits',op='=',other='AcquisitionRig::converter::sampleBits'),
                dict(label='记录器可容纳采样位宽',key='AcquisitionRig::converter::sampleBits',op='<=',other='AcquisitionRig::recorder::capacityBits'),
                dict(label='至少有一条并行通道',key='AcquisitionRig::source::lanes',op='>=',value='1')]
    return []

def catalog(d,a):
    d.require(a,'create')
    result=[]
    for k,(name,kind,detail) in CASES.items():
        home=case_home(k)
        present=k in INTERNAL or bool(home and (home/'examples'/(k+'.json')).is_file())
        if present or k in PUBLIC:
            result.append(dict(key=k,name=name,kind=kind,detail=detail,available=present,
                               rules=[r['label'] for r in rules_for(k)]))
    return result

def copy_case(d,a,x):
    d.require(a,'create')
    key=x['case']
    demand(key!='register','请先核对登记表与生成模型。')
    files=read_case(key)
    demand(x.get('confirm') is True,'需要本人确认建立工程副本。')
    result=d.create(a,x['name'],files,shared=x.get('shared',False),rules=rules_for(key))
    with d.v.db(True) as db:
        audit(db,result['project'],a['user'],'sample',dict(case=key,basis=fingerprint(manifest(files))),bid=result['branch'],rid=result['revision'])
    return result

def variant(d,a,p,b,r,k):
    d.require(a,'edit',p,['*'])
    demand(isinstance(k,str) and k in VARIANTS,'请选择已登记的通道操作。')
    with d.v.db() as db:
        rev=revision(db,p,r)
        demand(rev['files']==manifest(read_case('lanes')),'这组操作只能在八路示例的原始内容上预演。选择另一方案，或从原始版本建立方案。')
    candidate=(BUILTIN/(k+'.sysml')).read_text('utf8')
    return d.preview(a,p,b,r,'source',{'name':'Camera.sysml','sha':rev['files']['Camera.sysml']['sha'],'text':candidate})

def event_notes(db,p):
    return [decode(z,'detail') for z in rows(db,"SELECT seq,actor,stamp,detail,branch,rev FROM events WHERE project=? AND action='worklog' ORDER BY seq",p)]

def daybook(d,a,p,b,r):
    d.require(a,'read',p)
    with d.v.db() as db:
        db.execute('BEGIN')
        item=project(db,p);br=branch(db,p,b);rev=revision(db,p,r)
        seed=one(db,"SELECT detail FROM events WHERE project=? AND action='sample' ORDER BY seq LIMIT 1",p)
        key=json.loads(seed['detail'])['case'] if seed else ''
        activities=event_notes(db,p)
        logs=rows(db,"SELECT seq,actor,stamp,action,branch,rev,detail FROM events WHERE project=? AND action IN ('rehearse','bench','motion','answer','export','tool','tag','submit','approve','reject','withdraw','recheck') ORDER BY seq DESC LIMIT 250",p)
        digest_rows=[]
        for t in logs:
            note=json.loads(t.pop('detail'))
            if t['action']=='answer':
                t['result']=dict(model=note.get('model'),valid=note.get('valid'),calls=len(note.get('events',[])))
            elif t['action'] in ('rehearse','bench','motion'):t['result']=note
            digest_rows.append(t)
        current=br['head']==r
        isbase=rev['files']==manifest(read_case('lanes'))
        tasks={}
        for z in activities:
            message=z['detail'];ref=message['id']
            if message['action']=='open':
                tasks[ref]=dict(id=ref,goal=message['goal'],criteria=message['criteria'],targets=message.get('targets',[]),owner=z['actor'],start=z['rev'],branch=z['branch'],log=[],state='open')
            t=tasks.get(ref)
            if not t:continue
            t['log'].append(z)
            t['seq']=z['seq']
            if message['action'] in ('done','cancel','reopen'):
                t.update(state='open' if message['action']=='reopen' else message['action'],final=z['rev'])
        for t in tasks.values():
            t['here']=t['branch']==b
            t['applies']=t['state']=='done' and t.get('final')==r
        d.require(a,'read',p)
        return dict(sample=key,detail=CASES.get(key,('','',''))[2],templates=VARIANTS if isbase else {},
                    current=current,tasks=list(tasks.values())[::-1],activity=digest_rows,main=item['main'])

def worklog(d,a,p,b,r,x):
    """Engineering observations are local. They never attest, advance a branch or grant access."""
    action=x['action']
    demand(action in ('open','note','cancel','reopen','done'),'无效的任务操作。')
    with d.write,d.v.db(True) as db:
        d.require(a,'read',p)
        demand(d.access.allowed(a,'branch',p) or d.access.allowed(a,'review',p,a.get('areas',[])),'本账号可以查阅工作记录，不能更改任务。')
        proj=project(db,p)
        demand(branch(db,p,b)['head']==r,'工程版本已经更新，请刷新后核对。')
        rev=revision(db,p,r)
        if action=='open':
            ref=guid()
            note=dict(id=ref,action=action,goal=title(x['goal'],160),criteria=title(x['criteria'],400))
            goals=x.get('targets',[])
            if goals:
                from .model import policies
                demand(type(goals)is list and len(goals)<=12 and all(isinstance(c,dict) and not c.get('other') and not c.get('shift') and not c.get('terms') for c in goals),'每项任务最多关联 12 个单项数值目标。')
                note['targets']=policies(goals,d.v.index(rev))
        else:
            ref=x['id']
            items=[z for z in event_notes(db,p) if z['detail']['id']==ref]
            demand(items and items[-1]['seq']==x['seq'],'任务已更新，请刷新工作记录。')
            original=items[0]
            last=next((z['detail']['action'] for z in reversed(items) if z['detail']['action'] in ('cancel','done','reopen')),'open')
            demand((last in ('cancel','done'))==(action=='reopen'),'任务状态已变化。')
            if action!='note':
                demand(original['actor']==a['user'] or a['role']=='admin','只有提出人或管理员可以关闭或重新打开任务。')
            if action=='done':
                demand(b==proj['main'] and rev['summary']['checkable'],'请先回到已核对的主线版本。')
                demand(original['rev'] in ancestry(db,p,r),'本任务的起始版本尚未包含在当前主线。')
                review=one(db,"SELECT id,branch,src,plan FROM reviews WHERE project=? AND state='approved' AND result=? AND resolved>=?",p,r,original['stamp'])
                demand(review,'需有本任务建立之后独立批准的当前主线版本。一般观察可用“补充记录”。')
                linked=json.loads(review['plan']).get('task',{})
                demand(linked.get('id')==ref,'当前主线审查单未明确关联这项任务，不能用无关合稿证明完成。')
                demand(all(z['status']=='holds' for z in linked.get('targets',[])),'目标数值尚未满足。')
                after=max(z['seq'] for z in items if z['detail']['action'] in ('open','reopen'))
                eligible={(r,b)}
                if revision(db,p,review['src'])['files']==rev['files']:
                    eligible.add((review['src'],review['branch']))
                demand(any(z['seq']>after and z['detail']['action']=='note' and
                           (z['rev'],z['branch']) in eligible for z in items),
                       '请在本次打开任务后记录实际核对结果。仅接受本版或与本版文件完全相同的候选终版记录。')
                demand(rev['summary']['native']['status']=='pass','该版没有独立模型核对结果。可补充观察记录，不能标为核对完成。')
            note=dict(id=ref,action=action,note=title(x['note'],600))
            if action=='cancel':
                pending=rows(db,"SELECT id FROM reviews WHERE project=? AND state='pending' AND json_extract(plan,'$.task.id')=?",p,ref)
                if pending:
                    note['invalidated']=[v['id'] for v in pending]
                    db.execute("UPDATE reviews SET state='stale',resolved=?,reason=? WHERE project=? AND state='pending' AND json_extract(plan,'$.task.id')=?",
                               (stamp(),'关联任务已搁置。若重开任务，请重新送审。',p,ref))
            if action=='done':note['review']=review['id']
        audit(db,p,a['user'],'worklog',note,bid=b,rid=r)
    return dict(id=ref)

def assess_tasks(d,p,head,index):
    from .model import evaluate
    with d.v.db() as db:
        logs=event_notes(db,p)
        if not logs:return []
        seen=ancestry(db,p,head)
        current={}
        for e in logs:
            m=e['detail'];ref=m['id']
            if m['action']=='open' and e['rev'] in seen:
                current[ref]=dict(id=ref,owner=e['actor'],goal=m['goal'],criteria=m['criteria'],revision=e['rev'],active=True,
                                  targets=evaluate(m.get('targets',[]),index))
            if ref in current:
                task=current[ref]
                task['seq']=e['seq']
                if m['action'] in ('done','cancel','reopen'):task['active']=m['action']=='reopen'
        return [x for x in current.values() if x['active']]

def confirm_task(db,p,plan,task_id):
    tasks=plan.pop('taskChoices',[])
    if not task_id:return
    chosen=next((z for z in tasks if z['id']==task_id),None)
    demand(chosen,'任务不在本次合稿范围内。')
    events=[x for x in event_notes(db,p) if x['detail']['id']==task_id]
    demand(events and events[-1]['seq']==chosen['seq'],'任务记录已更新，请重新预览。')
    demand(all(t['status']=='holds' for t in chosen.get('targets',[])),'合稿结果未满足关联任务的目标，请先修改。')
    plan['task']=chosen

def rehearse(d,a,p,b,r):
    """Rebuild the exact revision from stored bytes. This is not an independent approval."""
    from .model import checked,board_summary,assessment
    from .engine import Engine
    from .gates import extend_assessment
    d.require(a,'read',p)
    with d.v.db() as db:
        proj=project(db,p);rev=revision(db,p,r);head=branch(db,p,b)['head']
        demand(r in ancestry(db,p,head),'该版本不是所选方案的历史版本。')
    raw=d.v.raw(rev)
    demand(manifest(raw)==rev['files'],'版本文件与清单不一致，不能复算。')
    idx=checked(Engine(d.tools/'sysml.exe',d.root/'rehearsal'),raw)
    s=assessment(raw,idx,proj['constraints'],board=board_summary(raw))
    extend_assessment(s,raw,idx,desk=d,pid=p,previous=rev)
    same=s['modelDigest']==rev['summary']['modelDigest']
    extra=[w for w in rev['summary']['blocks'] if w not in s['blocks']]
    s['blocks']+=extra
    if not same:s['blocks'].append('解析后的模型摘要与原记录不一致')
    s['checkable']=not s['blocks']
    record=dict(match=same,checkable=s['checkable'],digest=fingerprint(rev['files']),blocks=s['blocks'][:16],
                parameters=s['parameters'],connections=s['connections'],count=len(s['rules']),native=s['native']['status'])
    with d.write,d.v.db(True) as db:
        d.require(a,'read',p)
        demand(branch(db,p,b)['head']==head,'复算期间方案已更新，旧版结果未冒充新版。请刷新。')
        audit(db,p,a['user'],'rehearse',record,bid=b,rid=r)
    return dict(summary=s,record=record)

def report(d,a,p,b,r):
    d.require(a,'export',p)
    with d.write:
        info=d.info(a,p,b,r)
        book=daybook(d,a,p,b,r)
        rev=info['revision']
        history=d.events(a,p)
        d.require(a,'export',p)
        demand(history['intact'],'项目操作记录链不完整，请先复查。')
        demand(manifest(d.v.raw(rev))==rev['files'],'文件复读摘要不匹配。')
        notes=dict(schema='nrts.project-observations/v1',generated=stamp(),exportedBy=a['user'],
                   boundary='本机工作记录，非合稿凭据或实物认证。任务和审查概况为导出时状态，文件与检查只指向所选版本。',
                   project=info['project']['name'],projectId=p,branch=info['branch'],version=r,number=rev['number'],
                   git=rev['git'],files=rev['files'],checks=rev['summary'],tags=info['tags'],
                   reviews=info['reviews'],activity=[t for t in book['activity'] if t['rev']==r],tasks=book['tasks'],
                   history=info['history'],eventSeal=history['events'][0]['seal'] if history['events'] else '')
        with d.v.db(True) as db:
            audit(db,p,a['user'],'workexport',dict(fingerprint=fingerprint(notes)),bid=b,rid=r)
        return dict(record=notes,digest=fingerprint(notes))

