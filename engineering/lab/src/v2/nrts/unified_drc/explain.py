"""Independent arithmetic check for the generated scalar fragment only.

Read the expressions and typed operands from the exchanged SysML files, before
consulting any expected or previously observed verdict. Unknown syntax is an error.
No expression supplied in a model is executed as program code.
"""
from __future__ import annotations
import ast,re,operator
from collections import Counter
from decimal import Decimal,localcontext
from pathlib import Path
from ..kernel import require,digest
from .model import read,LAW,MEASURES
from .audit import gather

# Dimensions are expressed in the units used in this study. A farad multiplied
# by an ohm is a second. Different physical units cannot be ordered directly.
UNITS={'':(0,0,0,0),'mm':(1,0,0,0),'s':(0,1,0,0),'V':(0,0,1,0),'ohm':(0,0,0,1),'F':(0,1,0,-1)}
UNITLESS=UNITS['']
PART=re.compile(r'^\s*part (\w+)\[1\] \{$')
ATTR=re.compile(r'^\s*attribute (\w+) : (\w+) = (-?\d+(?:\.\d+)?)(?: \[(\w+)\])?;(?: // .*)?$')
DEF=re.compile(r'^    constraint def (\w+) \{\n((?:        in \w+ : \w+;\n)+)        ([^{}\n]+)\n    \}',re.M)
ASSERT=re.compile(r'^    assert constraint (\w+) : (\w+) \{ ((?:in \w+ = \w+\.\w+; )+)\}$')
OPS={ast.GtE:operator.ge,ast.LtE:operator.le,ast.Eq:operator.eq}

def library(source):
    defs={}
    for m in DEF.finditer(source):
        key,fields,expr=m.groups()
        params=re.findall(r'in (\w+) : (\w+);',fields)
        require(key not in defs and len(dict(params))==len(params),'explain.template',key)
        tree=ast.parse(expr,mode='eval').body
        require(isinstance(tree,ast.Compare)and len(tree.ops)==1 and type(tree.ops[0]) in OPS,'explain.expression',expr)
        require({x.id for x in ast.walk(tree) if isinstance(x,ast.Name)}==set(dict(params)),'explain.inputs',key)
        defs[key]=(dict(params),expr,tree)
    require(len(defs)==source.count('constraint def ')>0,'explain.definition','unread definition')
    return defs

def attributes(src):
    attrs={};owner=None
    for n,s in enumerate(src.splitlines(),1):
        if s=='    }':owner=None;continue
        if 'part ' in s and (m:=PART.fullmatch(s)):owner=m[1];continue
        if owner is None or (m:=ATTR.fullmatch(s)) is None:continue
        name,kind,value,unit=m.groups()
        unit=unit or ''
        require((unit and MEASURES.get(unit)==kind)or(not unit and kind in ('Integer','Real')),
                'explain.attribute',[owner,name,unit,kind])
        ref=owner+'.'+name
        require(ref not in attrs,'explain.duplicate',ref)
        attrs[ref]=(value,unit,kind,n)
    return attrs

def quantity(node,terms):
    if isinstance(node,ast.Name) and node.id in terms:return terms[node.id]
    if isinstance(node,ast.Constant) and type(node.value)in (int,float):
        return Decimal(str(node.value)),UNITLESS
    require(isinstance(node,ast.BinOp)and type(node.op)in (ast.Mult,ast.Add,ast.Sub),'explain.operator',type(node).__name__)
    left,lu=quantity(node.left,terms);right,ru=quantity(node.right,terms)
    if isinstance(node.op,ast.Mult):return left*right,tuple(i+j for i,j in zip(lu,ru))
    require(lu==ru,'explain.dimension','addition/subtraction')
    return (left+right if isinstance(node.op,ast.Add)else left-right),lu

def applied(src,defs,public):
    attrs=attributes(src);seen=set()
    require(not(set(attrs)&set(public)),'explain.shadow','duplicate public name')
    for n,s in enumerate(src.splitlines(),1):
        if not s.lstrip().startswith('assert '):continue
        m=ASSERT.fullmatch(s)
        require(m,'explain.unsupported',s[:72])
        key,law,assignments=m.groups()
        require(key not in seen and law in defs,'explain.invocation',key)
        seen.add(key)
        expected,expr,tree=defs[law]
        args=re.findall(r'in (\w+) = (\w+\.\w+);',assignments)
        require(len(args)==len(expected) and set(dict(args))==set(expected),'explain.arity',key)
        values={};witnesses=[]
        for name,ref in args:
            v=attrs.get(ref,public.get(ref))
            require(v is not None,'explain.unresolved',[key,ref])
            raw,unit,kind,line=v
            require(kind==expected[name] or (kind=='Integer'and expected[name]=='Real'),'explain.type',[key,ref])
            values[name]=Decimal(raw),UNITS[unit]
            witnesses.append([name,ref,raw,unit,line])
        with localcontext() as ctx:
            ctx.prec=72
            vl,ul=quantity(tree.left,values)
            vr,ur=quantity(tree.comparators[0],values)
            require(ul==ur,'explain.dimension',key)
            decision=OPS[type(tree.ops[0])](vl,vr)
        yield key,law,n,witnesses,decision

def evaluate_set(folder):
    """Check all comparisons independently and attach a browsable source map."""
    files=[];rows=[];tally=Counter();names=set()
    lib=(folder/'models'/LAW.name).read_text('utf8')
    require(lib==LAW.read_text('utf8'),'explain.library','different source')
    defs=library(lib);envelope=attributes(lib)
    for file,ref in sorted(gather(folder).items()):
        path=Path(file)
        source=(folder/'models'/path).read_bytes()
        require(digest(source)==ref['sha256'],'explain.stale',file)
        data=list(applied(source.decode('utf8'),defs,envelope))
        rel=path.with_suffix('.json')
        proof=read(folder/'results'/rel)['verdicts']
        exp=read(folder/'plans'/rel)['expected']
        require(len(data)==len(exp)==len(proof)==ref['assertions'],'explain.scope',file)
        if not data:continue
        index=len(files);files.append([file,ref['package'],ref['sha256']])
        for (key,law,line,args,ok),actual in zip(data,proof):
            name=file+'::'+key
            require(name not in names,'explain.name',name)
            names.add(name)
            require(key==actual['key']and line==actual['line']and law==exp[key]['law']and
                    ok==exp[key]['ok']==actual['ok']==(actual['toolkit']=='satisfied')==(actual['receiver']=='holds')and
                    actual['toolkit']in ('satisfied','violated')and actual['receiver']in ('holds','fails'),
                    'explain.difference',[file,key,line,args,ok,actual['ok']])
            info={k:v for k,v in exp[key].items()if k not in ('domain','ok','law')}
            rows.append([index,key,law,line,args,ok,exp[key]['domain'],info,actual['toolkit'],actual['receiver']])
            tally[law]+=1
    return dict(files=files,rows=rows,laws={k:q[1]for k,q in defs.items()},counts=dict(tally))

def describe_subject(folder,subject):
    """Bounded read-only lookup of one qualified assertion for local callers."""
    require(isinstance(subject,str) and re.fullmatch(r'[A-Za-z]\w{0,55}::[A-Za-z]\w{0,95}',subject),
            'explain.name','expected a package and an assertion')
    pkg,key=subject.split('::')
    items=[ref for ref in gather(folder).values() if ref['package']==pkg]
    require(len(items)==1,'explain.package',pkg)
    ref=items[0];rel=Path(ref['file'])
    from .stage import collect
    checked=collect(folder,[ref])
    require(subject in checked,'explain.assertion',key)
    lib=(folder/'models'/LAW.name).read_text('utf8')
    require(lib==LAW.read_text('utf8'),'explain.library','different source')
    rules=library(lib)
    rows=[t for t in applied((folder/'models'/rel).read_text('utf8'),rules,attributes(lib)) if t[0]==key]
    require(len(rows)==1,'explain.invocation',key)
    name,law,n,args,ok=rows[0]
    receipt=read(folder/'results'/rel.with_suffix('.json'))
    match,=[q for q in receipt['verdicts'] if q['key']==key]
    require(n==match['line'] and ok==match['ok'] and checked[subject]['law']==law,'explain.check',key)
    return dict(subject=subject,model=ref['file'],sourceDigest=ref['sha256'],line=n,rule=law,
        relation=rules[law][1],inputs=[dict(parameter=k,reference=p,value=v,unit=u,
          model=LAW.name if p.startswith('envelope.')else ref['file'],line=at) for k,p,v,u,at in args],
        origin=checked[subject],satisfied=ok,toolkit=match['toolkit'],receiver=match['receiver'],
        writeAllowed=False,releaseAllowed=False)

def report(data):
    return dict(filesWithAssertions=len(data['files']),definitions=len(data['laws']),evaluated=len(data['rows']),
                satisfied=sum(q[5] for q in data['rows']),byRule=data['counts'])
if __name__=='__main__':
    import sys,json
    print(json.dumps(report(evaluate_set(Path(sys.argv[1]))),ensure_ascii=False,indent=2))
