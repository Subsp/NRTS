"""Run traceable, independent checks against restored SysML definitions, including controlled discrepancies."""
from __future__ import annotations
import argparse,json,math,collections,itertools,re
from pathlib import Path
from collections import Counter,defaultdict
from ..kernel import require,digest,packed
from ..electronics.evidence import fingerprint
from ..electronics.runtime import Runtime
from ..electronics.route import Board,point,read_records,MM,project
from .model import Model,read,write
from .batch import init,check_all
from .geometry import (archive,resolve,restore_rules,tracks,annuli,fpc_pads,compare_pairs,fpc_limits,dimensions,
                  rain_clearance,safe_matrix,neighbors,distance,pad,by_kind)
from .probe import STEPS

def document(root,capture,n,ident):
    meta=read(capture/f'case-{n:02}/manifest.json')
    raw=read(capture/f'case-{n:02}'/(ident+'.json'))
    uid=raw['doc']['uuid']
    idx=read(root/'indices'/f'case-{n:02}.json')
    doc,=[q for q in idx['documents']if q['document']==uid]
    folder=f'native/case-{n:02}'
    rules={}
    if raw['kind']=='layouts':
        rules=resolve(restore_rules(root,doc,meta['boards'][uid],folder))
    require(idx['binding']==fingerprint(meta) and doc['count']==len(raw['receipt']['items']),'physical.binding',uid)
    return meta,raw,rules

def mm(v):return (round(v*MM,12),'mm')
def scan_models(label,rows,binding,out,section='physical',mode='geometry'):
    refs=[]
    for n in range(0,len(rows),108):
        chunk=rows[n:n+108]
        model=Model(label+f'M{n//108:04d}',fingerprint([binding,chunk]),mode)
        model.part('originInfo',dict(geometryBinding=binding,measurementDigest=fingerprint(chunk)))
        for i,row in enumerate(chunk,n):
            key=f'site{i:05d}'
            fields=dict(feature=row['kind'],objectA=row['objects'][0][1],copperLayer=row['layer'],
                        valueMeasured=mm(row['observed']),lowerLimit=mm(row['minimum']))
            if len(row['objects'])>1:fields['objectB']=row['objects'][1][1]
            if 'maximum'in row:fields['upperLimit']=mm(row['maximum'])
            if row.get('record'):fields['nativeRecord']=row['record']
            if row.get('net'):fields['signalA']=row['net'][0]
            if len(row.get('net',[]))==2:fields['signalB']=row['net'][1]
            model.part(key,fields)
            model.check(key+'Min','Clearance',dict(observed=key+'.valueMeasured',minimum=key+'.lowerLimit'),
                         row['observed']>=row['minimum'],domain=mode,kind=row['kind'],row=i)
            if 'maximum'in row:
                model.check(key+'Max','Clearance',dict(observed=key+'.upperLimit',minimum=key+'.valueMeasured'),
                         row['maximum']>=row['observed'],domain=mode,kind=row['kind'],row=i)
        refs.append(model.freeze(out,sub=section))
    return refs

def schematic(files,issues):
    """Locate only symbols and terminals that can be transformed exactly. Include wire interiors."""
    targets={(p['sheet'],p['primitiveId']):p for t in issues if t['rule']=='CHECKFLOATPIN'for p in t['primitives']}
    markers={(p['sheet'],p['primitiveId'])for t in issues if t['rule']=='NETOBJECTONGRID'for p in t['primitives']}
    matches=set();records=[];raw_grid=[];documents=[]
    for path in sorted(files):
        rr=read_records(path)
        uid,={uid for family,uid,_,_in in rr if family=='SCH_PAGE'}
        obj={(t,k):v for(f,u,t,k),(_,v)in rr.items()if f=='SCH_PAGE' and u==uid}
        documents.append(dict(id=uid,hash=digest(path.read_bytes()),title=obj['META','META']['title']))
        attrs=defaultdict(dict)
        for v in by_kind(obj,'ATTR').values():attrs[v['parentId']][v['key']]=v.get('value')
        segments=defaultdict(list)
        for line in by_kind(obj,'LINE').values():segments[line['lineGroup']].append(point(line))
        for key,pts in segments.items():
            if (uid,key)in markers:raw_grid.append(dict(id=key,kind='wire',page=uid,points=pts))
        for key,v in by_kind(obj,'COMPONENT').items():
            require(v['rotation']==0 and not v.get('isMirror')and v['yAxisDirection']=='up','physical.rotation',key)
            dev=attrs[key]['Device']
            symbol=rr['DEVICE',dev,'META','META'][1]['attributes']['Symbol']
            pins=[]
            for(f,s,t,k),(_,pin)in rr.items():
                if f!='SYMBOL'or s!=symbol or t!='PIN'or pin['partId']!=v['partId']:continue
                xy=(v['x']+pin['x'],v['y']+pin['y'])
                pins.append(xy)
                attached=[w for w,lines in segments.items()if any(math.dist(xy,project(xy,a,b))<1e-7 for a,b in lines)]
                ident=key+'-'+k
                record=dict(page=uid,component=key,symbol=symbol,pin=k,label=attrs[key]['Designator'],id=ident,
                    xy=xy,wires=attached,reported=(uid,ident)in targets)
                if not attached:
                    matches.add((uid,ident))
                    if record['reported']:
                        p=targets[uid,ident]
                        require(record['label']==p['designator'],'physical.pin',ident)
                        record['number']=p['name']
                records.append(record)
            if (uid,key)in markers:raw_grid.append(dict(id=key,kind='part',page=uid,points=pins))
    require(len(documents)==3 and len(records)==209 and matches==set(targets) and len(markers)==len(raw_grid),
          'physical.schematic',[len(matches),len(targets),len(matches^set(targets)),len(raw_grid)])
    return dict(pages=documents,pins=records,grid=raw_grid,disconnected=sum(not q['wires']for q in records))

def pin_models(doc,out):
    refs=[]
    for start in range(0,len(doc['pins']),110):
        m=Model(f'TerminalWiring{start:03d}',fingerprint(doc),'sheet-wiring')
        m.part('wireRule',dict(needed=1))
        for j,p in enumerate(doc['pins'][start:start+110],start):
            k=f'terminal{j:03d}'
            m.part(k,dict(documentId=p['page'],componentId=p['component'],designator=p['label'],nativeId=p['id'],
                          wireCount=len(p['wires']),posX=p['xy'][0],posY=p['xy'][1]))
            m.check(k+'Wired','MinimumCount',dict(observed=k+'.wireCount',minimum='wireRule.needed'),bool(p['wires']),
                 domain='pinWiring',pin=p['id'])
        refs.append(m.freeze(out,sub='physical'))
    return refs

def probe_rows(probes):
    runs=[];records=[];actual=[]
    for index,path in enumerate(sorted(probes.glob('run*.json'))):
        run=read(path)
        require(run['receipt']['failedItems']==0 and run['receipt']['count']==len(run['receipt']['items'])and
                 len(run['steps'])==len(STEPS) and all(c['ok']for c in run['commands']),'physical.probe',path.name)
        shapes={t['key']:t for t in run['observed']['observed']}
        series=[]
        for step,d in zip(run['steps'],STEPS):
            require(step['deficit']==d,'physical.step','stimulus')
            a,b,c=(shapes[r['key']]for r in step['rows'])
            for q in (a,b,c):
                require(q['StartY']==q['EndY'] and q['Layer']==1 and q['EndX']-q['StartX']>10,'physical.line',q)
            require(a['StartX']==b['StartX'] and a['EndX']==b['EndX'] and a['Net']!=b['Net'],'physical.pair',a)
            gap=round(abs(b['StartY']-a['StartY'])-(a['LineWidth']+b['LineWidth'])/2,7)
            width=c['LineWidth']
            require(abs(gap-step['minimum']+d)<1e-6 and abs(width-step['widthMin']+d)<1e-6,'physical.probe',d)
            for typ,obs,lo,objects in [('spacing',gap,step['minimum'],(a,b)),('width',width,step['widthMin'],(c,))]:
                rec=step[typ]
                if rec:
                    require(rec[0] in run['receipt']['items'],'physical.probe',d)
                    if typ=='spacing':require(abs(rec[0]['minDistance']*10-gap)<1e-5,'physical.probe','distance')
                row=dict(kind=typ,objects=[('Track',o['key']) for o in objects],layer=1,net=[o['Net']for o in objects],
                        observed=obs,minimum=lo,ok=obs>=lo,run=index+1,deficit=d,alert=bool(rec))
                if rec:row['record']=rec[0]['globalIndex']
                records.append(row);series.append((typ,d,obs,lo,bool(rec)))
        actual.append(series)
        runs.append(dict(digest=fingerprint(run),editor=run['editor'],probes=len(shapes),alerts=len(run['receipt']['items'])))
    require(len(runs)==2 and actual[0]==actual[1],'physical.repeat','different stimulus or outcomes')
    intervals={}
    for test in ('spacing','width'):
        rows=[z for z in records if z['kind']==test and z['run']==1]
        no=max(z['deficit']for z in rows if not z['alert'])
        yes=min(z['deficit']for z in rows if z['alert'])
        require(no<yes and no>0,'physical.threshold',test)
        intervals[test]=dict(noAlertMil=no,firstAlertMil=yes,reported=sum(q['alert']for q in rows),
            aboveLimit=sum(q['ok']for q in rows),strictFailure=sum(not q['ok']for q in rows))
    return records,dict(runs=runs,intervals=intervals,sweep=records[:2*len(STEPS)])

def load_board(meta,raw,root):
    b=meta['boards'][raw['doc']['uuid']]
    selection=[f for f in root.rglob('*.epcb2')if f.name==Path(b['file']).name and digest(f.read_bytes())==b['hash']]
    require(selection,'physical.archive',b['file'])
    return selection[0]

def execute(out,capture,fpc,rain,probes):
    rt=Runtime();init(out,rt)
    meta,raw,rules=document(out,capture,12,'pcb-02')
    path=load_board(meta,raw,fpc)
    uid,obj,data=archive(path)
    lines=tracks(obj);holes=annuli(obj);pads=fpc_pads(obj,data);items=raw['receipt']['items']
    fitted=lines+holes+pads
    pairs,summary,missing=compare_pairs(fitted,fpc_limits(rules),items)
    sizes=dimensions(lines,holes,rules,items)
    require(not missing and all(v['maxDelta']<1e-5 and v['matched']==v['reported'] for v in summary.values()),
           'physical.calibration',missing)
    widths={v['obj1'] for v in items if v['errorType']=='Track Error'}
    vias={v['obj1'] for v in items if v['errorType']=='Via Size'}
    require(all({q['objects'][0][1]for q in sizes if q['kind']==kind and not q['ok']}==t for kind,t in [('Track',widths),('Via',vias)]),
        'physical.width','different original ids')
    holeonly=[t for t in sizes if t['kind']=='Hole'and not t['ok'] and t['objects'][0][1]not in vias]
    geometries={s.kind+':'+s.key:dict(a=s.a,b=s.b,r=s.radius,rect=s.rect,layer=s.layer,net=s.net)for s in fitted}
    metrics=dict(layout=uid,geometry=geometries,rows=pairs,sizes=sizes,summary=summary,rules=rules)
    write(out/'data/physical/fpc.json',metrics)
    source=fingerprint([raw,meta['boards'][uid]['hash'],rules])
    refs=scan_models('FlexGap',pairs,source,out)
    refs+=scan_models('FlexDimension',sizes,source,out)
    report=dict(objects=len(fitted),traces=len(lines),vias=len(holes)//2,pads=len(pads),sweep=len(pairs),
         matched=sum(r['matched']for r in summary.values()),extra=sum(len(r['additional'])for r in summary.values()),
         width=len(widths),via=len(vias),innerOnly=len(holeonly),native=len(items),categories=summary,
         maxDeltaMil=max(t['maxDelta']for t in summary.values()),source=source)
    print('physical',report['matched'],report['extra'],report['innerOnly'],flush=True)
    data,stimulus=probe_rows(probes)
    write(out/'data/physical/probes.json',stimulus)
    refs+=scan_models('Stimulus',data,fingerprint(stimulus),out,mode='stimulus')
    m,r,_=document(out,capture,17,'sch-01')
    files=[f for f in rain.rglob('*.esch2') if digest(f.read_bytes())in m['after'].values()]
    sheet=schematic(files,r['receipt']['items'])
    write(out/'data/physical/terminals.json',sheet)
    refs+=pin_models(sheet,out)
    print('terminals',len(sheet['pins']),sheet['disconnected'],'models',len(refs),flush=True)
    verified=check_all(out,refs,rt,resume=True)
    index=dict(flex=report,stimulus=stimulus['intervals'],terminals=dict(checked=len(sheet['pins']),unwired=sheet['disconnected'],
             grid=dict(Counter(q['kind']for q in sheet['grid']))),models=refs,verification=verified)
    write(out/'indices/physical.json',index)
    print('verified',verified,flush=True)
    return index
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('out','capture','fpc','rain','probes'):p.add_argument(key,type=Path)
    a=p.parse_args()
    execute(a.out,a.capture,a.fpc,a.rain,a.probes)
