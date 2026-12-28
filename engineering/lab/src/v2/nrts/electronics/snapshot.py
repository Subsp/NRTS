"""Read back a completed study and recompute its provenance. No implicit default for unknowns."""
from __future__ import annotations
from pathlib import Path
from collections import Counter
from ..kernel import require,digest
from .archive import check_run,check_roundtrip
from .evidence import decode,fingerprint
from .experiments import profile
from .rules import board_rules,filter_rules,history_rules,uncertain_probe
from .reconstruction import reconstruct
from .intent import verify_screen
from .study import NAMES,CANDIDATE,qualify,same_measure

KEYS=('source','profile','reports','cases','plan','delta','roundtrip','confirmation','enumeration','controls','study')


def read(path):
    return decode(Path(path).read_bytes())


def load(root):
    data={k:read(root/(k+'.json'))for k in KEYS}
    data.update(metrics=read(root/'measurements.json'),mapping=read(root/'crosswalk.json'))
    plots=read(root/'board.json')
    data.update(plot=plots['source'],routed=plots['routed'])
    data['rules']={}
    for name in ["Review"+n for n in NAMES]+["InterlockStudy","InputStudy"]:
        data['rules'][name]={k:v for k,v in read(root/'checks'/(name+'.json')).items() if k!='outputs'}
    return data


def reproduce_rules(data,reports):
    e=data["source"]
    x=data["profile"]
    bind=fingerprint(e['files'])
    cases=[]
    for stage in NAMES:
        report=data['reports'][stage]
        p=reports[stage]
        board,=[v for k,v in p["source"].items()if k.endswith('.epcb2')]
        cases.append(board_rules(stage,data['metrics'][stage],dict(source=bind,receipt=report['evidence'],geometry=board,mode=stage)))
    return cases+[history_rules(x["history"],dict(source=bind,scope="archived-events")),
                  filter_rules(x["filter"],dict(source=bind,scope="exploratory-input"))]


def rerun(root,basis,runtime,*,data=None):
    """Consumer verification. Recompute both runtimes, including failures, from the actual overlays."""
    data=data or load(root)
    require(runtime.identity==data['study']['identity'],'eda.toolchain','runtime drift')
    proof=runtime.mapping(basis,data['source'])
    verify_screen(root,data,runtime,basis)
    require(all(proof[k]==v for k,v in data['mapping'].items()if k!='conversionHash'),
            'eda.crosswalk','graph drift')
    reports={k:read(root/'native'/(k+'.json'))for k in NAMES}
    results={}
    for case in reproduce_rules(data,reports):
        text=case.emit()
        cached=data['rules'][case.name]
        require((root/'models'/cached['file']).read_bytes()==text.encode(),'eda.model','overlay drift')
        x=runtime.evaluate(case.name,text,case.rules,basis.model)
        require(x['rules']==cached['rules'] and x['inputs']==cached['inputs'] and x['modelHash']==cached['modelHash'],
                'eda.receiver_rules','engine drift')
        results[case.name]=dict(checked=x['verified'],agree=x['agreed'],satisfied=x['passed'])
    probe,op=uncertain_probe(runtime)
    require(probe.encode()==(root/'controls'/'InstanceProbe.sysml').read_bytes() and op['rules']==[data['controls']['instance']],
            'eda.counterexample','instance behavior changed')
    return dict(engines=runtime.identity,mapping=proof['edges'],rules=results,negativeControl=op['rules'][0])


def check(root,basis,*,reparse=True):
    d=load(root)
    e=d['source']
    qualify(basis,e)
    basis.recheck()
    if reparse:
        now=basis.investigate()
        require(fingerprint(e)==fingerprint(now),'eda.source_readback','changed source projection')
    require(fingerprint(profile(basis,e))==fingerprint(d['profile']) and d['study']['source']==fingerprint(e['files']),
            'eda.profile','side data')
    results={}
    for tag in (*NAMES,'CandidateReopen','FreshReopen'):
        raw=read(root/'native'/(tag+'.json'))
        results[tag]=raw
        require(raw['source']==raw['readback'] and raw['scriptHash']==d['study']['scriptHash'] and
                raw['client']==d['study']['client'],'eda.snapshot','readback changed')
        summary=check_run(raw,e)
        require(len(summary['grouped'])==2 and summary['pinDelta']==0 and not summary["failedItems"],
                'eda.endpoints','insufficient net evidence')
        if tag in NAMES:
            require(summary==d['reports'][tag],'eda.report',tag)
        else:
            require(same_measure(summary,d['reports']['Candidate']),'eda.repeat',tag)
    for k in ('RepourWrite','FreshRebuild'):
        raw=read(root/'native'/(k+'.json'))
        row=raw["results"][0]
        require(raw['scriptHash']==d['study']['scriptHash'] and row['saved'] and row['rebuilt']==1 and
                row['after']['failedItems']==0 and row['after']['totalCount']==d['reports']['Repour'if k=='RepourWrite'else 'Candidate']['count'],
                'eda.rebuild','native rebuild not repeated')
    reconstruct(root,d,basis,results)
    verify_screen(root,d)
    a=basis.data[basis.design]
    b=(root/CANDIDATE).read_bytes()
    require(d['roundtrip']==check_roundtrip(a,b,d['delta']) and
          all(results[t]['inputArchive']==digest(b)for t in ('Candidate','CandidateReopen','FreshReopen'))
          and results['Source']['inputArchive']==digest(a),'eda.identity','board/source binding')
    require(d['confirmation']['counts']==[0]*4 and len(set(d['confirmation']['checkedAt']))==4 and
          d['confirmation']['copperBeforeSave']['geometry']==d['confirmation']['copperAfterSave']['geometry'],
          'eda.repeat','confirmation')
    for case in reproduce_rules(d,results):
        stored=read(root/'checks'/(case.name+'.json'))
        require(stored['verified']==stored['agreed']==len(stored['rules'])==len(case.rules)
                and stored['passed']==sum(int(row['ok'])for row in stored['rules']) and
                stored['file']==case.name+'.sysml' and stored['hash']==digest(case.emit().encode()) and
                (root/'models'/stored['file']).read_bytes()==case.emit().encode() and
                {x['id']for x in stored['rules']}==set(case.rules) and stored['engines']==d['study']['identity'],
                'eda.assertion','measurement binding')
        for row in stored['rules']:
            expected=case.rules[row['id']]
            require(all(row[k]==v for k,v in expected.items())and row['agreed'] and
                row['toolkit']==('satisfied'if row['ok']else 'violated') and
                row['receiver']==('holds'if row['ok']else 'fails'),'eda.verdict',row['id'])
    control=read(root/'controls'/'InstanceProbe.json')
    require(control['rules']==[d['controls']['instance']]and not control['rules'][0]['agreed'] and
            control['hash']==digest((root/'controls'/'InstanceProbe.sysml').read_bytes()),
            'eda.counterexample','control mismatch')
    expected={v["key"]:(v["path"],v["ends"])for v in e['projection']}
    require(len(d['mapping']['bindings'])==d['mapping']['edges']==len(expected)>0 and
            {v['native']:(v['path'],v['endpoints'])for v in d['mapping']['bindings']}==expected and
            d["mapping"]["sourceModelHash"]==e["modelSummary"]["hash"],"eda.mapping","endpoints")
    basis.recheck()
    return d


def extra_board(receipt):
    require(receipt.get('state')=='ready' and all(c['ok']for c in receipt['commands'])
           and receipt['source']==receipt['readback'],'eda.holdout','not read only')
    layouts=[]
    diagrams=[]
    for x in receipt['results']:
        require('error' not in x and 'drc'in x,'eda.holdout','no receipt')
        if x['kind']=='pcb':
            r=x['drc']
            require(r['failedItems']==0 and r['totalCount']==len(r['violations']) and
                    (r['state']=='passed')==(r['totalCount']==0),'eda.holdout','incomplete check')
            layouts.append(dict(name=x['name'],uuid=x['uuid'],lines=x['lines'],nets=len(x['nets']),
                components=len(x['refs']),count=r['totalCount'],failedItems=r['failedItems'],
                categories=dict(Counter(v['errorType']for v in r['violations']))))
        else:
            require(x['kind']=='sch'and isinstance(x['drc'],list),'eda.holdout','incomplete schematic')
            diagrams.append(dict(uuid=x['uuid'],pages=len(x['pages']),count=len(x['drc']),
                counts=dict(Counter(v['type']for v in x['drc']))))
    return dict(source=receipt['archiveHash'],receipt=fingerprint(receipt),layouts=layouts,schematics=diagrams)
