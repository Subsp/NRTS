"""Per board-group capture when the full editor cannot open all active documents together.
The scope and hashes of every active document are pinned before combining the receipts.
"""
from __future__ import annotations
from pathlib import Path
import traceback,time,sys,uuid,argparse
from ..kernel import require,digest
from ..electronics.client import Client,disk
from ..electronics.evidence import fingerprint
from ..electronics.inventory import classify_documents,project_list,import_sample
from ..electronics.scope import collect,subset
from ..electronics.study import utc
from .acquire import SCRIPT,DETAIL,save,read_scope
from .model import read

def log(*args):print(utc(),*args,flush=True)
def run(package,scratch,folder,number,*,reuse=None):
    entry=read(package/'supplement/inventory/samples.json')[number-1]
    src=project_list()[number-1];data=src.read_bytes();started=time.monotonic()
    require(src.name==entry['name']and digest(data)==entry['sha256'] and entry['sample']==number,'grouped.input',number)
    scope=classify_documents(data,src.name)
    base=scratch/('g'+uuid.uuid4().hex[:7]);base.mkdir()
    log('groups',number,base.name)
    c=Client(base)
    if reuse is None:original=import_sample(c,data,src.suffix)
    else:
        require(reuse.is_relative_to(scratch) and not reuse.is_relative_to(src.parent),'grouped.reuse','only scratch')
        original,=reuse.rglob('*.eprj3')
    records=collect(original,scope)
    before=disk(original.parent)
    active=scope['active']
    out=dict(sample=number,source=src.name,originalHash=entry['sha256'],documentSet=scope,
         importHash=fingerprint(before),roster=dict(state='ready',layouts=[],schematics=[]),boards={},before={},after={},
         projection=dict(mode='board-groups',inputs=fingerprint(records['tree']),groups=[]),documents=[])
    branch=folder/f'case-{number:02d}'
    branch.mkdir(exist_ok=False,parents=True)
    index={'pcb':0,'sch':0}
    failed=[]
    for n,tag in enumerate(sorted(records['groups']),1):
        try:
            dest=base/str(n)
            proj,projinfo=subset(original,records,dest,[tag])
            log('group',n,tag)
            part={'active':{'pcbs':sorted(x['id']for x in projinfo['files'].values()if x['kind']=='pcbs'),
                    'pages':sorted(x['id']for x in projinfo['files'].values()if x['kind']=='sheets')},
                  'deleted':{'pcbs':[],'pages':[]}}
            temp=branch/'groups'/str(n)
            report=read_scope(c,proj,part,temp,log)
            save(temp/'report.json',report)
            out['projection']['groups'].append(dict(index=n,group=tag,hash=fingerprint(report),scope=part,projection=projinfo))
            for k in ('layouts','schematics'):out['roster'][k]+=report['roster'][k]
            for k in ('before','after'):
                for key,val in report[k].items():out[k][str(n)+'/'+key]=val
            for uid,b in report['boards'].items():
                require(uid not in out['boards'] and b['hash']==projinfo['files'][b['file']]['sha256'],'grouped.geometry',uid)
                out['boards'][uid]=dict(b,file=str(n)+'/'+b['file'])
            for rec in report['documents']:
                sample=read(temp/(rec['id']+'.json'))
                key=rec['id'].split('-')[0];index[key]+=1
                slug=f'{key}-{index[key]:02d}'
                sample.update(id=slug,group=tag,rawId=rec['id'])
                save(branch/(slug+'.json'),sample)
                out['documents'].append(dict(rec,id=slug,hash=fingerprint(sample)))
        except Exception as exc:
            log('failure',n,str(exc)[:300]);traceback.print_exc(limit=3);failed.append(n)
    require(not failed,'grouped.incomplete',failed)
    require(before==disk(original.parent)and digest(src.read_bytes())==entry['sha256']and
        sorted(out['boards'])==active['pcbs']and sorted(p for q in out['roster']['schematics']for p in q['roster'])==active['pages'],
        'grouped.index','roster or input changed')
    out.update(editor=c.version,commands=c.history,scripts={p.name:digest(p.read_bytes())for p in (SCRIPT,DETAIL)},
        sourceAfter=digest(src.read_bytes()),finished=utc(),seconds=round(time.monotonic()-started,3))
    save(branch/'manifest.json',out)
    log('complete',number,index)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('package','scratch','folder'):p.add_argument(key,type=Path)
    p.add_argument('number',type=int)
    a=p.parse_args()
    run(a.package,a.scratch.resolve(),a.folder,a.number)
