"""Bounded read-only native extraction, with full issue rows and raw rule dictionaries."""
from __future__ import annotations
import argparse, json, time, sys, traceback, uuid
from pathlib import Path
from collections import Counter
from ..kernel import digest, require
from ..electronics.client import Client, disk
from ..electronics.evidence import decode, fingerprint
from ..electronics.inventory import import_sample, classify_documents, actual_roster, imported_profile, project_list
from ..electronics.scope import locate, collect, subset
from ..electronics.document_audit import SCRIPT
from ..electronics.study import utc

DETAIL = Path(__file__).with_name('native.js').resolve()
READY=SCRIPT.with_name('ready.js')

def load_large(client,sid,spec):
    if len(spec.get('pages',[]))<100:return None
    state=client.run('invoke','--session',sid,'--code-file',READY.resolve().as_posix(),
        '--args',json.dumps({'path':spec['path']},ensure_ascii=False),'--timeout','285000',timeout=300)
    require(state.get('state')=='ready','unified.loading',state)
    return dict(ready=state,script=digest(READY.read_bytes()))

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as fp:
        fp.write(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',',':')).encode())

def compiled_boards(project,active):
    boards={}
    for file in project.parent.rglob('*.epcb2'):
        _,uid=locate(file)
        if uid not in active: continue
        require(uid not in boards,'unified.duplicate','board document')
        rows={}
        for n,ln in enumerate(file.read_bytes().splitlines(),1):
            if not ln.startswith(b'{"type":"RULE') or b'||' not in ln:continue
            raw,content=ln.split(b'||',1)
            key=decode(raw)
            if key.get('type') not in ('RULE','RULE_SELECTOR','RULE_GROUP','RULE_REGION'):continue
            k=key['id']
            if content in [b'',b'|'] or key.get('delete'):
                rows.pop(k,None)
                continue
            rows[k]=dict(line=n,key=k,type=key['type'],value=decode(content.removesuffix(b'|')))
        boards[uid]=dict(file=file.relative_to(project.parent).as_posix(),hash=digest(file.read_bytes()),definitions=list(rows.values()))
    require(set(boards)==set(active),'unified.definitions','missing PCB')
    return boards

def roster(client,project,scope):
    spec=dict(mode='roster',path=project.resolve().as_posix(),**actual_roster(imported_profile(project),scope))
    with client.session(project) as sid:
        load_large(client,sid,spec)
        return invoke(client,sid,SCRIPT,spec),spec

def invoke(c,sid,script,spec):
    return c.run('invoke','--session',sid,'--code-file',script.resolve().as_posix(),
        '--args',json.dumps(spec,ensure_ascii=False,separators=(',',':')),'--timeout','245000',timeout=268)

def read_scope(client,project,scope,out,progress):
    before=disk(project.parent)
    initial,spec=roster(client,project,scope)
    docs=compiled_boards(project,spec['pcbs'])
    record=dict(roster=initial,boards=docs,before=before,documents=[])
    for k in ('layouts','schematics'):
        for ix,item in enumerate(initial[k]):
            slug=('pcb' if k=='layouts' else 'sch')+f'-{ix+1:02}'
            for attempt in range(3):
                cursor=len(client.history)
                old=disk(project.parent)
                progress('begin',slug,item.get('name',item['uuid']),attempt)
                with client.session(project) as sid:
                    large=load_large(client,sid,spec)
                    now=invoke(client,sid,SCRIPT,spec)
                    require(item in now[k],'unified.document','unexpected document identity')
                    selection=invoke(client,sid,SCRIPT,dict(mode='activate',item=item))
                    result=invoke(client,sid,DETAIL,{'item':item})
                require(result['uuid']==selection['active']==item['uuid'] and result['count']==len(result['items']),
                        'unified.selection','unexpected result')
                after=disk(project.parent)
                changed=sorted(p for p in set(old)|set(after) if old.get(p)!=after.get(p))
                require(not any(p.endswith('.epcb2')for p in changed),'unified.modified','board modified')
                info=dict(kind=k,id=slug,attempt=attempt,doc=item,active=selection,changes=changed,before=fingerprint(old),
                        after=fingerprint(after),calls=client.history[cursor:],receipt=result)
                if large:info['loading']=large
                if changed:
                    save(out/'unstable'/(slug+'-'+str(attempt)+'.json'),info)
                    progress('converted',slug,len(changed))
                    continue
                save(out/(slug+'.json'),info)
                record['documents'].append(dict(id=slug,hash=fingerprint(info),count=result['count'],uuid=item['uuid'],attempt=attempt))
                progress('checked',slug,result['count'])
                break
            else:
                raise ValueError('no stable receipt: '+slug)
    record['after']=disk(project.parent)
    return record

def capture(path,expected,dest,progress,*,scratch=None):
    t=time.monotonic()
    data=path.read_bytes()
    require(digest(data)==expected['sha256'] and path.name==expected['name'],'unified.source','unexpected archive')
    scope=classify_documents(data,path.name)
    dest.mkdir(parents=True,exist_ok=False)
    temp=(scratch or dest.parent).resolve()/('e'+uuid.uuid4().hex[:10])
    require(not temp.is_relative_to(path.parent.resolve()),'unified.path','not a scratch directory')
    temp.mkdir(parents=True,exist_ok=False)
    progress('scratch',temp.name)
    client=Client(temp)
    proj=import_sample(client,data,path.suffix)
    progress('import',path.name)
    before=disk(proj.parent)
    projection=None
    if expected['native']['quality']=='active':
        groups=collect(proj,scope)
        proj,projection=subset(proj,groups,Path(temp)/'active',groups['groups'].keys())
    report=read_scope(client,proj,scope,dest,progress)
    require(all(c['ok']for c in client.history),'unified.command','failed command')
    require(len(report['roster']['layouts'])==expected['layouts'] and
            sum(len(q['roster'])for q in report['roster']['schematics'])==expected['sheets'],
            'unified.documents','native export coverage')
    report.update(source=path.name,originalHash=digest(data),sourceAfter=digest(path.read_bytes()),sample=expected['sample'],
        documentSet=scope,projection=projection,importHash=fingerprint(before),editor=client.version,
        scripts={p.name:digest(p.read_bytes()) for p in (SCRIPT,DETAIL)},commands=client.history,
        finished=utc(),seconds=round(time.monotonic()-t,3))
    require(report['originalHash']==report['sourceAfter'],'unified.source','source modified')
    save(dest/'manifest.json',report)
    return report

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('package',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--scratch',type=Path)
    parser.add_argument('serial',nargs='+',type=int)
    args=parser.parse_args()
    entries=decode((args.package/'supplement/inventory/samples.json').read_bytes())
    projects=project_list()
    require(len(projects)==len(entries) and all(s['name']==p.name for s,p in zip(entries,projects)),
            'unified.scope','unexpected input roster')
    failures=[]
    for number in args.serial:
        require(1<=number<=len(entries),'unified.sample','index')
        folder=args.out.resolve()/f'case-{number:02}'
        if (folder/'manifest.json').is_file():
            print(utc(),number,'already captured',flush=True)
            continue
        def log(*p):print(utc(),number,*p,flush=True)
        try:
            record=capture(projects[number-1],entries[number-1],folder,log,scratch=args.scratch)
            log('done',len(record['documents']),record['seconds'])
        except Exception as err:
            failures.append(number)
            traceback.print_exc()
            log('failed',str(err)[:150])
    print(utc(),'failed samples',failures,flush=True)
    return int(bool(failures))
if __name__=='__main__':sys.exit(main())
