"""Local diagnostics. Never grant a model credential or issue a save token."""
from time import monotonic

from ..kernel import Problem, packed
from .agent.catalog import CATALOG
from .agent.contract import MAX_REQUEST, Ledger, describe
from .agent.investigation import Comparison, Project
from .conversation import TURN_SECONDS
from .vault import audit, demand


def handle(d, actor, operation, request):
    if operation == 'toolEvaluate':
        # No project selection or user-controlled test cases on this path.
        demand(set(request) <= {'op'}, '离线评测只接受内置样例。')
        from .agent.evaluation import run_suite
        return run_suite()
    demand(operation in ('toolCatalog','toolDebug'), '不支持该操作。')
    fields = {'op', 'p', 'b', 'r', 'base'}
    if operation == 'toolDebug':
        fields.update(('name','arguments'))
    demand(set(request) <= fields, '调试请求包含多余字段。')
    p,b,r = (request.get(i) for i in ('p','b','r'))
    base = request.get('base')
    demand(all(isinstance(i, str) and 0 < len(i) <= 100 for i in (p,b,r))
           and (base is None or (type(base) is str and 1 <= len(base) <= 100 and base != r)),
           '请打开当前方案并核对所选基准。')
    obj = (Comparison if base else Project)(d,actor,p,b,r,base=base)
    # This inspector has no state between calls. Always rebuild and authorize.
    ledger = Ledger(obj,limit=1,timeout=TURN_SECONDS)
    ledger.check()
    if operation == 'toolCatalog':
        available = {s['name']:s for s in describe(ledger.actions)}
        specs = [dict(available[name], title=entry.title, group=entry.group,
                      example=entry.example, simulation=entry.simulation)
                 for name, entry in CATALOG.items() if name in available]
        ledger.check()
        return dict(scope=obj.scope, tools=specs, inputBytes=MAX_REQUEST)
    name=request.get('name')
    demand(type(name) is str and name in CATALOG and name in ledger.actions,
           '此工具未在当前范围开放。请刷新目录或选择对照版本。')
    args=request.get('arguments')
    demand(type(args) is dict and len(packed(args).encode())<=MAX_REQUEST,
           '参数必须是符合长度限制的对象。')
    start=monotonic()
    response=ledger.call(name,args)
    elapsed=round((monotonic()-start)*1000,1)
    # The audit contains the operation and receipt digest, never input values or returned text.
    with d.v.db(True) as db:
        audit(db,p,actor['user'],'toolDebug',dict(events=ledger.events,baseVersion=obj.base_rev,
                                                external=False),bid=b,rid=r)
    try:
        ledger.check()
    except Problem as exc:
        raise ValueError('调试范围已失效或超时。请刷新版本和授权后再试。') from exc
    return dict(name=name, scope=obj.scope, durationMs=elapsed, response=response)

