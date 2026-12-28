"""Recovery path for unavailable whole-project receipts. Fresh isolated tab set per document scope."""
from pathlib import Path
import tempfile,json,time
from .client import Client,disk,profile
from .evidence import decode,CASE,CAMERA,fingerprint
from .study import utc,write
from .inventory import import_sample,classify_documents,actual_roster,imported_profile
from ..kernel import Problem,digest,require

SCRIPT=Path(__file__).with_name('document.js')

def fields(a,b,path=''):
    if a==b:return []
    if isinstance(a,dict)and isinstance(b,dict):
        changed=[]
        for k in sorted(set(a)|set(b)):
            key=path+'/'+str(k)
            if k not in a or k not in b:
                changed.append(key)
            else:
                changed.extend(fields(a[k],b[k],key))
        return changed
    return [path]

def audit_each(entry,dest,progress=print,*,retake=False,timeout=125):
    original=Path(entry['source']).resolve(strict=True)
    require(original.suffix.lower()in ('.epro','.epro2')and
            any(original.is_relative_to(v.resolve())for v in (CAMERA,CASE/'工程资料'))and
            not dest.resolve().is_relative_to(original.parent),'eda.input','source')
    src=original.read_bytes()
    scope=classify_documents(src,original.name)
    require(digest(src)==entry['sha256'],'source.stale','board')
    dest.mkdir(parents=True)
    out=dict(archiveHash=digest(src),scriptHash=digest(SCRIPT.read_bytes()),runs=[])
    with tempfile.TemporaryDirectory(dir=dest,prefix='audit-')as tmp:
        client=Client(tmp)
        project=import_sample(client,src,original.suffix.lower())
        initial=disk(project.parent)
        meta=imported_profile(project)
        out.update(source=initial,client=client.version,importCommands=list(client.history))
        out['archiveRoster']=scope
        expected=actual_roster(meta,scope)
        layout_keys=set(expected['pcbs'])
        page_keys=set(expected['pages'])
        def invoke(mode,item=None):
            spec={'mode':mode}
            if mode=='roster':
                spec.update(path=project.as_posix(),pcbs=sorted(layout_keys),pages=sorted(page_keys))
            else:spec['item']=item
            return client.run('invoke','--session',sid,'--code-file',SCRIPT.resolve().as_posix(),
              '--args',json.dumps(spec,ensure_ascii=False,separators=(',',':')),'--timeout',str(timeout*1000),timeout=timeout+20)
        with client.session(project)as sid:
            out['roster']=roster=invoke('roster')
        require(len(roster['layouts'])==entry['layouts']and
                sum(len(x['roster'])for x in roster['schematics'])==entry['sheets'],'eda.inventory_scope','import')
        for kind in ('layouts','schematics'):
            for i,item in enumerate(roster[kind]):
                for attempt in range(2 if retake else 1):
                    stamp=time.monotonic()
                    progress(kind,i,attempt,'start')
                    record=dict(kind=kind,index=i,attempt=attempt,uuid=item['uuid'],source=disk(project.parent))
                    cursor=len(client.history)
                    manifest=decode(project.read_bytes())
                    try:
                        with client.session(project)as sid:
                            record['operation']='roster'
                            now=invoke('roster')
                            require(any(x==item for x in now[kind]),'eda.inventory_scope','new copy')
                            record['operation']='activate'
                            selection=invoke('activate',item)
                            record['selection']=selection
                            progress(kind,i,attempt,'active',selection.get('components',selection.get('pages')))
                            record['operation']='check'
                            data=invoke('check',item)
                            record['result']=dict(item,**selection,**data)
                            record['operation']='done'
                            progress(kind,i,attempt,'count',data.get('count'))
                    except Exception as exc:
                        record['error']=('timeout'if 'TIMEOUT'in str(exc) else getattr(exc,'code',type(exc).__name__))
                        progress(kind,i,attempt,'error',record['error'])
                    record.update(readback=disk(project.parent),manifestChange=fields(manifest,decode(project.read_bytes()))[:100],
                            commands=list(client.history[cursor:]),elapsed=round(time.monotonic()-stamp,2))
                    record['changed']=sorted(k for k in set(record['source'])|set(record['readback'])
                               if record['source'].get(k)!=record['readback'].get(k))
                    progress(kind,i,attempt,'changed',record['changed'][:2],record['manifestChange'][:5])
                    out['runs'].append(record)
                    write(dest/(kind+'-'+str(i)+'-'+str(attempt)+'.json'),record)
                    if 'error'in record or not record['changed']:break
        out.update(readback=disk(project.parent),readHash=digest(original.read_bytes()),finished=utc())
    require(out['archiveHash']==out['readHash']and digest(SCRIPT.read_bytes())==out['scriptHash'],'source.stale','archive')
    write(dest/'result.json',out)
    return out
