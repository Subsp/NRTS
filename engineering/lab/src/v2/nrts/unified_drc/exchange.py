"""Lossless projection of editor rule definitions, selectors, and native findings into SysML v2."""
from __future__ import annotations
import json, re, math
from collections import Counter,defaultdict
from pathlib import Path
from ..kernel import digest,packed,require
from ..electronics.evidence import fingerprint,decode
from ..electronics.document_audit import SCRIPT
from .acquire import DETAIL,READY
from .model import Model,attribute,read,write,qtext,normalized

PART=re.compile(r'^    part (data\d+)\[1\] \{')
FIELD=re.compile(r'^        attribute \w+ : (Real|Integer|Boolean|String) = (.*?); // ("(?:[^"\\]|\\.)*")$')
MAX_FIELDS=1900

def typed_fields(value,trail=()):
    if isinstance(value,dict) and value:
        for k,v in value.items():
            yield from typed_fields(v,trail+(k,))
    elif isinstance(value,list) and value:
        for i,v in enumerate(value):
            yield from typed_fields(v,trail+(i,))
    else:
        empty='null' if value is None else ('array' if isinstance(value,list) else ('map' if isinstance(value,dict) else 'scalar'))
        yield trail,value if empty=='scalar' else '',empty

def recover(text):
    """Read values from typed attributes, not the generator or a JSON shadow. Path metadata preserves empty nodes."""
    items=[];cur=None
    for line in text.splitlines():
        m=PART.match(line)
        if m:
            cur={};items.append(cur);continue
        if cur is None:continue
        if line=='    }':cur=None;continue
        m=FIELD.fullmatch(line)
        require(m,'exchange.roundtrip',line[:80])
        kind,raw,label=m.groups()
        mode,path=decode(json.loads(label))
        val={'String':json.loads,'Integer':int,'Boolean':json.loads,'Real':float}[kind](raw)
        if mode!='scalar':val={'null':None,'array':[],'map':{}}[mode]
        el=cur
        for offset,k in enumerate(path):
            last=offset==len(path)-1
            if isinstance(el,list):
                require(type(k)is int and 0<=k<=len(el),'exchange.path','unordered array')
                if k==len(el):el.append(None)
            else:require(type(k)is str,'exchange.path','not an object')
            if last:
                require((isinstance(el,list) and el[k]is None)or (isinstance(el,dict) and k not in el),
                    'exchange.path','duplicate')
                el[k]=val
            else:
                if (isinstance(el,list) and el[k]is None)or (isinstance(el,dict) and k not in el):
                    el[k]=[] if type(path[offset+1])is int else {}
                el=el[k]
    return items

def attr_name(path,idx):
    # Prefixes keep native identifiers distinct from SysML keywords. Full keys remain in the typed source.
    def tag(q):
        if type(q)is int:return 'I'+str(q)
        n=re.sub('[^A-Za-z0-9_]','',q)
        return n[:1].upper()+n[1:16]
    return 'v'+''.join(tag(z)for z in path if z not in ('value','ruleContext'))[:64]+'F'+str(idx)

def raw_part(m,number,fields):
    key=f'data{number:05d}'
    names={}
    typed=[]
    for j,(p,val,mode) in enumerate(fields):
        a=attr_name(p,j)
        names[p]=key+'.'+a
        typed.append(attribute(a,val,None,packed([mode,p])))
    m.part(key,{},typed)
    return names

def chunks(records):
    group=[];size=0
    for i,row in enumerate(records):
        fields=list(typed_fields(row))
        if group and (len(group)>=260 or size+len(fields)>MAX_FIELDS):
            yield group;group=[];size=0
        group.append((i,row,fields));size+=len(fields)
    if group:yield group

def classification(item,pcb):
    if pcb:
        return (item['errorType'],item.get('ruleName',''),'violation')
    return ('Schematic',item['rule'],item['type'])

def integrity(raw,meta,target):
    doc=raw['doc'];receipt=raw['receipt'];pcb=raw['kind']=='layouts'
    load=raw.get('loading')
    operations=['open','invoke','invoke','invoke','session']
    if load:
        require(load['script']==digest(READY.read_bytes())and load['ready']['state']=='ready'and
                len(meta['documentSet']['active']['pages'])>=100,'exchange.ready',raw['id'])
        operations.insert(1,'invoke')
    require(raw['kind'] in ('layouts','schematics') and raw['id']==target['id'] and
      raw['before']==raw['after'] and not raw['changes'] and len(raw['calls'])==len(operations) and
      [x['op'] for x in raw['calls']]==operations and all(x['ok'] for x in raw['calls']),
      'exchange.readback',raw['id'])
    require(receipt['uuid']==doc['uuid']==raw['active']['active']==target['uuid'] and
            doc in meta['roster'][raw['kind']] and target['hash']==fingerprint(raw) and
            type(receipt['count'])is int and receipt['count']==target['count']==len(receipt['items']),
            'exchange.binding',raw['id'])
    if pcb:
        require(receipt['failedItems']==0 and receipt['state']==('failed' if receipt['count'] else 'passed') and
                receipt['checkedAt']>0 and doc['uuid']in meta['boards'],'exchange.incomplete',raw['id'])
        board=meta['boards'][doc['uuid']]
        require(board['hash']==meta['after'][board['file']]==meta['before'][board['file']],
                'exchange.board',raw['id'])
        seen=set()
        for q in receipt['items']:
            require(q['globalIndex'] not in seen and bool(q['errorType']) and isinstance(q['layerIds'],list),
                    'exchange.row',raw['id'])
            seen.add(q['globalIndex'])
            require(('minDistance'in q)==('clearance'in q) and all(type(q[k])in (int,float) and math.isfinite(q[k])
                    for k in ('minDistance','clearance')if k in q),'exchange.unit',q['globalIndex'])
    else:
        require(raw['active']['pages']==len(doc['roster']) and all(t.get('rule') and t.get('type')
                and isinstance(t.get('primitives',[]),list)for t in receipt['items']),
                'exchange.sheet',raw['id'])

def validate_case(folder,entry):
    meta=read(folder/'manifest.json')
    require(meta['source']==entry['name'] and meta['sample']==entry['sample'] and
            meta['sourceAfter']==entry['sha256']==meta['originalHash'] and
            meta['scripts']=={p.name:digest(p.read_bytes())for p in (SCRIPT,DETAIL)} and
            all(v['ok']for v in meta['commands']),'exchange.input',folder.name)
    active=meta['documentSet']['active'];r=meta['roster']
    require(r['state']=='ready' and sorted(q['uuid']for q in r['layouts'])==active['pcbs']==sorted(meta['boards'])and
            sorted(k for a in r['schematics'] for k in a['roster'])==active['pages'] and
            len(active['pcbs'])==entry['layouts'] and len(active['pages'])==entry['sheets'],
            'exchange.roster',folder.name)
    expected=sorted(z['uuid'] for k in ('layouts','schematics') for z in r[k])
    require(len(expected)==len(set(expected)) and sorted(x['uuid']for x in meta['documents'])==expected,
            'exchange.documents',folder.name)
    docs=[]
    for rec in meta['documents']:
        require(re.fullmatch(r'(pcb|sch)-\d{2,3}',rec['id']),'exchange.id','incorrect slug')
        data=read(folder/(rec['id']+'.json'))
        integrity(data,meta,rec)
        docs.append(data)
    return meta,docs

def binding(src,doc,scope):
    return fingerprint(dict(source=src,document=doc,scope=scope))

def add_meta(m,meta,uid,role):
    m.part('origin',dict(sourceArchive=meta['source'],sourceDigest=meta['originalHash'],documentId=uid,
                   recordKind=role,bindingDigest=m.source))

def issue_measures(q):
    if q.get('errorType')in ('Safe Spacing','Other Spacing') and 'minDistance'in q and q.get('clearance',0)>0:
        return 'nativeDistance'
    if q.get('errorType')in ('Safe Spacing','Other Spacing') and q.get('clearance')==0:
        return 'nativeContact'
    return 'nativeFinding'

def translate(meta,raw,folder,section):
    pcb=raw['kind']=='layouts';doc=raw['doc'];uid=doc['uuid']
    prefix='P%02d'%meta['sample']+('B' if pcb else 'S')+raw['id'][-2:]
    category='pcb' if pcb else 'schematic'
    r=raw['receipt'];items=r['items']
    board=meta['boards'][uid] if pcb else None
    rules=board['definitions'] if pcb else []
    name=doc.get('name') or ('原理图 '+raw['id'][-2:])
    refs=[];groups=Counter(classification(q,pcb) for q in items);group_ids={k:f'group{i:03}'for i,k in enumerate(sorted(groups),1)}
    typed=Counter(issue_measures(x)for x in items)
    index=dict(id=prefix,document=uid,name=name,kind=category,count=len(items),types=dict(typed),
        definitions=sum(z['type']=='RULE' for z in rules),selectors=sum(z['type']!='RULE' for z in rules),
        pages=len(doc.get('roster',[])),groups=[],ranges=[],records=0,catalog=[],selection=raw['active'])
    src=binding(meta['originalHash'],uid,fingerprint(raw))
    summary=Model(prefix+'Index',src,category+'-index')
    add_meta(summary,meta,uid,'CheckRun')
    summary.part('execution',dict(returnedRows=len(items),totalRows=r['count'],nativeVersion=meta['editor'],
                           **(dict(failedRules=r['failedItems'],runStatus=r['state'],checkTime=r['checkedAt']) if pcb else
                              {f'page{i:03d}':value for i,value in enumerate(doc['roster'])})))
    summary.check('completeResult','ExactCount',dict(observed='execution.returnedRows',expected='execution.totalRows'),True,domain='coverage')
    if pcb:
        summary.check('noFailedExecution','NoFinding',dict(reported='execution.failedRules'),True,domain='coverage')
    summary.check('cleanDocument','NoFinding',dict(reported='execution.returnedRows'),not items,domain='nativeTotal')
    for g,count in sorted(groups.items()):
        key=group_ids[g]
        info=dict(category=g[0],nativeRule=g[1],severity=g[2],occurrences=count)
        summary.part(key,info)
        summary.check(key+'Clear','NoFinding',dict(reported=key+'.occurrences'),count==0,domain='nativeGroup',**info)
        index['groups'].append(dict(id=key,**info))
    refs.append(summary.freeze(folder,sub=section))
    for label,records,suffix in [('Rule',rules,'R'),('Finding',items,'F')]:
        for batch,chunk in enumerate(chunks(records),1):
            packet=prefix+suffix+f'{batch:04d}'
            model=Model(packet,binding(src,uid,fingerprint([a[1] for a in chunk])),label.lower())
            add_meta(model,meta,uid,label)
            for i,q,fields in chunk:
                names=raw_part(model,i,fields)
                if label=='Rule':
                    index['catalog'].append(dict(row=i,key=q['key'],line=q['line'],file=packet,type=q['type']))
                elif issue_measures(q)=='nativeDistance':
                    # No conversion of uncalibrated board units. Both numbers use the same native scale.
                    model.check(f'space{i:05d}','NativeDistance',
                          dict(observed=names['minDistance',],minimum=names['clearance',]),
                          q['minDistance']>=q['clearance'],domain='distance',row=i,group=group_ids[classification(q,pcb)])
            block=[a[1]for a in chunk]
            text=model.emit()
            reconstructed=recover(text)
            require(fingerprint(reconstructed)==fingerprint(block),'exchange.loss',packet)
            ref=model.freeze(folder,sub=section)
            refs.append(ref)
            index['ranges'].append(dict(kind=label,first=chunk[0][0],last=chunk[-1][0],file=packet,rows=len(chunk),
                                        roundtrip=fingerprint(reconstructed)))
            index['records']+=len(chunk)
    index['models']=len(refs)
    return index,refs

def project(folder,entry,out):
    meta,docs=validate_case(folder,entry)
    serial=entry['sample'];section='native/case-%02d'%serial
    refs=[];documents=[]
    for raw in docs:
        doc,units=translate(meta,raw,out,section)
        documents.append(doc);refs+=units
    status=dict(sample=serial,name=entry['name'],source=entry['sha256'],binding=fingerprint(meta),
       scope='active' if meta['projection'] else 'all-active',documents=documents,models=refs,
       warnings=dict(Counter(q['type'] for r in docs if r['kind']=='schematics' for q in r['receipt']['items'])),
       boardKinds=dict(Counter(q['errorType'] for r in docs if r['kind']=='layouts' for q in r['receipt']['items'])))
    write(out/'indices'/('case-%02d.json'%serial),status)
    return status
