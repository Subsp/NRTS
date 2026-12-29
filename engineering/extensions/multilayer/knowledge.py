"""Interpreter for the executable, closed SysML v2 library profile.

No Python or executable fragments in model files. Scalars, nested usages, named
Boolean constraints and side-effect-free scalar calculations. The native pair
also checks the original texts in the NRTS runtime. All model reads fail closed.
"""
from __future__ import annotations
import ast,hashlib,json,math,operator,os,re,threading
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType

BUILTIN=Path(__file__).with_name('knowledge')
# Canonical physical quantities at the NRTS execution boundary.
UNITS={'LengthValue':'mm','ResistanceValue':'ohm','CapacitanceValue':'F',
       'ElectricPotentialValue':'V','TimeValue':'s','FrequencyValue':'Hz',
       'ElectricCurrentValue':'A','InductanceValue':'H','PowerValue':'W'}
IDENT=r'[a-zA-Z][a-zA-Z_0-9]*'
HEADER=('private import ScalarValues::*;','private import ISQ::*;','private import SI::*;')
def ensure(ok,what):
    if not ok:raise ValueError('工程知识模型不完整或不受支持。'+str(what))
def scalar(t,lit):
    if t=='String':
        val=json.loads(lit)
        ensure(type(val)is str and len(val)<=8192,'String')
        return val
    if t=='Boolean':
        ensure(lit in ('true','false'),'Boolean')
        return lit=='true'
    if t in UNITS:
        suffix=' ['+UNITS[t]+']'
        ensure(lit.endswith(suffix),t+' '+suffix)
        lit=lit[:-len(suffix)]
    else:ensure(t in ('Real','Integer'),t)
    ensure(len(lit)<80 and re.fullmatch(r'-?(?:0|[1-9]\d*)(?:\.\d+)?',lit),lit)
    if t=='Integer':return int(lit)
    value=float(Decimal(lit))
    ensure(math.isfinite(value),t)
    return value

class Record:
    __slots__=('data','path','types','line','ports','connections')
    def __init__(self,path,line):
        self.path=path;self.data={};self.types={};self.line=line;self.ports={};self.connections={}
    def __getitem__(self,key):
        if key not in self.data:raise ValueError('知识字段缺失 '+self.path+'.'+key)
        return self.data[key]
    def __getattr__(self,key):
        if key.startswith('_'):raise AttributeError(key)
        return self[key]
    def get(self,key,default=None):return self.data.get(key,default)
    def rows(self,prefix=''):
        return [v for k,v in self.data.items()if k.startswith(prefix) and isinstance(v,Record)]
    def freeze(self):
        for r in self.rows():r.freeze()
        self.ports=MappingProxyType(self.ports)
        self.connections=MappingProxyType(self.connections)
        self.types=MappingProxyType(self.types);self.data=MappingProxyType(self.data)
    def add(self,key,v,kind,loc):
        ensure(key not in self.data and key not in self.ports and key not in self.connections and key not in Record.__dict__,loc+' · '+key)
        self.data[key]=v;self.types[key]=kind

OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,
     ast.Eq:operator.eq,ast.NotEq:operator.ne,ast.Lt:operator.lt,ast.LtE:operator.le,
     ast.Gt:operator.gt,ast.GtE:operator.ge}
def compile_expr(n,args):
    if isinstance(n,ast.Constant) and type(n.value) in (float,int,bool):
        check=n.value;ensure(math.isfinite(check),'常数')
        return lambda v:check
    if isinstance(n,ast.Name):
        if n.id in ('true','false'):return lambda v:n.id=='true'
        ensure(n.id in args,'未知参数 '+n.id)
        return lambda v:v[n.id]
    if isinstance(n,ast.UnaryOp)and type(n.op)in (ast.Not,ast.USub):
        op=operator.not_ if isinstance(n.op,ast.Not) else operator.neg
        operand=compile_expr(n.operand,args)
        return lambda v:op(operand(v))
    if isinstance(n,ast.BoolOp)and type(n.op)in (ast.And,ast.Or):
        fn=all if isinstance(n.op,ast.And)else any
        parts=[compile_expr(i,args)for i in n.values]
        return lambda v:fn(p(v)for p in parts)
    if isinstance(n,ast.Compare)and len(n.ops)==1:
        op,left,right=type(n.ops[0]),n.left,n.comparators[0]
    elif isinstance(n,ast.BinOp):op,left,right=type(n.op),n.left,n.right
    else:raise ValueError('只支持无副作用的标量表达式。')
    ensure(op in OPS,'运算符')
    fn=OPS[op];a=compile_expr(left,args);b=compile_expr(right,args)
    return lambda v:fn(a(v),b(v))
class Formula:
    def __init__(self,kind,name,params,expr,ret,loc):
        self.kind=kind;self.name=name;self.params=params;self.expr=expr;self.loc=loc
        ensure((kind=='calc')==(ret is not None)and len(params)>0 and len(expr)<1200,loc)
        self.ret=ret or 'Boolean'
        tree=ast.parse(expr,mode='eval')
        ensure(sum(1 for _ in ast.walk(tree))<180,loc)
        self.fn=compile_expr(tree.body,params)
    def bind(self,**refs):
        ensure(self.params.keys()==refs.keys() and all(re.fullmatch(r'(?:[A-Za-z][A-Za-z0-9_]*\.)?[A-Za-z][A-Za-z0-9_]*',q) for q in refs.values()),self.loc+' 绑定')
        return re.sub(r'\b[a-zA-Z][a-zA-Z_0-9]*\b',lambda m:refs.get(m[0],m[0]),self.expr)
    def __call__(self,**kw):
        ensure(kw.keys()==self.params.keys(),self.name+' 参数不匹配')
        for k,t in self.params.items():
            v=kw[k]
            ensure(typed(v,t),self.name+'.'+k)
        y=self.fn(kw)
        ensure(typed(y,self.ret),self.name+' 返回类型')
        return y

def typed(v,decl):
    if decl=='Boolean':return type(v)is bool
    if decl=='Integer':return type(v)is int
    return type(v)in (int,float)and math.isfinite(v)

def parse_model(text,name):
    lines=[(i,line.strip()) for i,line in enumerate(text.splitlines(),1)
             if line.strip() and not line.strip().startswith('//')]
    ensure(lines and lines[-1][1]=='}',name)
    match=re.fullmatch(r'package ('+IDENT+r') \{',lines[0][1])
    ensure(match and match[1]==Path(name).stem,name)
    start=1
    while start<len(lines) and lines[start][1] in HEADER:start+=1
    root=Record(match[1],1);stack=[root];definition=None;terminal_type=None
    for no,s in lines[start:-1]:
        loc=name+':'+str(no);active=stack[-1]
        if definition:
            if s=='}':
                active.add(key,Formula(definition,key,params,' '.join(expr),ret,loc),definition,loc)
                definition=None
            elif q:=re.fullmatch(r'in ('+IDENT+r') : ('+IDENT+r');',s):
                ensure(q[2]in ('Real','Integer','Boolean') or q[2]in UNITS,loc)
                ensure(q[1]not in params and not expr and ret is None,loc)
                params[q[1]]=q[2]
            elif q:=re.fullmatch(r'return : (Real|Boolean|Integer);',s):
                ensure(ret is None and not expr,loc);ret=q[1]
            else:expr.append(s)
        elif q:=re.fullmatch(r'(calc|constraint) def ('+IDENT+r') \{',s):
            ensure(active is root,loc);definition,key=q.groups();params={};ret=None;expr=[]
        elif s=='port def ModelTerminal;':
            ensure(active is root and terminal_type is None,loc)
            terminal_type='ModelTerminal'
        elif q:=re.fullmatch(r'port ('+IDENT+r') : ModelTerminal;',s):
            ensure(terminal_type and len(stack)==3 and q[1]not in active.data and q[1]not in active.ports,loc)
            active.ports[q[1]]=None
        elif q:=re.fullmatch(r'connection ('+IDENT+r') connect ('+IDENT+r')\.(p[1-4]) to nodes\.('+IDENT+r');',s):
            ensure(terminal_type and len(stack)==2 and q[1]not in active.data and q[1]not in active.connections,loc)
            target=active[q[2]]
            ensure(q[4]in active.nodes.ports and q[3]in target.ports and target.ports[q[3]]is None,loc)
            target.ports[q[3]]=q[4];active.connections[q[1]]=q.groups()[1:]
        elif q:=re.fullmatch(r'part ('+IDENT+r')\[1\] \{',s):
            child=Record(active.path+'.'+q[1],no)
            active.add(q[1],child,'part',loc);stack.append(child)
        elif q:=re.fullmatch(r'attribute ('+IDENT+r') : ('+IDENT+r') = (.+);',s):
            try:active.add(q[1],scalar(q[2],q[3]),q[2],loc)
            except Exception as e:raise ValueError(loc+' '+str(e))from e
        elif s=='}' and len(stack)>1:stack.pop()
        else:raise ValueError('未支持的建模语句 '+loc+' '+s[:90])
    ensure(len(stack)==1 and not definition and len(root.data)>0,name)
    if terminal_type:
        for network in root.rows():
            ensure(network.connections and network.nodes.ports and all(
                el.ports and all(el.ports.values())for el in network.rows('element')),network.path+' 端子未连接')
            ensure(set(network.nodes.ports)=={b[2]for b in network.connections.values()},network.path+' 孤立节点')
    root.freeze();return root

def compatible(reference,candidate):
    """Keep the type contract of unchanged binding names. Values and implementations remain model-owned."""
    def known_types(record,fields):
        for key,typ in record.types.items():
            if typ=='part':known_types(record[key],fields)
            elif typ not in ('calc','constraint'):fields.setdefault(key,set()).add(typ)
    def compare(old,new,fields):
        for key,typ in new.types.items():
            original=old.types.get(key)if old is not None else None
            expected=fields.get(key,set())
            if original is not None:
                ensure(typ==original,new.path+'.'+key+' 的声明类型应为 '+original+'，当前为 '+typ)
            elif len(expected)==1 and typ not in ('part','calc','constraint'):
                ensure(typ in expected,new.path+'.'+key+' 不符合模型中的字段类型 '+next(iter(expected)))
            if typ=='part':
                compare(old[key]if original else None,new[key],fields)
            elif original and typ in ('calc','constraint'):
                a,b=old[key],new[key]
                ensure(a.params==b.params and a.ret==b.ret,new.path+'.'+key+' 的形参与返回类型已改变。')
    fields={}
    known_types(reference,fields)
    compare(reference,candidate,fields)

class Library:
    def __init__(self,directory):
        self.directory=Path(directory).resolve(strict=True)
        files={};items={};digests={}
        for f in sorted(self.directory.glob('*.sysml')):
            ensure(f.is_file()and not f.is_symlink()and f.stat().st_size<2000000,f.name)
            blob=f.read_bytes();source=blob.decode('utf8')
            files[f.name]=source;digests[f.name]=hashlib.sha256(blob).hexdigest()
            items[f.stem]=parse_model(source,f.name)
        ensure(files and 'UnifiedRules' in items,'缺少统一约束库')
        if self.directory!=BUILTIN.resolve():
            originals={p.stem:p for p in BUILTIN.glob('*.sysml')}
            ensure(originals.keys()==items.keys(),'独立知识副本的命名空间与随包版本不一致。')
            for key,p in originals.items():
                original=p.read_bytes()
                if hashlib.sha256(original).hexdigest()!=digests[p.name]:
                    compatible(parse_model(original.decode('utf8'),p.name),items[key])
        self.connection_count=sum(len(v.connections)for m in items.values()for v in m.rows())
        self.models=MappingProxyType(items);self.files=MappingProxyType(files);self.digests=MappingProxyType(digests)
        self.id=hashlib.sha256(json.dumps(digests,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        self.lock=threading.Lock();self.confirmed=None
    def __getattr__(self,k):
        if k.startswith('_'):raise AttributeError(k)
        ensure(k in self.models,'找不到模型 '+k)
        return self.models[k]
    def check_pinned(self):
        actual={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.directory.glob('*.sysml')if not p.is_symlink()}
        ensure(actual==self.digests,'运行期间知识文件变化，请新建进程重读。')
    def confirm(self,rt):
        from nrts.native import _strict
        self.check_pinned()
        with self.lock:
            if self.confirmed:return self.confirmed
            files=dict(self.files)
            _strict(self.directory,files)
            rt.validate(self.directory,files)
            self.check_pinned()
            self.confirmed=dict(knowledgeId=self.id,files=dict(self.digests),namespaces=len(self.files),connections=self.connection_count,
                formulae=sum(isinstance(v,Formula)for m in self.models.values()for v in m.data.values()),
                calculations=sum(v.kind=='calc'for m in self.models.values()for v in m.data.values() if isinstance(v,Formula)),
                constraints=sum(v.kind=='constraint'for m in self.models.values()for v in m.data.values() if isinstance(v,Formula)),
                acceptedBy=[rt.identity['current']['version'],rt.identity['receiver']['version']])
            return self.confirmed
K=Library(os.environ.get('NRTS_CIRCUIT_KNOWLEDGE')or BUILTIN)
