"""Controlled, bidirectional proof on a real flex board copy.
The only allowed change is a tighter minimum width in the active default TRACK rule.
No source path, field, or design intent is accepted through a conversational call.
"""
from __future__ import annotations
from pathlib import Path
import argparse,copy,math,shutil,uuid,json
from collections import Counter
from ..kernel import digest,require
from ..electronics.evidence import fingerprint
from ..electronics.client import Client,disk
from ..electronics.inventory import imported_profile,actual_roster,project_list
from ..electronics.study import utc
from ..electronics.runtime import Runtime
from .model import Model,read,write,LAW,evaluate
from .exchange import recover,translate,PART,FIELD
from .geometry import archive,resolve,tracks,width_limits,restore_rules
from .physical import document,load_board,mm
from .stage import collect
from .acquire import invoke,SCRIPT,DETAIL,compiled_boards
from .batch import check_all,init
KEY='["RULE","TRACK","copperThickness1oz"]'
LOCATION=['value','ruleContext','track','content',0,'stroMin']
def request(old,number,goal):
    """Edit the typed field only, then independently parse that revised SysML artifact."""
    require(type(goal)is int and goal==6,'bridge.scope','unexpected test limit')
    lines=old.splitlines(keepends=True)
    found=[];part=None
    for i,line in enumerate(lines):
        match=PART.match(line)
        if match:part=int(match[1][4:])
        field=FIELD.fullmatch(line.rstrip('\r\n'))
        if part==number and field and json.loads(json.loads(field[3]))==['scalar',LOCATION]:
            require(field[1]=='Integer'and field[2]=='5','bridge.old','unexpected threshold')
            lines[i]=line.replace('Integer = 5;','Integer = '+str(goal)+';')
            found.append(i+1)
    require(len(found)==1,'bridge.target','field selection')
    return ''.join(lines),found[0]

def allowed_changes(before,after):
    require(len(before)==len(after) and len([q for q in before if q['key']==KEY])==1,'bridge.ambiguous',KEY)
    old=next(r for r in before if r['key']==KEY)
    new=next(r for r in after if r['key']==KEY)
    v=copy.deepcopy(before)
    p=next(t for t in v if t['key']==KEY)['value']
    w=p['ruleContext']['track']
    minimum=new['value']['ruleContext']['track']['content'][0]['stroMin']
    require(type(minimum)is int and minimum==6 and w['isOpen'] and p['ruleState']=='DEFAULT' and len(w['content'])==1 and
            w['content'][0]['stroMin']==5 and minimum<=w['content'][0]['stroDef']<=w['content'][0]['stroMax'],
            'bridge.unsafe','limit and applicability')
    w['content'][0]['stroMin']=minimum
    require(fingerprint(v)==fingerprint(after),'bridge.fields','another field changed')
    return old,new

def materialize(raw,before,after):
    a,b=allowed_changes(before,after)
    lines=raw.splitlines(keepends=True);n=a['line']-1
    h,v=lines[n].split(b'||',1)
    suffix=v[len(v.rstrip(b'\r\n')):]
    encoded=v.rstrip(b'\r\n').removesuffix(b'|')
    require(json.loads(h)['id']==KEY and json.loads(encoded)==a['value']and encoded.count(b'"stroMin":5,')==1,
            'bridge.line','source mismatch')
    limit=b['value']['ruleContext']['track']['content'][0]['stroMin']
    content=encoded.replace(b'"stroMin":5,',b'"stroMin":'+str(limit).encode()+b',')
    require(json.loads(content)==b['value'],'bridge.encode','target mismatch')
    lines[n]=h+b'||'+content+b'|'+suffix
    after_data=b''.join(lines)
    require(len(raw)==len(after_data)and sum(a!=b for a,b in zip(raw,after_data))==1,'bridge.revision','non-local edit')
    return after_data

def compile_widths(out,snapshot,items,source,name):
    lo,hi=width_limits(resolve(items))
    refs=[]
    for i in range(0,len(snapshot),135):
        m=Model(name+'Widths%02d'%(i//135),fingerprint([source,items]),'roundtrip-width')
        m.part('activeRule',dict(nativeSelector=KEY,minWidth=mm(lo),maxWidth=mm(hi),sourceDigest=fingerprint(items)))
        for j,t in enumerate(snapshot[i:i+135],i):
            key='line%04d'%j
            m.part(key,dict(objectId=t.key,actualWidth=mm(t.radius*2),layerNumber=t.layer))
            for suffix,left,right,ok in [('Lo',key+'.actualWidth','activeRule.minWidth',t.radius*2>=lo),
                                          ('Hi','activeRule.maxWidth',key+'.actualWidth',t.radius*2<=hi)]:
                m.check(key+suffix,'Clearance',dict(observed=left,minimum=right),ok,domain='roundtripWidth',obj=t.key)
        refs.append(m.freeze(out,sub='roundtrip/'+name))
    return refs

def infer_widths(out,snapshot,items,source,rt,name):
    refs=compile_widths(out,snapshot,items,source,name)
    check_all(out,refs,rt,resume=True)
    decisions=collect(out,refs)
    return sorted({v['obj']for v in decisions.values()if not v['ok']}),refs

def read_editor(client,project,meta,item):
    spec=dict(mode='roster',path=project.resolve().as_posix(),**actual_roster(imported_profile(project),meta['documentSet']))
    before=disk(project.parent)
    cursor=len(client.history)
    with client.session(project)as sid:
        roster=invoke(client,sid,SCRIPT,spec)
        require(item in roster['layouts'],'bridge.active',item)
        active=invoke(client,sid,SCRIPT,dict(mode='activate',item=item))
        native=invoke(client,sid,DETAIL,dict(item=item))
    calls=client.history[cursor:]
    require(all(v['ok']for v in calls) and active['active']==native['uuid']==item['uuid']and
      native['failedItems']==0 and native['count']==len(native['items']) and before==disk(project.parent),
      'bridge.audit','readback failed')
    return dict(kind='layouts',id='pcb-02',doc=item,active=active,before=fingerprint(before),after=fingerprint(before),
         changes=[],attempt=0,calls=calls,receipt=native)

def run(out,scratch,root):
    rt=Runtime();init(out,rt)
    meta,raw,base_rules=document(out,out/'data/native',12,'pcb-02')
    item=raw['doc'];uid=item['uuid']
    board=load_board(meta,raw,root)
    project,=board.parents[1].glob('*.eprj3')
    original=disk(project.parent)
    src=project_list()[11]
    expected=meta['boards'][uid]
    require(src.name==meta['source']and digest(src.read_bytes())==meta['originalHash']and digest(board.read_bytes())==expected['hash'],
        'bridge.identity','source files')
    doc,=[d for d in read(out/'indices/case-12.json')['documents'] if d['document']==uid]
    rules=restore_rules(out,doc,expected,'native/case-12')
    entry,=[t for t in doc['catalog']if t['key']==KEY]
    modelpath='native/case-12/'+entry['file']+'.sysml'
    old=(out/'models'/modelpath).read_text('utf8')
    draft,line=request(old,entry['row'],6)
    write(out/'data/roundtrip/proposed.sysml',draft)
    revised=(out/'data/roundtrip/proposed.sysml').read_text('utf8')
    evaluate(rt,entry['file'],revised,{},LAW.read_text('utf8'))
    block=recover(revised);prior=recover(old)
    a,b=allowed_changes(prior,block)
    target=[b if r['key']==KEY else r for r in rules]
    original_bytes=board.read_bytes()
    modified=materialize(original_bytes,rules,target)
    board_uid,obj,_=archive(board)
    snapshot=tracks(obj)
    require(board_uid==uid and len(snapshot)==raw['active']['lines'],'bridge.scope','line set')
    tmp=scratch/('width'+uuid.uuid4().hex[:7]);tmp.mkdir()
    client=Client(tmp);trials=[];refs=[]
    for step,(label,source,staged)in enumerate([('Before',rules,original_bytes),('Tighter',target,modified),('Restored',rules,original_bytes)]):
        binding=fingerprint([fingerprint(snapshot_as_list(snapshot)),source,digest(staged)])
        predicted,bundles=infer_widths(out,snapshot,source,binding,rt,label)
        refs+=bundles
        print(utc(),label,'predicted',len(predicted),flush=True)
        copy_root=tmp/label
        shutil.copytree(project.parent,copy_root)
        dest=copy_root/project.name;layout=copy_root/expected['file']
        require(layout.resolve().is_relative_to(copy_root.resolve()) and digest(layout.read_bytes())==expected['hash'],
           'bridge.write','isolated copy expected')
        if staged!=original_bytes:layout.write_bytes(staged)
        check=compiled_boards(dest,[uid]) if len(meta['boards'])==1 else compiled_boards(dest,list(meta['boards']))
        require(check[uid]['definitions']==source and check[uid]['hash']==digest(staged),'bridge.reimport','rule changed')
        event=read_editor(client,dest,meta,item)
        result=event['receipt']
        ids=sorted(t['obj1'] for t in result['items']if t['errorType']=='Track Error')
        require(ids==predicted,'bridge.disagreement',[len(ids),len(predicted)])
        require(disk(project.parent)==original and digest(src.read_bytes())==meta['originalHash'],'bridge.original','changed')
        packet=dict(meta,boards=check,originalHash=check[uid]['hash'],sample=80+step,source='Width '+label)
        entry_doc,units=translate(packet,event,out,'roundtrip/'+label)
        refs+=units
        check_all(out,units,rt,resume=True)
        restored=restore_rules(out,entry_doc,check[uid],'roundtrip/'+label)
        require(fingerprint(restored)==fingerprint(source),'bridge.restored',label)
        write(out/'data/roundtrip'/(label+'.json'),dict(event=event,definitions=source,predicted=predicted,actual=ids))
        def fact(t):return fingerprint({k:v for k,v in t.items()if k!='globalIndex'})
        lo,hi=width_limits(resolve(source))
        trials.append(dict(label=label,model=binding,minMil=lo,minMm=mm(lo)[0],maximum=hi,lines=len(snapshot),matches=ids==predicted,
           predicted=len(predicted),native=len(ids),boardCount=result['count'],failures=result['failedItems'],checkedAt=result['checkedAt'],
           ids=fingerprint(ids),other=fingerprint(sorted(fact(t)for t in result['items']if t['errorType']!='Track Error')),
           boardHash=check[uid]['hash'],ruleHash=fingerprint(restored),sourceDigest=fingerprint(event)))
        print(utc(),label,'native',len(ids),result['count'],flush=True)
    require(len({a['other']for a in trials})==1 and len({a['checkedAt']for a in trials})==3 and
       trials[0]['ids']==trials[-1]['ids'] and trials[0]['boardHash']==trials[-1]['boardHash']==expected['hash'] and
       trials[1]['native']>trials[0]['native'],'bridge.control','changed data outside width')
    result=dict(schema='nrts.width-roundtrip/1',model=modelpath,modelLine=line,nativeLine=a['line'],key=KEY,
        field='track.content[0].stroMin',inputDigest=digest(old.encode()),proposedDigest=digest(draft.encode()),
        changedBytes=1,stages=trials,models=refs,sourceHash=meta['originalHash'],sourceUnchanged=True,
        verification=check_all(out,refs,rt,resume=True),releaseAllowed=False)
    write(out/'indices/roundtrip.json',result)
    print('verified',result['verification'],flush=True)
    return result
def snapshot_as_list(nodes):return [(q.key,q.net,q.layer,q.radius,q.a,q.b)for q in nodes]
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('out','scratch','root'):p.add_argument(k,type=Path)
    a=p.parse_args()
    run(a.out.resolve(),a.scratch.resolve(),a.root.resolve())
