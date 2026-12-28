"""Validate supplemental native scans and expose scope and open issues without merging different boards."""
from __future__ import annotations
from collections import Counter
from pathlib import Path
from ..kernel import require,digest
from .inventory import validate,classify_documents,project_list
from .document_audit import SCRIPT
from .evidence import fingerprint
from .snapshot import read

def recover(data,entry):
    require(data['archiveHash']==entry['sha256']==data['readHash']and data['scriptHash']==digest(SCRIPT.read_bytes())
            and data['roster']['state']=='ready' and data['importCommands']and all(x['ok']for x in data['importCommands']),
            'eda.recovery','source mismatch')
    roster=data['roster']
    layouts=roster['layouts']
    schematics=roster['schematics']
    require(len(layouts)==len({r['uuid'] for r in layouts})==entry['layouts'] and
        len(schematics)==len(set(r["uuid"]for r in schematics))and
        sum(len(r['roster'])for r in schematics)==len(set(p for r in schematics for p in r['roster']))==entry['sheets'],
        'eda.recovery','scope mismatch')
    selected={'layouts':[],'schematics':[]}
    groups=[]
    changed=set()
    for k in selected:
        for index,target in enumerate(roster[k]):
            runs=[r for r in data['runs']if r['kind']==k and r['index']==index]
            require(runs and len(runs)<=2 and [r['attempt']for r in runs]==list(range(len(runs))),
                 'eda.recovery','unexpected retry')
            groups.extend(runs)
            for r in runs:
                require(r['operation']=='done' and r['uuid']==target['uuid']==r['result']['active']==r['result']['uuid']
                   and all(x['ok']for x in r['commands']) and [x['op']for x in r['commands']]==
                   ['open','invoke','invoke','invoke','session'] and 'error'not in r,
                   'eda.recovery','failed client action')
                before,after=r['source'],r['readback']
                edits=sorted(x for x in set(before)|set(after)if before.get(x)!=after.get(x))
                require(edits==r['changed']and not any(x.endswith('.epcb2')for x in edits),
                        'eda.recovery','board changed during read')
                changed.update(edits)
            last=runs[-1]
            require(last['source']==last['readback'],'eda.recovery','no stable read')
            item=last['result']
            require(item['count']==sum(item['rules'].values()) and item['count']>=0 and
                 all(x['result']['count']==item['count']for x in runs),'eda.recovery','incomplete check')
            if k=='layouts':
                require(item['state']==('failed' if item['count']else'passed')and
                   item['failedItems']==0 and item['returned']==sum(item['categories'].values())==item['count']
                   and item['checkedAt']>0,'eda.recovery','incomplete layout')
                keys=('name','uuid','components','nets','lines','count','failedItems','categories')
            else:
                require(item['roster']==target['roster']and len(item['roster'])==item['pages'] and
                   item['count']==sum(item['counts'].values()),'eda.recovery','incomplete schematic')
                keys=('uuid','pages','count','counts')
            selected[k].append({key:item[key]for key in keys})
    require(groups==data['runs'],'eda.recovery','undocumented result')
    across={key for key in set(data['source'])|set(data['readback'])
             if data['source'].get(key)!=data['readback'].get(key)}
    changed.update(across)
    require(not any(x.endswith('.epcb2')for x in changed),'eda.recovery','layout changed')
    return dict(source=entry['sha256'],receipt=fingerprint(data),**selected,
            quality='converted'if changed else'separate',changedFiles=dict(Counter(Path(n).suffix for n in changed)),
            retries=len(groups)-len(layouts)-len(schematics))


def validate_scan(entry,report,scope):
    if 'runs'in report:
        r=recover(report,entry)
    else:
        r=validate(report,entry)
        r.update(quality='stable',retries=0,changedFiles={})
    # Match the editor's active IDs to the parser's surviving documents, including old EPRO imports.
    sheets=report.get('roster',report)['schematics']
    require(sorted(x['uuid']for x in r['layouts'])==scope['active']['pcbs'] and
        sorted(p for x in sheets for p in x['roster'])==scope['active']['pages'],
           'eda.inventory_scope','not the active documents')
    r['removed']={k:len(v)for k,v in scope['deleted'].items()}
    for x in r['layouts']:
        x['limits']=[name for name,key in [('无器件','components'),('无网络','nets'),('无直线','lines')] if not x[key]]
    return r


def totals(survey):
    boards=[(e,r) for e in survey if e.get('native') for r in e['native']['layouts']]
    sch=[r for e in survey if e.get('native') for r in e['native']['schematics']]
    counts=Counter()
    for r in sch:counts.update(r['counts'])
    return dict(projects=len(survey),layouts=sum(e.get('layouts',0)for e in survey),
        pages=sum(e.get('sheets',0) for e in survey),pads=sum(e.get('pads',0)for e in survey),
        networks=sum(e.get('nets',0)for e in survey),memberships=sum(e.get('assigned',0)for e in survey),
        readStates=dict(Counter(e['state']for e in survey)),checkedProjects=sum(bool(e.get('native'))for e in survey),
        checkMode=dict(Counter(e['native']['quality']for e in survey if e.get('native'))),
        checkedLayouts=len(boards),checkedSchematics=len(sch),pagesInCheckedSchematics=sum(x['pages']for x in sch),
        boardViolations=sum(v['count']for _,v in boards),schematicFindings=dict(counts),
        nonzero=sum(bool(v['count'])for _,v in boards),zero=sum(v['count']==0 for _,v in boards),
        zeroWithoutComponentsOrNets=sum(v['count']==0 and(not v['components']or not v['nets'])for _,v in boards),
        zeroWithCaveats=sum(v['count']==0 and bool(v['limits']or e['state']!='parsed'or e['native']['quality']=='converted')
                             for e,v in boards),
        failedChecks=sum(x['failedItems']for _,x in boards))


def verify_sources(items):
    originals={f.name:f for f in project_list()}
    require(len(originals)==len(items)and set(originals)=={x['name']for x in items},'source.stale','sample list changed')
    for r in items:
        f=originals[r['name']]
        require(f.is_file() and not f.is_symlink() and digest(f.read_bytes())==r['sha256'],
                'source.stale','sample hash changed')
    return originals
