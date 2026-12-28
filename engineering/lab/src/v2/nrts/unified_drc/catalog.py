"""Typed auxiliary rules and independent geometric audit, with cross-links to the imported SysML.
A failed check is not a tool error. Unresolvable facts remain externally judged and are counted.
"""
from __future__ import annotations
from collections import Counter,defaultdict
import json,sys,math,argparse
from pathlib import Path
from ..kernel import require,digest
from ..electronics.runtime import Runtime
from ..electronics.study import utc
from ..electronics.evidence import fingerprint
from .exchange import recover,typed_fields,raw_part,classification,validate_case
from .model import Model,read,write
from .physical import mm
from .batch import init,check_all
from .metrology import measures,extract

def restored(out,section,document,kind):
    items=[]
    for chunk in document['ranges']:
        if chunk['kind']!=kind:continue
        p=out/'models'/section/(chunk['file']+'.sysml')
        content=recover(p.read_text('utf8'))
        require(fingerprint(content)==chunk['roundtrip'] and len(items)==chunk['first'] and
             len(content)==chunk['rows'],'catalog.scope',p.name)
        items.extend(content)
    return items

def sheet_settings(path):
    uid=None;active=False;state={}
    for ln,z in enumerate(path.read_bytes().splitlines(),1):
        if not z:continue
        h,b=z.split(b'||',1);d=json.loads(h.lstrip(b'\xef\xbb\xbf'))
        if d['type']=='DOCHEAD':
            obj=json.loads(b.removesuffix(b'|'));active=obj['docType']=='SCH'
            if active:uid=obj['uuid']
        if active and d['type']in ('RULE','RULE_SELECTOR','RULE_GROUP'):
            key=d['id']
            if d.get('delete')or b in (b'',b'|'):state.pop(key,None)
            else:state[key]=dict(line=ln,key=key,type=d['type'],value=json.loads(b.removesuffix(b'|')))
    return uid,list(state.values())

def as_config(out,section,doc,kv,file_digest):
    name=doc['id']+'SheetSettings'
    m=Model(name,file_digest,'sheet-configuration')
    m.part('origin',dict(sourceDigest=file_digest,schematicId=doc['document']))
    for n,t in enumerate(kv):raw_part(m,n,list(typed_fields(t)))
    require(fingerprint(recover(m.emit()))==fingerprint(kv),'catalog.sheet',name)
    return m.freeze(out,sub=section)

def indexed_rules(source):
    resolved={}
    for c in source:
        if c['type']!='RULE':continue
        typ,fam,k=json.loads(c['key'])
        require(typ=='RULE' and (fam,k)not in resolved,'catalog.index',k)
        resolved[fam,k]=c
    return resolved

def specific(rows,rules,raw):
    digs=[];unresolved=Counter()
    for i,q in enumerate(rows):
        typ=q['errorType'];label=q.get('ruleName','')
        if typ=='Differential Pair Error'and q.get('clearance',0)>0:
            info=rules.get(('DIFFER_ENTAIL',label))
            if not info:unresolved[typ]+=1;continue
            matrix=info['value']['ruleContext']['spacing']
            choices=[r for r in matrix['content']if len(matrix['content'])==1 or r.get('layerId')in q['layerIds']]
            if not matrix['isOpen']or len(choices)!=1:unresolved[typ]+=1;continue
            m=choices[0]['spacMin']
            if abs(q['clearance']*10-m)>1e-6:unresolved[typ]+=1;continue
            digs.append(dict(index=i,record=q['globalIndex'],feature='differentialGap',sourceLine=info['line'],
                  rule=label,lower=m,observed=q['minDistance']*10,objectId=q['obj1'],secondId=q['obj2']))
        if typ=='Track Error':
            info=rules.get(('TRACK',label));trace=raw['LINE'].get(q.get('obj1'))
            if not info or not trace:unresolved[typ]+=1;continue
            tracks=info['value']['ruleContext']['track']
            choices=[r for r in tracks['content']if len(tracks['content'])==1 or r['layerId']==trace['layerId']]
            if not tracks['isOpen']or len(choices)!=1:unresolved[typ]+=1;continue
            m=choices[0]
            digs.append(dict(index=i,record=q['globalIndex'],feature='lineWidth',sourceLine=info['line'],rule=label,
                lower=m['stroMin'],upper=m['stroMax'],observed=trace['width'],objectId=q['obj1']))
        if typ=='Via Size':
            info=rules.get(('RADIUS',label));via=raw['VIA'].get(q.get('obj1'))
            if not info or not via:unresolved[typ]+=1;continue
            m=info['value']['ruleContext']
            for k,lo,hi in [('viaDiameter','minRadius','maxRadius'),('holeDiameter','minInner','maxInner')]:
                digs.append(dict(index=i,record=q['globalIndex'],feature=k,sourceLine=info['line'],rule=label,
                    lower=m[lo]*2,upper=m[hi]*2,observed=via[k],objectId=q['obj1']))
    return digs,dict(unresolved)

def project_dimensions(digs,scope,out,section,prefix):
    refs=[]
    for ix in range(0,len(digs),115):
        chunk=digs[ix:ix+115]
        m=Model(prefix+'Selected%04d'%(ix//115),fingerprint([scope,chunk]),'selected-law')
        ids={}
        for j,r in enumerate(chunk,ix):
            k='tested%05d'%j;v=r['observed']
            spec=(r['feature'],r['rule'],r['lower'],r.get('upper'))
            if spec not in ids:
                rule='limit%03d'%len(ids);ids[spec]=rule
                fields=dict(nativeRule=r['rule'],measuredFeature=r['feature'],nativeLine=r['sourceLine'],minValue=mm(r['lower']))
                if 'upper'in r:fields['maxValue']=mm(r['upper'])
                m.part(rule,fields)
            rule=ids[spec]
            m.part(k,dict(rowId=r['record'],identifierA=r['objectId'],identifierB=r.get('secondId',''),actualSize=mm(v)))
            m.check(k+'Min','Clearance',dict(observed=k+'.actualSize',minimum=rule+'.minValue'),v>=r['lower'],
                 domain='selected-law',feature=r['feature'],row=r['index'])
            if 'upper'in r:
                m.check(k+'Max','Clearance',dict(observed=rule+'.maxValue',minimum=k+'.actualSize'),v<=r['upper'],
                 domain='selected-law',feature=r['feature'],row=r['index'])
        refs.append(m.freeze(out,sub=section))
    return refs

def project_pairs(records,scope,out,section,prefix):
    refs=[]
    for i in range(0,len(records),185):
        chunk=records[i:i+185]
        m=Model(prefix+'Geometry%04d'%(i//185),fingerprint([scope,chunk]),'reported-pair')
        rules={}
        for j,r in enumerate(chunk,i):
            k='pair%05d'%j
            group=(r['family'],r['rule'],r['minimum'])
            if group not in rules:
                name='ruleRef%03d'%len(rules);rules[group]=name
                m.part(name,dict(nativeRule=group[1],categoryName=group[0],requiredDistance=mm(group[2])))
            a,b=r['objects']
            m.part(k,dict(nativeRecord=r['record'],objectA=a[1],objectB=b[1],objectTypes=r['kind'],
                  independentGap=mm(r['observed']),reportedGap=mm(r['native'])))
            m.check(k+'Clear','Clearance',dict(observed=k+'.independentGap',minimum=rules[group]+'.requiredDistance'),
                     r['ok'],domain='reported-pair',row=r['index'])
        refs.append(m.freeze(out,sub=section))
    return refs

def collect(out,paths):
    """paths maps content digests to trusted local import copies, used solely in this generation step."""
    import shapely
    entries=read(out/'data/native/inventory.json')
    refs=[];docs=[];configs=[];allrows=Counter()
    for entry in entries:
        n=entry['sample'];case=f'case-{n:02}';folder=out/'data/native'/case;section='native/'+case
        meta,receipts=validate_case(folder,entry)
        old=read(out/'indices'/(case+'.json'))
        require(fingerprint(meta)==old['binding'],'catalog.capture',case)
        by_uid={d['document']:d for d in old['documents']}
        target='metrology/'+case
        seen=set()
        def lookup(key):
            p=Path(paths[key])
            require(p.suffix in ('.epcb2','.ecfg')and digest(p.read_bytes())==key,'catalog.fingerprint',key[:8])
            return p
        for path,h in meta['after'].items():
            if not path.endswith('.ecfg'):continue
            uid,entries_cfg=sheet_settings(lookup(h))
            if uid not in by_uid or not entries_cfg:continue
            require(uid not in seen,'catalog.config',uid);seen.add(uid)
            conf=as_config(out,target,by_uid[uid],entries_cfg,h)
            refs.append(conf)
            configs.append(dict(sample=n,id=by_uid[uid]['id'],uid=uid,sha256=h,definitions=entries_cfg,model=conf['file']))
        for raw in receipts:
            if raw['kind']!='layouts':continue
            uid=raw['doc']['uuid']
            doc=by_uid[uid];did=doc['id']
            board=meta['boards'][uid];file=lookup(board['hash'])
            items=restored(out,section,doc,'Finding')
            source=restored(out,section,doc,'Rule')
            require(fingerprint(items)==fingerprint(raw['receipt']['items'])and
               fingerprint(source)==fingerprint(board['definitions']),'catalog.loss',did)
            binding=fingerprint([board['hash'],source,items])
            raw_hits=[];unresolved={};specifics=[];missing={}
            if any(q.get('errorType')in ('Track Error','Via Size','Differential Pair Error')for q in items):
                _,d,fp=extract(file)
                specifics,unresolved=specific(items,indexed_rules(source),d)
            if any('clearance'in q for q in items):
                actual,raw_hits,missing=measures(file,items)
                require(uid==actual,'catalog.board',did)
            thresholded=[x for x in raw_hits if x['minimum']>0]
            good=[q for q in thresholded if q['delta']<=.005]
            failures=[q for q in thresholded if not q['ok']]
            refs.extend(project_pairs(thresholded,binding,out,target,did))
            refs.extend(project_dimensions(specifics,binding,out,target,did))
            counts=dict(reported=len(items),numeric=sum('minDistance'in x and x.get('clearance',0)>0 for x in items),
              measured=len(thresholded),near=len(good),below=len(failures),disagree=len(thresholded)-len(failures),
              unresolved=sum(missing.values()),geometryContact=sum(x['minimum']==0 for x in raw_hits),
              dimensionRows=len({q['index']for q in specifics}),dimensions=len(specifics))
            labels=Counter(row['feature']for row in specifics)
            info=dict(sample=n,id=did,name=doc['name'],archive=board['hash'],scope=binding,counts=counts,
                specific=dict(labels),unsupported=unresolved,missing=missing)
            docs.append(info);allrows.update(counts)
            write(out/'data/metrology'/(did+'.json'),dict(binding=binding,sizes=specifics,geometry=raw_hits))
            if len(items)>100:print(utc(),did,counts['measured'],counts['near'],counts['disagree'],flush=True)
    return dict(records=docs,counts=dict(allrows),sheetRules=configs,models=refs,engine=dict(shapely=shapely.__version__,
                  geos=shapely.geos_version_string,chordErrorMil=.002,reportingToleranceMil=.005))

def execute(out,paths):
    rt=Runtime();init(out,rt)
    note=out/'data/metrology/input.json'
    if note.is_file():result=read(note)
    else:
        result=collect(out,paths)
        write(note,result)
    print(utc(),'computed',result['counts'],'models',len(result['models']),flush=True)
    proofs=check_all(out,result['models'],rt,resume=True)
    result.update(verification=proofs)
    write(out/'indices/metrology.json',result)
    print(utc(),'verified',proofs,flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('out',type=Path);a.add_argument('mapping',type=Path)
    inputs=a.parse_args()
    execute(inputs.out,read(inputs.mapping))
