"""Round-trip a structural SysML v2 design. Only canonical, type-checked statements
are compiled into physical objects. A second receiver independently resolves every end.
"""
from __future__ import annotations
from pathlib import Path
import tempfile, json, re, hashlib
from decimal import Decimal
from .parts import spec, networks
from .archive import enc,uid
from .input import check,validate,Halt,unique_json,amount
from .knowledge import K,UNITS
from .stackup import summary as stack_summary,DEFAULT
from .parts import ENV,TECH,descriptors,BUS_MODES,behavior

HEADER=['package Circuit {','    private import ScalarValues::*;','    private import ISQ::*;',
        '    private import SI::*;','    port def Contact;']
BINDINGS=K.CircuitBindings
BOARD={f.usageName:(f.jsonKey,f.unitKey)for f in BINDINGS.boardBinding.rows('field')}
TABLE={g.collectionKey:(g.usagePrefix,{f.jsonKey:f.unitKey for f in g.rows('field')}) for g in BINDINGS.rows('table_')}
def scalar(v):
    s=format(Decimal(str(v)),'f')
    return s.rstrip('0').rstrip('.') or '0' if '.' in s else s
ASSERTS={'minimumTrace':TECH.BoardWidthAllowed.expr.replace('widthValue','board.trackWidth').replace('lowerWidth',scalar(ENV.minTrace)+' [mm]'),
         'minimumSpacing':TECH.BoardGapAllowed.expr.replace('currentGap','board.spacing').replace('requiredGap',scalar(ENV.minClearance)+' [mm]'),
         **{'fits'+axis:TECH.BoardSpan.expr.replace('widthMm','board.board'+axis).replace('conductorMm','board.trackWidth').replace('gapMm','board.spacing') for axis in ('Width','Height')}}
def attr(name,typ,value):
    kind={u:k for k,u in UNITS.items()}.get(typ,typ)
    raw=enc(value) if typ=='String' else scalar(value)
    if kind!=typ:raw+=' ['+typ+']'
    return f'        attribute {name} : {kind} = {raw};'
def emit(d,*,legacy=False):
    rows=list(HEADER)
    def part(key,fields):rows.extend(['    part '+key+'[1] {',*fields,'    }'])
    board=[attr(k,t,d[n]if n!='stack' else d.get(n,DEFAULT)) for k,(n,t) in BOARD.items() if not(legacy and n=='stack')]
    if not legacy:
        sch=stack_summary(d)
        board.extend([attr('copperCount','Integer',sch['count']),attr('groundPlanes','Integer',sch['planes']),
                      attr('nominalHeight','mm',sch['nominalMm']),attr('platedHoleType','String',sch['through'])])
        for layer in sch['copper']:
            prefix='foil'+str(layer['position'])
            board.extend([attr(prefix+'EditorId','Integer',layer['layer']),attr(prefix+'Reference','String',layer['plane']),
                          attr(prefix+'Copper','mm',layer['copperMm']),attr(prefix+'DielectricBelow','mm',layer['dielectricBelowMm'])])
    if not legacy:board.append(attr('knowledgeRevision','String',K.id))
    if 'origin'in d:board.append(attr('sourceDigest','String',d['origin']))
    board.extend(attr('note'+str(i+1),'String',s)for i,s in enumerate(d['notes']))
    part('board',board)
    for group,(prefix,fields) in TABLE.items():
        for i,q in enumerate(d[group],1):
            columns=[attr(k.usageName,k.unitKey,q[k.jsonKey])for k in BINDINGS['table_'+group].rows('field')]
            if group=='buses' and not legacy:
                columns.extend([attr('lineCapacitance','F',Decimal(str(q['loadPf']))*Decimal('1e-12')),
                    attr('busFrequency','Hz',q['hertz']),attr('riseCeiling','s',BUS_MODES[q['hertz']].riseLimit)])
            part(prefix+str(i),columns)
    part('nets',[f'        port n_{name} : Contact;' for name in networks(d['parts'])])
    edges=[]
    for p in d['parts']:
        ref=p['ref'];s=spec(p)
        fields=[attr('componentType','String',p['kind']),attr('labelText','String',p['name']),
                attr('nominal','String',p['value']),attr('edgePreference','String',p['edge']),
                attr('packageName','String',s['footprint']),attr('drawingStyle','String',s['symbol']),
                attr('stableKey','String',p.get('occurrence',uid(d['identity']+'/occurrence/'+ref)))]
        if not legacy and 'origin'not in d:
            sx=descriptors(p);model=behavior(p)
            fields.append(attr('definitionKey','String',model.path))
            if model.get('matrixSide'):
                policy=K.MatrixEscape.fanout
                fields.extend([attr('matrixSide','Integer',model.matrixSide),attr('landPitch','mm',model.landPitch),
                  attr('circularLand','mm',model.landDiameter),attr('directRows','Integer',policy.directRows),
                  attr('fanoutOffset','mm',K.MatrixEscape.EscapeOffset(landPitchMm=model.landPitch,spacingRatio=policy.pitchRatio))])
            if sx.get('quantityKey'):
                fields.append(attr(sx.physicalField,UNITS[sx.quantityKey],amount(p['value'],s['symbol'])))
            if s['rating']:
                fields.extend([attr('minimumSupply','V',model.lowSupply),attr('maximumSupply','V',model.highSupply)])
        for i,net in enumerate(p['pins'],1):
            fields.append(attr(f'pinLabel{i}','String',s['names'][i-1]))
            if not legacy and 'origin'not in d:
                fields.append(attr(f'pinRole{i}','String',K.ContactRoles['role_'+s['roles'][i-1]].roleName))
            fields.append(f'        port p{i} : Contact;')
            if net:edges.append(f'    connection wire_{ref}_{i} connect {ref}.p{i} to nets.n_{net};')
            else:fields.append('        attribute intentionallyOpen'+str(i)+' : Boolean = true;')
        part(ref,fields)
    rows.extend(edges)
    for name,expr in ASSERTS.items():rows.append('    assert constraint '+name+' { '+expr+' }')
    return '\n'.join(rows+['}',''])

def parse(src,*,basis=None):
    check(isinstance(src,str) and len(src)<480000,'sysml','设计模型体积超出范围。')
    lines=[s.strip() for s in src.lstrip('\ufeff').splitlines() if s.strip() and not s.strip().startswith('//')]
    blocks={};edges=[];active=None
    for i,s in enumerate(lines,1):
        if m:=re.fullmatch(r'part (\w+)\[1\] \{',s):
            key=m[1];check(key not in blocks and active is None,'sysml','器件或参数组重复。')
            active=blocks[key]={}
        elif s=='}':active=None
        elif m:=re.fullmatch(r'attribute (\w+) : (\w+) = (.*);',s):
            name,t,lit=m.groups()
            check(active is not None and name not in active,'sysml','参数重复或作用域不完整。')
            if t=='String':
                val=unique_json(lit);check(type(val)is str,'sysml','字符串值有误。')
            elif t=='Boolean' and lit=='true':val=True
            else:
                number=lit.split(' ')[0]
                check(re.fullmatch(r'-?\d{1,12}(?:\.\d{1,32})?',number),'sysml','请使用十进制数值。')
                val=float(number) if '.' in number else int(number)
            active[name]=val
        elif m:=re.fullmatch(r'connection wire_(\w+)_(\d+) connect (\w+)\.p(\d+) to nets\.n_(\w+);',s):
            ref,pin,r2,p2,net=m.groups()
            check((ref,pin)==(r2,p2),'sysml','连线标识和起点不一致。');edges.append((ref,int(pin),net))
    try:
        b=blocks.pop('board');blocks.pop('nets')
        legacy='knowledgeRevision' not in b
        check(legacy or b['knowledgeRevision']==K.id,'knowledgeVersion','模型引用的知识版本不同，请显式重新绑定。')
        d={n:(DEFAULT if legacy and n=='stack'else b[k]) for k,(n,t) in BOARD.items()}
        d['notes']=[v for k,v in b.items() if k.startswith('note')]
        if 'sourceDigest'in b:d['origin']=b['sourceDigest']
        for group,(prefix,fields)in TABLE.items():
            d[group]=[]
            for key in list(blocks):
                if re.fullmatch(prefix+r'\d+',key):
                    vals=blocks.pop(key);d[group].append({f.jsonKey:vals[f.usageName] for f in BINDINGS['table_'+group].rows('field')})
        parts={}
        for ref,m in blocks.items():
            labels=[v for k,v in m.items()if k.startswith('pinLabel')]
            p=parts[ref]=dict(ref=ref,kind=m['componentType'],name=m['labelText'],value=m['nominal'],
                 edge=m['edgePreference'],pins=['']*len(labels))
            if 'origin'in d:
                p.update(source=dict(labels=labels,footprint=m['packageName'],symbol=m['drawingStyle']),occurrence=m['stableKey'])
        for ref,i,net in edges:
            pins=parts[ref]['pins']
            check(1<=i<=len(pins) and not pins[i-1],'sysml',ref+' 脚号重复或超界。')
            pins[i-1]=net
        d['parts']=list(parts.values())
        if 'origin'in d:
            check(basis and all(d[k]==basis[k]for k in ('identity','origin','parts','width','height','mounts','keepouts')),'basis','原件签名或拓扑未核对。')
        validate(d,original='origin'in d)
    except (KeyError,TypeError,IndexError) as e:raise Halt('sysml','缺少模型字段或引用了未声明的端点。') from e
    # Reject all unsupported syntax, loose endpoints and silently ignored assertions.
    expected=[s.strip()for s in emit(d,legacy=legacy).splitlines()if s.strip()]
    if lines!=expected:
        i=next((i for i,(x,y)in enumerate(zip(lines,expected))if x!=y),min(len(lines),len(expected)))
        raise Halt('sysml','出现未识别的语句或模型次序、类型、端口与器件库不符。',[dict(line=i+1,expected=(expected+[''])[i][:150])])
    return d

def validate_native(src,d,rt=None):
    from nrts.native import _strict,materialize,verdicts,run
    from nrts.electronics.runtime import Runtime
    from nrts.kernel import digest
    rt=rt or Runtime();K.confirm(rt);files={'Circuit.sysml':src}
    with tempfile.TemporaryDirectory() as t:
        folder=Path(t)
        materialize(folder,files);_strict(folder,files);rt.validate(folder,files)
        left=verdicts(run(folder,files,'verify'),folder,files)
        check({r['name'] for r in left['rules']}==set(ASSERTS) and left['satisfied']==len(ASSERTS),
              'designCheck','设计尺寸断言未通过。')
        flags=[x for name in ASSERTS for x in ('-constraint','Circuit::'+name)]
        ev=json.loads(rt.run(folder,['-json',*flags],files).stdout)
        check(ev.get('status')=='holds' and len(ev['checks'])==len(ASSERTS) and not ev.get('diagnostics'),
              'receiver','接收端设计断言未通过。')
        proc=rt.run(folder,['-convert','api-json','-o','circuit.json'],files)
        check(proc.returncode==0,'receiver','接收端无法转换设计对象。')
        raw=(folder/'circuit.json').read_bytes()
    graph=json.loads(raw)
    idx={x['@id']:x for x in graph}
    check(len(idx)==len(graph),'receiver','模型对象身份不唯一。')
    def resolve(r):return idx[r['@id']]
    actual={};bindings=[]
    for rec in graph:
        if rec['@type']!='ConnectionUsage':continue
        ends=[rec['sourceFeature'],*rec['targetFeature']]
        check(rec['relatedFeature']==ends and len(ends)==len(rec['connectorEnd'])==2,'receiver','连线端点不匹配。')
        paths=[]
        for end in ends:
            chain=[resolve(r)for r in resolve(end)['chainingFeature']]
            check(len(chain)==2 and chain[0]['@type']=='PartUsage' and chain[1]['@type']=='PortUsage'
                and chain[1]['owner']['@id']==chain[0]['@id'] and chain[0]['owner']==rec['owner'],'receiver','端口归属不匹配。')
            paths.append([q['declaredName']for q in chain])
        (ref,pin),(owner,net)=paths
        check(owner=='nets' and net.startswith('n_') and pin.startswith('p') and rec['declaredName']=='wire_'+ref+'_'+pin[1:],
              'receiver','连线名称与接收结果不一致。')
        key=ref+'.'+pin[1:]
        check(key not in actual,'receiver','接收端存在重复连线。')
        actual[key]=net[2:]
        bindings.append(dict(pin=key,net=net[2:],line=rec['sysx:sourceLine'],path=rec['qualifiedName'],id=rec['@id']))
    expect={q:n for n,v in networks(d['parts']).items()for q in v}
    check(actual==expect,'receiver','接收端图转换未覆盖全部网络。')
    return dict(format='nrts.circuit.receiver.v1',modelHash=digest(src.encode()),graphHash=digest(raw),
        records=len(graph),assertions=left['rules'],receiverChecks=ev['checks'],bindings=bindings,
        tools=rt.identity,projectId=None,branchId=None,commitId=None,mode='read-only',allowWrite=False)
