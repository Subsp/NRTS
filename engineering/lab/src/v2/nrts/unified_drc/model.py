"""SysML v2 is the canonical definition and exchange format. No calculated verdict is an input to a numerical rule."""
from __future__ import annotations
import gzip, json, re, math, time, tempfile
from pathlib import Path
from decimal import Decimal
from collections import Counter
from dataclasses import dataclass
from ..kernel import require, digest, packed
from ..native import materialize, _strict, run, verdicts
from ..electronics.evidence import decode, fingerprint, by_unique
from ..electronics.runtime import Runtime

LAW=Path(__file__).with_name('UnifiedRules.sysml')
LABEL=re.compile(r'[A-Za-z][a-zA-Z0-9_]*\Z')
MEASURES={'mm':'LengthValue','s':'TimeValue','V':'ElectricPotentialValue','F':'CapacitanceValue','ohm':'ResistanceValue'}
ASSERTION=re.compile(r'^\s*assert constraint (\w+) : (\w+) \{')
TEMPLATE=re.compile(r'^\s*constraint def (\w+) \{',re.M)
 
def read(p):
    return decode(Path(p).read_bytes())

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    if not isinstance(data,bytes):
        data=(data if isinstance(data,str) else packed(data)+'\n').encode()
    if path.exists():
        require(path.read_bytes()==data,'exchange.exists',path.name)
        return
    with path.open('xb') as f:f.write(data)

def normalized(x):
    require(type(x)in (float,int,Decimal) and math.isfinite(x),'exchange.scalar',str(x)[:40])
    s=format(Decimal(str(x)),'f')
    return s if '.' not in s else s.rstrip('0').rstrip('.') or '0'

def qtext(value):
    require(type(value)is str,'exchange.text','expected a string')
    return json.dumps(value,ensure_ascii=False).replace('\u2028',r'\u2028').replace('\u2029',r'\u2029')

def literal(value,unit=None):
    if unit in MEASURES:return MEASURES[unit],normalized(value)+' ['+unit+']'
    if unit=='Real':return 'Real',normalized(value)
    require(unit is None,'exchange.unit',unit)
    if isinstance(value,str):return 'String',qtext(value)
    if isinstance(value,bool):return 'Boolean','true' if value else 'false'
    if type(value)is int:return 'Integer',str(value)
    if type(value)in (float,Decimal):return 'Real',normalized(value)
    raise ValueError('unsupported attribute')
 
def attribute(name,value,unit=None,note=None):
    require(LABEL.fullmatch(name),'exchange.name',name)
    kind,text=literal(value,unit)
    suffix=(' // '+qtext(note))if note is not None else ''
    return f'        attribute {name} : {kind} = {text};'+suffix

def limits(text=None):
    source=text or LAW.read_text('utf8')
    rows=re.findall(r'^\s*attribute (\w+) : (\w+) = ([-.\d]+)(?: \[(\w+)\])?;',source,re.M)
    out={}
    for key,kind,value,unit in rows:
        require(key not in out and (MEASURES.get(unit)==kind or (not unit and kind in ('Integer','Real'))),
                'exchange.limit',key)
        out[key]={'value':int(value) if kind=='Integer' else float(value),'unit':unit,'kind':kind}
    return out

class Model:
    def __init__(self,name,source,scope):
        require(LABEL.fullmatch(name) and len(name)<=56,'exchange.package',name)
        self.name,self.source,self.scope=name,source,scope
        self.parts=[];self.used=set();self.assertions={};self.expected={}
        self.quantified=False
    def part(self,key,fields,raw=None):
        require(LABEL.fullmatch(key) and key not in self.used,'exchange.part',key)
        self.used.add(key)
        start=len(self.parts)
        self.parts.append(f'    part {key}[1] {{')
        fields=dict(fields)
        for label,item in fields.items():
            value,unit=item if isinstance(item,tuple) else (item,None)
            self.parts.append(attribute(label,value,unit))
            if unit in MEASURES:self.quantified=True
        if raw:
            for text in raw:self.parts.append(text)
        self.parts.append('    }')
        return start
    def check(self,key,law,params,expected,**meta):
        require(LABEL.fullmatch(key) and key not in self.expected and type(expected)is bool and LABEL.fullmatch(law),
            'exchange.assertion',key)
        expr=[]
        for k,ref in params.items():
            require(LABEL.fullmatch(k) and re.fullmatch(r'[a-zA-Z]\w*\.[a-zA-Z]\w*',ref),'exchange.ref',ref)
            expr.append(f'in {k} = {ref};')
        self.assertions[key]=f'    assert constraint {key} : {law} {{ ' + ' '.join(expr) + ' }'
        self.expected[key]=dict(law=law,ok=expected,**meta)
    def emit(self):
        prologue=[f'// Binding {self.source}',f'package {self.name} {{','    private import ScalarValues::*;']
        if self.quantified:prologue+=['    private import ISQ::*;','    private import SI::*;']
        if self.assertions:prologue+=['    private import UnifiedRules::*;']
        text='\n'.join([*prologue,*self.parts,*self.assertions.values(),'}',''])
        require('\x00'not in text,'exchange.text','NUL')
        return text
    def freeze(self,folder,*,sub=''):
        relative=Path(sub)/(self.name+'.sysml')
        text=self.emit()
        write(folder/'models'/relative,text)
        ref=dict(file=relative.as_posix(),package=self.name,scope=self.scope,binding=self.source,
            sha256=digest(text.encode()),assertions=len(self.expected),parts=len(self.used))
        expected=self.expected
        write(folder/'plans'/relative.with_suffix('.json'),dict(ref=ref,expected=expected))
        return ref

def evaluate(rt:Runtime,model_name,src,expected,library,strict=True):
    """Verify every concrete usage; unbound definitions are declarations, never successes."""
    before=time.perf_counter()
    files={model_name+'.sysml':src}
    if expected:files[LAW.name]=library
    checks={}
    for n,line in enumerate(src.splitlines(),1):
        m=ASSERTION.match(line)
        if m:
            key,law=m.groups()
            require(key not in checks and key in expected and expected[key]['law']==law,'exchange.coverage',key)
            checks[key]=(n,law)
    require(set(checks)==set(expected),'exchange.coverage','assertion list')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        materialize(root,files)
        _strict(root,files)
        rt.validate(root,files)
        if not expected:
            return dict(status='definitions',checked=0,passed=0,agreed=0,verdicts=[],seconds=round(time.perf_counter()-before,3))
        verified=verdicts(run(root,files,'verify'),root,files)
        definitions=[x for x in verified['rules'] if x['kind']=='ConstraintDefinition']
        require(len(definitions)==len(set(TEMPLATE.findall(library))) and
                all(x['file']==LAW.name for x in definitions) and
                set(TEMPLATE.findall(library))=={a['name'] for a in definitions},
                'exchange.templates','unrecognised definition')
        used=[x for x in verified['rules'] if x['kind']=='AssertConstraintUsage']
        left=by_unique(used,'name')
        require(len(verified['rules'])==len(used)+len(definitions) and
                set(left)==set(expected),'exchange.toolkit','assertions missing')
        commands=[arg for name in checks for arg in ('-constraint',model_name+'::'+name)]
        require(sum(len(s)+1 for s in commands)<28500,'exchange.os','too many checks for one packet')
        result=rt.run(root,['-json',*commands],files)
        receipt=decode(result.stdout)
        require(result.returncode in (0,1) and result.returncode==receipt.get('exit') and
               receipt.get('checks') and not receipt.get('diagnostics')and not receipt.get('errors'),
               'exchange.receiver','unexpected output')
        right=by_unique(receipt['checks'],'subject')
        require(set(right)=={model_name+'::'+k for k in checks},'exchange.receiver','coverage')
        proof=[]
        for key,(n,law) in checks.items():
            l=left[key]
            rr=right[model_name+'::'+key]
            status=l['status'];other=rr['status']
            require(status in ('satisfied','violated') and other in ('holds','fails'),
                    'exchange.unknown',[key,status,other])
            want=expected[key]['ok']
            agrees=bool((status=='satisfied')==(other=='holds')==want)
            if strict:require(agrees,'exchange.disagreement',[key,law,status,other,want])
            proof.append(dict(key=key,line=n,toolkit=status,receiver=other,agreed=agrees,ok=status=='satisfied'))
        require(result.returncode==int(not all(v['receiver']=='holds' for v in proof)),'exchange.exit','receiver')
        return dict(status='verified',checked=len(proof),passed=sum(t['ok'] for t in proof),
                agreed=sum(t['agreed']for t in proof),verdicts=proof,
                seconds=round(time.perf_counter()-before,3),templates=len(definitions),
                receiverResult=fingerprint([(v['subject'],v['status'])for v in receipt['checks']]),
                toolkitResult=fingerprint([(v['name'],v['status'])for v in used]))

def run_file(folder,ref,rt,*,save=True,strict=True):
    base=Path(folder)
    rel=Path(ref['file'])
    require(not rel.is_absolute()and '..' not in rel.parts and rel.name==ref['package']+'.sysml',
            'exchange.path',rel.name)
    lib=(base/'models'/LAW.name).read_text('utf8')
    src=(base/'models'/rel).read_text('utf8')
    plan=read(base/'plans'/rel.with_suffix('.json'))
    require(lib==LAW.read_text('utf8') and digest(src.encode())==ref['sha256'] and plan['ref']==ref and
            len(plan['expected'])==ref['assertions'],'exchange.stale',ref['package'])
    record=evaluate(rt,ref['package'],src,plan['expected'],lib,strict=strict)
    record.update(model=ref['sha256'],library=digest(lib.encode()),plan=fingerprint(plan),runtime=fingerprint(rt.identity))
    if save:write(base/'results'/rel.with_suffix('.json'),record)
    return record
