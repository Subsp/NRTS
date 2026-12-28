"""Replay the sealed local study. Original F-drive archives, GUIs and simulators are NOT needed for a data-only audit."""
from __future__ import annotations
import argparse,math,json,sys,gzip
from collections import Counter
from pathlib import Path
from ..kernel import require,digest
from ..electronics.evidence import fingerprint
from .model import LAW,read,write,run_file
from .exchange import validate_case,classification
from .catalog import restored
from .stage import STAGES,collect
from .logic import vectors,decode_events,HDL
from .spice import make_deck
from .circuit import expected_cases
from .management import check_bundle,ModelReceipt
from .roundtrip import allowed_changes
from .geometry import recover

def gather(folder):
    refs={}
    for p in sorted((folder/'indices').rglob('*.json')):
        for ref in read(p).get('models',[]):
            key=ref['file']
            require(key not in refs,'audit.model.duplicate',key)
            refs[key]=ref
    actual={p.relative_to(folder/'models').as_posix() for p in (folder/'models').rglob('*.sysml')}
    require(set(refs)|{LAW.name}==actual,'audit.model.scope',sorted(actual^set(refs))[:4])
    for k in ('plans','results'):
        found={p.relative_to(folder/k).with_suffix('.sysml').as_posix()for p in (folder/k).rglob('*.json')}
        require(found==set(refs),'audit.result.scope',k)
    return refs

def controls(folder,refs):
    totals=Counter();summaries={}
    for k,ref in refs.items():
        proof=read((folder/'results'/k).with_suffix('.json'))
        require(proof['runtime']==fingerprint(read(folder/'runtime.json'))and
                proof['status']==('verified'if ref['assertions']else 'definitions') and
                proof['passed']==sum(row['ok'] for row in proof['verdicts']),'audit.verdict',k)
        result=collect(folder,[ref])
        require(len(result)==ref['assertions'],'audit.coverage',k)
        stats=dict(files=1,parts=ref['parts'],checked=ref['assertions'],agreed=proof['agreed'],passed=proof['passed'])
        totals.update(stats)
        summaries.setdefault(k.split('/')[0],Counter()).update(stats)
    return dict(totals),{k:dict(v)for k,v in sorted(summaries.items())}

def provenance(folder):
    inventory=read(folder/'data/native/inventory.json')
    require([x['sample']for x in inventory]==list(range(1,20)),'audit.roster','19 projects')
    counts=Counter();records=Counter();sheets=Counter();kinds=Counter();units=Counter()
    for sample in inventory:
        case='case-%02d'%sample['sample']
        scope=folder/'data/native'/case
        meta,docs=validate_case(scope,sample)
        index=read(folder/'indices'/(case+'.json'))
        require(index['source']==sample['sha256']and index['binding']==fingerprint(meta),'audit.capture',case)
        if meta.get('projection')and meta['projection'].get('mode')=='board-groups':
            for g in meta['projection']['groups']:
                report=read(scope/'groups'/str(g['index'])/'report.json')
                require(fingerprint(report)==g['hash'],'audit.group',g['group'])
                for doc in report['documents']:
                    q=read(scope/'groups'/str(g['index'])/(doc['id']+'.json'))
                    require(fingerprint(q)==doc['hash']and any(v['doc']==q['doc']and
                          fingerprint(v['receipt'])==fingerprint(q['receipt'])for v in docs),'audit.group.doc',doc['id'])
        counts['projects']+=1
        for raw in docs:
            uid=raw['doc']['uuid'];detail,=[d for d in index['documents'] if d['document']==uid]
            pcb=raw['kind']=='layouts';section='native/'+case
            for label,source in [('Rule',meta['boards'][uid]['definitions']if pcb else []),('Finding',raw['receipt']['items'])]:
                restored_items=restored(folder,section,detail,label)
                require(fingerprint(restored_items)==fingerprint(source),'audit.roundtrip',detail['id'])
                if label=='Rule':
                    records.update(q['type'] for q in source)
                else:
                    counts['board'if pcb else 'schematic']+=len(source)
                    if pcb:kinds.update(t['errorType']for t in source)
                    else:sheets.update(t['type']for t in source)
            counts['layouts'if pcb else 'parents']+=1
            counts['pages']+=detail['pages'];units.update(detail['types'])
    require(dict(counts)==dict(projects=19,layouts=62,parents=59,pages=375,board=51815,schematic=3475),
            'audit.totals',dict(counts))
    met=read(folder/'indices/metrology.json')
    added=0
    for row in met['sheetRules']:
        data=recover((folder/'models'/row['model']).read_text('utf8'))
        require(fingerprint(data)==fingerprint(row['definitions']),'audit.sheet',row['id'])
        added+=len(data)
    return dict(counts=dict(counts),origins=dict(records),boardTypes=dict(kinds),sheetTypes=dict(sheets),
         mode=dict(units),sheetRuleCount=added,sheetsWithSettings=len(met['sheetRules']))

def circuits(folder):
    base=folder/'data/circuit';raw=folder/'raw'
    binding=read(base/'binding.json');spice=read(base/'spice.json');logic=read(base/'logic.json')
    require(binding['origin']==spice['origin']==logic['origin']==fingerprint(binding['hashes'])and
        logic['spice']==fingerprint(spice),'audit.circuits','source')
    require(make_deck(binding)[0].encode()==(raw/'spice/rain.cir').read_bytes() and
             spice['deck']==digest((raw/'spice/rain.cir').read_bytes()),'audit.circuits','deck')
    for name,sig in spice['raw'].items():
        data=gzip.decompress((raw/'spice'/(name+'.gz')).read_bytes())
        require(sig['bytes']==len(data)and sig['sha256']==digest(data),'audit.spice',name)
    txt,recs=vectors(spice);path=raw/'logic'
    edges=(path/'edges.txt').read_text('ascii')
    require(txt.encode()==(path/'vectors.svh').read_bytes() and logic['vectors']==digest(txt.encode()) and
          logic['source']==digest((path/'workbench.sv').read_bytes())==digest(HDL.read_bytes())and
          digest(edges.encode())==logic['edges'],'audit.logic','stimulus')
    d,m=decode_events(edges,recs)
    require(fingerprint([d,m])==fingerprint([logic['digital'],logic['mixed']]),'audit.logic','edge log')
    result=read(folder/'indices/circuits.json')
    expected_cases(result['records'])
    return dict(scenarios=result['groups'],corners=len(spice['soil']),timePoints=spice['timePoints'],
       acPoints=spice['frequencyPoints'],simulators=[spice['engine'],logic['tool']+' '+logic['version']])

def width(folder):
    receipt=read(folder/'indices/roundtrip.json')
    old=(folder/'models'/receipt['model']).read_text('utf8')
    draft=(folder/'data/roundtrip/proposed.sysml').read_text('utf8')
    require(receipt['inputDigest']==digest(old.encode()) and receipt['proposedDigest']==digest(draft.encode()),
            'audit.width','source binding')
    allowed_changes(recover(old),recover(draft))
    widths=[]
    for row in receipt['stages']:
        label=row['label']
        data=read(folder/'data/roundtrip'/(label+'.json'))
        observations=data['event']['receipt']
        ids=sorted(q['obj1'] for q in observations['items']if q['errorType']=='Track Error')
        require(ids==data['predicted']==data['actual']and row['ids']==fingerprint(ids)and
           row['ruleHash']==fingerprint(data['definitions']) and row['sourceDigest']==fingerprint(data['event'])and
           row['native']==row['predicted']==len(ids)and observations['failedItems']==0 and
           observations['count']==row['boardCount']==len(observations['items']),'audit.reverse',label)
        widths.append(len(ids))
    require(widths==[85,681,85]and receipt['stages'][0]['boardHash']==receipt['stages'][2]['boardHash'],
          'audit.reverse','control')
    return widths

def audit(folder,*,repeat=None,save=False):
    refs=gather(folder)
    summary,scopes=controls(folder,refs)
    native=provenance(folder)
    inspection=read(folder/'indices/manager.json');data=ModelReceipt.model_validate(inspection['accepted'])
    expected=read(folder/'data/manager/pins.json')
    extra,count,stages=check_bundle(folder,expected)
    require(extra==data.evidenceDigest and count==data.checkCount and data.submission==expected['submission']and
      data.candidate==expected['candidate']and not data.writeAllowed and not data.releaseAllowed and data.linkCount==236,
      'audit.manager','attachment')
    result=dict(summary=summary,scopes=scopes,native=native,physical=read(folder/'indices/physical.json')['terminals'],
      independent=read(folder/'indices/metrology.json')['counts'],widths=width(folder),circuits=circuits(folder),
      stages=[s['pcb']['count']for s in stages],review=data.status,writeAllowed=False,releaseAllowed=False,
      indexDigest=fingerprint(refs),library=digest(LAW.read_bytes()))
    if repeat:
        from ..electronics.runtime import Runtime
        rt=Runtime();n=0
        selected=[v for k,v in refs.items() if repeat=='all'or k.startswith(repeat+'/')]
        require(selected,'audit.select',repeat)
        for ref in selected:
            orig=read((folder/'results'/ref['file']).with_suffix('.json'))
            r=run_file(folder,ref,rt,save=False)
            require(fingerprint(orig['verdicts'])==fingerprint(r['verdicts']),'audit.replay',ref['file'])
            n+=1
            if n%40==0:print('replayed',n,'/',len(selected),flush=True)
        print('runtime replay',n,len(selected),flush=True)
    if save:write(folder/'audit.json',result)
    elif (folder/'audit.json').exists():require(result==read(folder/'audit.json'),'audit.changed','prior audit')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path)
    p.add_argument('--save',action='store_true');p.add_argument('--repeat',choices=['all','native','circuit','physical','metrology','stages','roundtrip'])
    a=p.parse_args()
    r=audit(a.folder,repeat=a.repeat,save=a.save)
    print(json.dumps(r,ensure_ascii=False,indent=2))
