"""Isolated physical stimuli for spacing and width. Never patches an original or a user session."""
from __future__ import annotations
import argparse,json,shutil,uuid
from pathlib import Path
from ..kernel import require,packed,digest
from ..electronics.client import Client,disk
from ..electronics.inventory import imported_profile,actual_roster
from ..electronics.study import utc
from .geometry import archive,by_kind,resolve,safe_matrix,width_limits
from .acquire import invoke,DETAIL,SCRIPT
from .model import read,write
PROBE=Path(__file__).with_name('probe.js')
# Deficits expressed in mil, including exact-bound, above-bound and violation controls.
STEPS=(-.2,-.01,0,.0001,.001,.005,.01,.015,.02,.025,.03,.032,.033,.034,.0343,.0344,.035,.036,.038,.039,.04,.045,.05,.055,.0581,.059,.06,.065,.07,.075,.08,.09,.1,.12,.15,.2,.3,.6,1)
def inserts(path,rules):
    uid,pcb,data=archive(path)
    width_min,_=width_limits(rules);bound=safe_matrix(rules)[0][0]
    template=by_kind(pcb,'LINE')['e4400']
    max_ticket=max(json.loads(ln.split('||',1)[0].lstrip('\ufeff')).get('ticket',0)for ln in path.read_text('utf8').splitlines()if ln.strip())
    result=[];append=[]
    for i,d in enumerate(STEPS):
        x=70+55*i;y=584
        width=round(width_min-d,5)
        dy=round(width_min+bound-d,5)
        trial=dict(deficit=d,minimum=bound,widthMin=width_min,rows=[])
        for j,(yy,w,net) in enumerate([(y,width_min,'DATA_00_P'),(y+dy,width_min,'DATA_00_N'),(y-28,width,'FRAME_TRIGGER')]):
            n=80001+i*3+j;k='e'+str(n)
            require(('LINE',k)not in pcb,'probe.exists',k)
            v=dict(template,startX=x,endX=x+22,startY=yy,endY=yy,width=w,netName=net,zIndex=n)
            header=dict(type='LINE',ticket=max_ticket+1+len(append),id=k)
            trial['rows'].append(dict(key=k,values=v))
            append.append(json.dumps(header,separators=(',',':'))+'||'+json.dumps(v,separators=(',',':'))+'|')
        result.append(trial)
    with path.open('ab')as f:f.write(('\n'+'\n'.join(append)+'\n').encode())
    uid2,check,_=archive(path)
    require(uid==uid2 and len(check)==len(pcb)+3*len(result) and all(check[k]==v for k,v in pcb.items()),
          'probe.modification','not an additive-only experiment')
    return result

def run(proj,captured,scratch,out,reps=2):
    meta=read(captured/'manifest.json')
    target=read(captured/'pcb-02.json')['doc']
    b=meta['boards'][target['uuid']]
    require(meta['sample']==12 and target['name']=='PCB2'and digest((proj.parent/b['file']).read_bytes())==b['hash'],
        'probe.binding',b['file'])
    require(proj.suffix=='.eprj3'and scratch.is_dir(),'probe.target','requires an imported scratch project')
    base=disk(proj.parent)
    r=resolve(b['definitions'])
    for ix in range(reps):
        temp=scratch/('z'+uuid.uuid4().hex[:9]);temp.mkdir(exist_ok=False)
        shutil.copytree(proj.parent,temp/'copy')
        project=temp/'copy'/proj.name
        board=project.parent/b['file']
        steps=inserts(board,r)
        keys=[t['key'] for v in steps for t in v['rows']]
        print(utc(),'probe',temp.name,len(keys),flush=True)
        before=disk(project.parent)
        c=Client(temp)
        spec=dict(mode='roster',path=project.resolve().as_posix(),**actual_roster(imported_profile(project),meta['documentSet']))
        with c.session(project)as sid:
            observed=invoke(c,sid,SCRIPT,spec)
            require(target in observed['layouts'],'probe.doc','target not active')
            active=invoke(c,sid,SCRIPT,dict(mode='activate',item=target))
            info=invoke(c,sid,PROBE,dict(uuid=target['uuid'],keys=keys))
            detail=invoke(c,sid,DETAIL,dict(item=target))
        require(before==disk(project.parent) and base==disk(proj.parent)and
             [v['key']for v in info['observed']]==keys and active['active']==target['uuid']==detail['uuid'],
            'probe.receipt','unexpected copy change or missing observations')
        for v in steps:
            a,bx,cx=[x['key']for x in v['rows']]
            v['spacing']=[q for q in detail['items']if q['errorType']=='Safe Spacing'and {q['obj1'],q.get('obj2')}=={a,bx}]
            v['width']=[q for q in detail['items'] if q['errorType']=='Track Error'and q['obj1']==cx]
            require(len(v['spacing'])<=1 and len(v['width'])<=1,'probe.extra',a)
        write(out/('run%02d.json'%(ix+1)),dict(steps=steps,active=active,observed=info,receipt=detail,
             editor=c.version,commands=c.history,origin=base,copy=before,scripts={p.name:digest(p.read_bytes())for p in (PROBE,DETAIL,SCRIPT)}))
        print(utc(),'probe complete',detail['count'],{k:[v['deficit']for v in steps if v[k]] for k in ('spacing','width')},flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('proj','captured','scratch','out'):p.add_argument(key,type=Path)
    a=p.parse_args()
    run(a.proj.resolve(),a.captured,a.scratch.resolve(),a.out)
