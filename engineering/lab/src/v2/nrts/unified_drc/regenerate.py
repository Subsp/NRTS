"""Rebuild the SysML projection from the frozen observations.

Only comparison reads sealed model output. This operation never calls a live editor,
opens F-drive documents, runs a simulator, or assigns a new validation result.
"""
from __future__ import annotations
from pathlib import Path
from collections import Counter
import json
from ..electronics.archive import check_run
from ..electronics.route import Board
from ..electronics.evidence import fingerprint as fp
from ..kernel import digest,require
from . import exchange,physical,stage,roundtrip,catalog,sources,circuit
from .model import LAW,write,read
from .geometry import Shape
from .audit import gather

def native(t,dest):
    refs=[]
    for item in read(t/'data/native/inventory.json'):
        name='case-%02d'%item['sample']
        compiled=exchange.project(t/'data/native'/name,item,dest)
        require(compiled==read(t/'indices'/(name+'.json')),'rebuild.input',name)
        refs+=compiled['models']
    return refs

def metrology(t,aux,dest):
    refs=[]
    m=read(t/'indices/metrology.json')
    for q in m['sheetRules']:
        p=aux/'settings'/(q['sha256']+'.ecfg')
        require(digest(p.read_bytes())==q['sha256'],'rebuild.setting',q['id'])
        name='case-%02d'%q['sample']
        uid,defs=catalog.sheet_settings(p)
        require(uid==q['uid']and fp(defs)==fp(q['definitions']),'rebuild.settings',q['id'])
        dx,=[v for v in read(t/'indices'/(name+'.json'))['documents'] if v['document']==uid]
        refs.append(catalog.as_config(dest,'metrology/'+name,dx,defs,q['sha256']))
    for q in m['records']:
        d=read(t/('data/metrology/'+q['id']+'.json'));path='metrology/case-%02d'%q['sample']
        require(q['scope']==d['binding'],'rebuild.dimensions',q['id'])
        valid=[r for r in d['geometry'] if r['minimum']>0]
        refs+=catalog.project_pairs(valid,d['binding'],dest,path,q['id'])
        refs+=catalog.project_dimensions(d['sizes'],d['binding'],dest,path,q['id'])
    return refs

def geometry(t,aux,dest):
    flex=read(t/'data/physical/fpc.json')
    meta=read(t/'data/native/case-12/manifest.json')
    raw=read(t/'data/native/case-12/pcb-02.json')
    source=fp([raw,meta['boards'][flex['layout']]['hash'],flex['rules']])
    refs=physical.scan_models('FlexGap',flex['rows'],source,dest)
    refs+=physical.scan_models('FlexDimension',flex['sizes'],source,dest)
    rows,summary=physical.probe_rows(aux/'probes')
    require(fp(summary)==fp(read(t/'data/physical/probes.json')),'rebuild.probes','probe measurements')
    refs+=physical.scan_models('Stimulus',rows,fp(summary),dest,mode='stimulus')
    refs+=physical.pin_models(read(t/'data/physical/terminals.json'),dest)
    return refs

def circuits(t,e,dest):
    s=read(e/'source.json')
    binding,refs=sources.project_design(s,sources.read_parts(s),dest)
    require(fp(binding)==fp(read(t/'data/circuit/binding.json')),'rebuild.binding','source')
    logic=read(t/'data/circuit/logic.json');spice=read(t/'data/circuit/spice.json')
    from .logic import vectors,decode_events
    digital,mixed=decode_events((t/'raw/logic/edges.txt').read_text('ascii'),vectors(spice)[1])
    require(fp([digital,mixed])==fp([logic['digital'],logic['mixed']]),'rebuild.logic','edge decoding')
    logic.update(digital=digital,mixed=mixed)
    observations={}
    for role,fn,data in [('digital',circuit.digital,logic),('analog',circuit.soil,spice),('mixed',circuit.mixed,logic)]:
        observed,new=fn(binding,data,dest)
        observations[role]=observed;refs+=new
    require(fp(observations)==fp(read(t/'indices/circuits.json')['records']),'rebuild.observations','measurements')
    return refs

def stages(t,e,dest):
    refs=[];origin=fp(read(e/'source.json')['files'])
    for label in stage.STAGES:
        board=Board.open(e/'boards'/(('Candidate' if label=='CandidateReopen'else label)+'.epcb2'))
        r=read(e/'native'/(label+'.json'))
        report=check_run(r,read(e/'source.json'))
        compiled=stage.compile_stage(dest,label,board,r,report,origin)
        refs+=compiled[0]
        saved=read(t/'indices/stages'/(label+'.json'))
        require(fp(compiled[6])==fp(saved['metrics']),'rebuild.stage',label)
    return refs

def ordered_by_observation(raw,template):
    # The bridge stores canonical, sorted JSON. Recover the editor's field order
    # from its captured wire schema, and take every value from the bridge event.
    if isinstance(raw,dict):
        require(set(raw)==set(template),'rebuild.fields','unexpected record shape')
        return {k:ordered_by_observation(raw[k],template[k])for k in template}
    if isinstance(raw,list):
        if not raw:return []
        require(template,'rebuild.array','missing array type')
        return [ordered_by_observation(v,template[min(i,len(template)-1)])for i,v in enumerate(raw)]
    return raw

def widths(t,dest):
    refs=[];flex=read(t/'data/physical/fpc.json')
    meta=read(t/'data/native/case-12/manifest.json')
    captured=read(t/'data/native/case-12/pcb-02.json')
    original=meta['boards'][flex['layout']]
    template={(q['errorType'],frozenset(q)):q for q in captured['receipt']['items']}
    tracks=[]
    for q in flex['sizes']:
        if q['kind']!='Track':continue
        k=q['objects'][0][1];v=flex['geometry']['Track:'+k]
        tracks.append(Shape('Track',k,v['layer'],v['net'],tuple(v['a']),tuple(v['b']),v['r']))
    for ix,control in enumerate(read(t/'indices/roundtrip.json')['stages']):
        name=control['label']
        data=read(t/('data/roundtrip/'+name+'.json'))
        event=data['event'];values=event['receipt']['items']
        event['receipt']['items']=[ordered_by_observation(q,template[(q['errorType'],frozenset(q))])for q in values]
        source=ordered_by_observation(data['definitions'],original['definitions'])
        binding=fp([fp(roundtrip.snapshot_as_list(tracks)),source,control['boardHash']])
        require(fp(event)==control['sourceDigest']and binding==control['model'],'rebuild.width',name)
        refs+=roundtrip.compile_widths(dest,tracks,source,binding,name)
        altered=dict(original,definitions=source,hash=control['boardHash'])
        state=dict(meta,boards={flex['layout']:altered},originalHash=control['boardHash'],sample=80+ix,source='Width '+name)
        desc,items=exchange.translate(state,event,dest,'roundtrip/'+name)
        refs+=items
    return refs

def regenerate(package,dest,*,groups=None):
    t=package/'suite';e=package/'study/evidence';aux=package/'testdata'
    steps={'native':(native,(t,)),'metrology':(metrology,(t,aux)),'physical':(geometry,(t,aux)),
           'roundtrip':(widths,(t,)),'stages':(stages,(t,e)),'circuit':(circuits,(t,e))}
    expected=gather(t);rollup={}
    dest.mkdir(parents=True,exist_ok=False)
    write(dest/'models'/LAW.name,LAW.read_bytes())
    require((t/'models'/LAW.name).read_bytes()==LAW.read_bytes(),'rebuild.library','source digest')
    for label in groups or steps:
        fn,args=steps[label]
        refs=fn(*args,dest)
        matched=[f for f in expected if f.startswith(label+'/')]
        require(len(matched)==len(refs)==len({q['file'] for q in refs})and
          set(matched)=={q['file']for q in refs},'rebuild.scope',label)
        for ref in refs:
            f=ref['file']
            require(ref==expected[f] and (t/'models'/f).read_bytes()==(dest/'models'/f).read_bytes(),'rebuild.changed',f)
            p=Path('plans')/Path(f).with_suffix('.json')
            require((t/p).read_bytes()==(dest/p).read_bytes(),'rebuild.expected',f)
        rollup[label]=len(refs)
        print('byte-identical',label,len(refs),flush=True)
    summary={'files':sum(rollup.values()),'library':LAW.name,'groups':rollup,'freshSimulation':False,'reevaluated':False}
    write(dest/'reconstruction.json',summary)
    print('rebuilt models and assertion plans',summary['files'],flush=True)
    return summary
