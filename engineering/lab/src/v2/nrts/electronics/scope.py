"""Read active board scopes from a local conversion. Project manifests are derived.
Do not edit board or schematic bytes. No results from these copies certify the unfiltered project.
"""
from __future__ import annotations
from pathlib import Path
import json
from collections import Counter
from .evidence import decode,fingerprint
from .client import disk
from .study import write
from ..kernel import require,digest

KINDS={'.epcb2':('PCB','pcbs'),'.esch2':('SCH_PAGE','sheets'),'.ecfg':('SCH','schematics')}


def locate(file):
    kind,key=KINDS[file.suffix]
    docs=[]
    with file.open('rb')as stream:
        for line in stream:
            if b'DOCHEAD'not in line[:90]:continue
            head,body=line.split(b'||',1)
            if decode(head)['type']!='DOCHEAD':continue
            v=decode(body.rstrip(b'\r\n').removesuffix(b'|'))
            if v['docType']==kind:docs.append(v['uuid'])
    require(len(docs)==1,'eda.inventory_scope','ambiguous document')
    return key,docs[0]


def collect(project,roster):
    base=project.parent.resolve()
    m=decode(project.read_bytes())['profile']
    active=roster['active']
    require(not m.get('panels') and not m.get('blockSymbols'),'eda.inventory_scope','auxiliary geometry')
    identities={}
    for file in sorted(base.rglob('*')):
        require(not file.is_symlink()and not file.is_junction() and file.resolve().is_relative_to(base),'eda.path','link')
        if file.suffix not in KINDS:continue
        key,uid=locate(file)
        require((key,uid)not in identities and uid in m[key],'eda.inventory_scope','unmatched ID')
        identities[key,uid]=file
    for key in ('pcbs','sheets','schematics'):
        require(set(m[key])=={n for k,n in identities if k==key},'eda.inventory_scope','not all imported files present')
    groups={}
    for uid in active['pcbs']:
        board=m['pcbs'][uid]['board']
        require(board in m['boards'] and board not in groups,'eda.inventory_scope','ambiguous board')
        groups[board]={'pcbs':[uid],'sheets':[],'schematics':[]}
    for uid in active['pages']:
        parent=m['sheets'][uid]['schematic_uuid']
        board=m['schematics'][parent]['board']
        require(board in groups,'eda.inventory_scope','unpaired schematic')
        if parent not in groups[board]['schematics']:
            groups[board]['schematics'].append(parent)
        groups[board]['sheets'].append(uid)
    require(all(len(g['schematics'])==1 for g in groups.values()),'eda.inventory_scope','board configuration')
    return dict(files=identities,groups=groups,manifestHash=digest(project.read_bytes()),tree=disk(base))


def subset(project,record,target,keep):
    require(not target.exists()and not target.resolve().is_relative_to(project.parent.resolve())
            and digest(project.read_bytes())==record['manifestHash'],'eda.output','target or source')
    manifest=decode(project.read_bytes())
    meta=manifest['profile']
    selected={'boards':set(keep)}
    for key in ('pcbs','sheets','schematics'):
        selected[key]={uid for board in keep for uid in record['groups'][board][key]}
    for key,keys in selected.items():
        meta[key]={k:v for k,v in meta[key].items()if k in keys}
    require(manifest['boards']==[]and not manifest['default_sheet'],'eda.inventory_scope','unexpected default')
    target.mkdir(parents=True)
    result=target/project.name
    # Use the editor's exact layout, including its convention of no final newline.
    write(result,json.dumps(manifest,ensure_ascii=False,allow_nan=False,indent=2).encode())
    expected={}
    for (kind,uid),file in record['files'].items():
        if uid in selected[kind]:
            name=file.relative_to(project.parent).as_posix()
            value=file.read_bytes()
            require(digest(value)==record['tree'][name],'eda.inventory_scope','file changed')
            write(target/name,value)
            expected[name]=dict(kind=kind,id=uid,sha256=digest(value))
    actual=disk(target)
    require(set(actual)==set(expected)|{result.name}and all(actual[k]==v['sha256']for k,v in expected.items()),
            'eda.inventory_scope','incomplete files')
    return result,dict(kept=sorted(keep),manifestBefore=record['manifestHash'],manifestAfter=actual[result.name],
                       files=expected,projectionHash=fingerprint(expected))
