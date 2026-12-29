"""Compile typed SysML terminal connections into a closed set of simulator primitives."""
from __future__ import annotations
from .knowledge import K,ensure
import re,math,ast

# Syntax and arity of the simulator dialect. Topology, terminals, values and laws
# are supplied by the model, never as executable text.
ARITY={'R':2,'C':2,'V':2,'E':4,'S':4}
def literal(v):
    ensure(type(v)in (int,float) and math.isfinite(v),'非有限原语参数')
    return format(v,'.13g')
def spelling(s):
    ensure(isinstance(s,str) and re.fullmatch('[A-Za-z0-9_]{1,62}',s),s)
    return s

def expand(network,ordinal,*,nodes,values,initial=None):
    model=K.BehaviorNetwork[network]
    ensure(set(nodes)==set(model.nodes.ports),model.path+' 节点集合')
    for v in nodes.values():spelling(v)
    records=model.rows('element')
    ensure(set(values)=={r.valueKey for r in records},model.path+' 参数集合')
    output=[];seen=set()
    for el in records:
        device=el.primitiveCode
        ensure(device in ARITY and set(el.ports)=={'p'+str(i+1)for i in range(ARITY[device])},el.path)
        terminals=[nodes[el.ports['p'+str(i+1)]]for i in range(ARITY[device])]
        record=device+spelling(el.recordTag)+str(ordinal)
        raw=values[el.valueKey]
        args=raw if type(raw)in(list,tuple)else [raw]
        ensure(len(args)>0,el.path)
        for i,v in enumerate(args):
            ref=spelling(record+('x'+str(i+1)if len(args)>1 else ''))
            ensure(ref.lower()not in seen,el.path+' 重复标号')
            seen.add(ref.lower())
            if device in ('R','C'):ensure(type(v)in(float,int)and v>0,el.path)
            parameter=spelling(v)if device=='S'else literal(v)
            if device=='C'and initial is not None:parameter+=' IC='+literal(initial)
            output.append(' '.join([ref,*terminals,parameter]))
    return output

def voltage_expression(formula,vectors,values):
    """Re-emit numeric arithmetic using only trusted solver node bindings."""
    ensure(set(formula.params)==set(vectors)|set(values)and formula.ret=='Real',formula.loc)
    def render(n):
        if isinstance(n,ast.Name):
            if n.id in vectors:
                node,norm=vectors[n.id]
                return '(v('+spelling(node)+')/'+literal(norm)+')'
            return literal(values[n.id])
        if isinstance(n,ast.Constant):return literal(n.value)
        if isinstance(n,ast.UnaryOp)and isinstance(n.op,ast.USub):return '(-'+render(n.operand)+')'
        ops={ast.Add:'+',ast.Sub:'-',ast.Mult:'*',ast.Div:'/'}
        ensure(isinstance(n,ast.BinOp)and type(n.op)in ops,formula.loc+' 不支持的行为源算式')
        return '('+render(n.left)+ops[type(n.op)]+render(n.right)+')'
    return render(ast.parse(formula.expr,mode='eval').body)
