"""Read-only cross-project native checks. No automation of edits, repours, or approvals here."""
from __future__ import annotations
from pathlib import Path
import json, tempfile, time
from ..kernel import require, digest
from .client import Client, disk, profile
from .evidence import CAMERA, CASE, fingerprint
from ..sources import native_reader
from .study import write, utc

PROBE=Path(__file__).with_name('inventory.js')

def import_sample(client,source,extension):
    if len(source)<720000 and extension=='.epro2':
        return client.import_archive(source,'copy')
    require(0<len(source)<=40*1024**2 and extension in ('.epro2','.epro'),'eda.input','archive type')
    script=Path(__file__).with_name('legacy_import.js'if extension=='.epro'else'archive_import.js').resolve(strict=True)
    folder=client.root/'copy'
    folder.mkdir()
    item=folder/('Study'+extension)
    write(item,source)
    spec={'input':item.as_posix(),'folder':folder.as_posix(),'size':len(source)}
    with client.session() as sid:
        out=client.run('invoke','--session',sid,'--ext-uuid','eda','--code-file',script.as_posix(),
          '--args',json.dumps(spec,ensure_ascii=False,separators=(',',':')),'--timeout','220000',timeout=250)
        require(out.get('size')==len(source) and item.read_bytes()==source,'eda.input','unexpected change')
    path,=folder.rglob('*.eprj3')
    require(path.resolve().is_relative_to(folder),'eda.path','bad copy path')
    return path

def classify_documents(data,filename):
    """Use the current effective revision only. Imported manifests can retain deleted UUIDs."""
    facts,members=native_reader().parse_with_members(data,'inventory',filename)
    require(facts['sha256']==digest(data),'eda.inventory_source','reader binding')
    def ids(deleted):
        return {name:sorted(m.uid for m in members.values()if m.kind==kind and bool(m.deleted)==deleted)
                for name,kind in [('pcbs','PCB'),('pages','SCH_PAGE')]}
    return dict(active=ids(False),deleted=ids(True))

def actual_roster(meta,scope):
    manifest={'pcbs':sorted(meta['pcbs']),'pages':sorted(meta['sheets'])}
    if not scope:
        return manifest
    for k in ('pcbs','pages'):
        live=set(scope['active'][k])
        removed=set(scope['deleted'][k])
        require(not live.intersection(removed)and live<=set(manifest[k])<=live|removed and
                len(live)==len(scope['active'][k]),'eda.inventory_scope','unexplained membership')
    return scope['active']

def imported_profile(project):
    value=json.loads(project.read_text(encoding='utf-8-sig'))
    if 'profile'in value:
        return value['profile']
    # Older files lack a profile on import. Extract UUIDs from every document header.
    found={'pcbs':[],'sheets':[]}
    for ext,kind,key in [('.epcb2','PCB','pcbs'),('.esch2','SCH_PAGE','sheets')]:
        for file in project.parent.rglob('*'+ext):
            ids=[]
            for line in file.read_bytes().splitlines():
                if b'||'not in line:continue
                head,body=line.split(b'||',1)
                if json.loads(head).get('type')!='DOCHEAD':continue
                row=json.loads(body.removesuffix(b'|'))
                if row['docType']==kind:ids.append(row['uuid'])
            require(len(ids)==1,'eda.inventory_scope','non-unique legacy header')
            found[key].append(ids[0])
    require(any(found.values()),'eda.inventory_scope','missing document headers')
    return found

def run_native(client,project,scope=None):
    project=project.resolve(strict=True)
    require(project.is_relative_to(client.root),'eda.path','private project only')
    doc=imported_profile(project)
    spec=dict(path=project.as_posix(),**actual_roster(doc,scope))
    before=disk(project.parent)
    manifest=json.loads(project.read_text(encoding="utf-8-sig"))
    probe_digest=digest(PROBE.read_bytes())
    readiness=None
    with client.session(project) as sid:
        if len(spec['pages'])>=40:
            readiness=client.run('invoke','--session',sid,'--code-file',PROBE.with_name('ready.js').resolve().as_posix(),
                '--args',json.dumps({'path':spec['path']},ensure_ascii=False),'--timeout','285000',timeout=300)
            require(readiness.get('state')=='ready','eda.inventory_not_ready','loading not complete')
        value=client.run('invoke','--session',sid,'--code-file',PROBE.resolve().as_posix(),
            '--args',json.dumps(spec,ensure_ascii=False,separators=(',',':')),'--timeout','600000',timeout=640)
    require(probe_digest==digest(PROBE.read_bytes()),'eda.inventory','script changed during run')
    after=json.loads(project.read_text(encoding="utf-8-sig"))
    fields=sorted(k for k in set(manifest)|set(after) if manifest.get(k)!=after.get(k))
    return dict(value,source=before,readback=disk(project.parent),manifestFields=fields,archiveRoster=scope,readiness=readiness,
                client=client.version,commands=list(client.history),scriptHash=probe_digest,
                expected={k:spec[k]for k in ('pcbs','pages')})

def validate(r,src):
    require(r['status']=='ready' and r['source']==r['readback'] and r['source'] and
        r['archiveHash']==src['sha256']==r['readHash'] and r['scriptHash']==digest(PROBE.read_bytes())
        and all(c['ok']for c in r['commands']) and r['commands'][-1]['op']=='session',
        'eda.inventory','not a confirmed read-only run')
    a,b=r['layouts'],r['schematics']
    ids=r['ids']
    require(ids==r['expected'] and sorted(x['uuid']for x in a)==ids['pcbs'] and len(a)==len(set(ids['pcbs']))
        and sorted(p for x in b for p in x['roster'])==ids['pages'] and len(ids['pages'])==len(set(ids['pages']))
        and len(set(x['uuid'] for x in b))==len(b),'eda.inventory_scope','document roster')
    require(len(a)==src['layouts'] and len(ids['pages'])==src['sheets'],'eda.inventory_count','archive vs import')
    for x in a+b:
        require('error'not in x and x.get('active')==x.get('uuid') and type(x['count'])is int and x['count']>=0
                and sum(x['rules'].values())==x['count'],'eda.inventory_document','incomplete document')
    for x in a:
        require(x['state']==('failed' if x['count'] else 'passed')and x['failedItems']==0 and
            x['count']==x["returned"]==sum(x['categories'].values()) and x['checkedAt']>0 and
            all(type(x[k])is int and x[k]>=0 for k in ('lines','components','nets')),
            'eda.inventory_check','incomplete layout')
    for x in b:
        require(x['pages']==len(x['roster'])>0 and x['count']==sum(x['counts'].values()),
                'eda.inventory_sheet','incomplete schematic')
    return dict(source=r['archiveHash'],receipt=fingerprint(r),
        layouts=[{k:x[k]for k in ['uuid','name','components','nets','lines','count','failedItems','categories']} for x in a],
        schematics=[{k:x[k]for k in ['uuid','pages','count','counts']}for x in b])

def audit(item,scratch):
    source=Path(item['source']).resolve(strict=True)
    require(source.suffix.lower() in {'.epro','.epro2'} and any(source.is_relative_to(x.resolve()) for x in
            (CAMERA,CASE/'工程资料')) and source.name==item['name'],'eda.inventory_source','unexpected source')
    start=time.monotonic()
    payload=source.read_bytes()
    require(digest(payload)==item['sha256'],'source.stale','archive')
    temp=Path(scratch).resolve(strict=True)
    require(not temp.is_relative_to(source.parent),'eda.output','isolated folder required')
    scope=classify_documents(payload,source.name)
    with tempfile.TemporaryDirectory(prefix='board-',dir=temp)as folder:
        client=Client(folder)
        project=import_sample(client,payload,source.suffix.lower())
        value=run_native(client,project,scope)
        value.update(archiveHash=digest(payload),readHash=digest(source.read_bytes()),finished=utc(),
                     elapsed=round(time.monotonic()-start,2))
        require(value['archiveHash']==value['readHash'],'source.stale','archive readback')
        return value

def project_list():
    return sorted(CAMERA.rglob('*.epro*'))+sorted((CASE/'工程资料').rglob('*.epro*'))
