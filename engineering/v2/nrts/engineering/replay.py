"""Read-only state replay over a single engineering revision.

The installed native graph supplies every execution relationship and guard.
OpenSysML's versioned index is used only for locating declarations in source.
The existing state_machine kernels are called directly because an engineering
branch is not a legacy Workspace with a single, global MAX(rev) head.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import os
from pathlib import Path

from .. import native, state_machine as sm, trace_check
from ..kernel import Problem
from .engine_io import documents
from .vault import branch, demand, fingerprint, is_model, manifest, revision


LIMITS = dict(events=128, maxSteps=256, pathBudget=256)
SCOPE = ('只回放有明确初态的扁平状态机。守卫按本版参数固定求值，动作仅记名，不驱动设备。'
         '可达性按每个稳定状态的一条最短输入前缀探索。需求只核对所选观测，不能据此判断实物性能。')
NO_MACHINE = '本版没有可回放的状态机。请使用具有明确入口、初态和具名迁移的扁平状态定义。'
NO_TOOL = '本机尚未配置原生行为工具与系统模型标准库，请检查工作台安装。'
FAULTS = {
    'unhandled':'当前状态没有处理该事件的迁移。',
    'guard_false':'匹配的守卫条件均未满足。',
    'undecided':'至少一个匹配守卫无法确定，不选择迁移。',
    'ambiguous':'存在多条可执行迁移，未替你选择。',
    'cycle':'无事件迁移形成循环，已停止。',
    'limit':'已达回放步数上限，其余迁移未执行。'
}
ERRORS = {
    'state.machine':'请选择本版中唯一、完整的状态机名称。',
    'state.unsupported':'本机只支持有明确初态、无嵌套和并行行为的扁平状态机。',
    'state.event':'输入包含此状态机未声明的事件，请从本版事件列表选择完整名称。',
    'state.eval':'本机未能核实全部守卫的取值。',
    'native.eval':'守卫求值失败，请检查引用的布尔参数。',
    'native.filename':'当前回放器只支持同一层级的简单文件名，请保留原件并在独立方案中整理。',
    'native.files':'每次回放需要 1 至 64 份系统模型。',
    'native.size':'当前回放器最多处理合计 16 兆字节的系统模型。',
    'native.ambiguous':'原生图的元素名称重复，无法确定回放对象。',
    'native.text':'系统模型为空或包含无效字符。',
    'sysml.invalid':'原生工具未通过本版模型的严格检查，暂不能回放。',
    'kernel.unavailable':NO_TOOL, 'kernel.library_missing':NO_TOOL,
    'trace.requirement':'请使用本版可核对的完整需求名称。未选需求时不应传入观测绑定。',
    'trace.contract':'该需求不属于可核对的简单布尔或整数观测需求。',
    'trace.bindings':'请为需求的每个字段各指定一项观测，不得缺失或多余。',
    'trace.binding':'观测项仅支持指标及其适用的目标。',
    'trace.type':'观测类型不匹配。最终状态返回布尔值，计数和步号返回整数。',
    'trace.target':'观测目标与本版的状态、事件或迁移不匹配。',
    'trace.metric':'未知观测指标。',
    'trace.probe':'当前模型无法再加入独立的临时需求核对文件。',
    'trace.library':'无法从本机标准库核实观测字段类型。',
    'trace.index':'临时核对模型改变了原图索引，已停止需求判断。',
}
DETAILS = {
    'entry; then initial; required':'需先声明入口和初态，例如 entry; then idle;。',
    'nested state or behavior':'该状态含嵌套或并行行为，当前只支持扁平状态。',
    'use a named Boolean guard':'请使用布尔字面量或具名布尔守卫，暂不支持内联复杂表达式。',
    'effect body not executable':'动作含有行为体。当前仅能记录无行为体的具名动作。',
    'only empty signal definitions':'暂不支持带内容的事件信号。',
    'event payload':'暂不支持事件载荷。',
    'guard budget':'具名守卫超过本机内核的求值范围。'
}


def _explain(error):
    # Native diagnostics can contain private temporary paths or source. Surface
    # only known reason codes and bounded, host-authored messages.
    if isinstance(error, Problem):
        if error.code == 'state.unsupported' and isinstance(error.details, str):
            return DETAILS.get(error.details, ERRORS[error.code])
        return ERRORS.get(error.code, '原生行为工具未完成模型转换或校验，请检查本版的模型兼容性。')
    return '当前模型超出回放器能可靠解释的结构范围。'


def _head(d, a, p, b, r):
    d.require(a, 'read', p)
    with d.v.db() as db:
        db.execute('BEGIN')
        selected = branch(db, p, b)
        demand(selected['head'] == r, '方案版本已更新，请刷新后重新回放。')
        return selected, revision(db, p, r)


@contextmanager
def _snapshot(d, a, p, b, r):
    demand(all(type(x) is str and x for x in (p,b,r)), '请选择工程、分支和当前版本。')
    selected, rev = _head(d, a, p, b, r)
    raw = d.v.raw(rev, True)
    files = {k:v for k,v in rev['files'].items() if is_model(k)}
    demand(manifest(raw) == files, '模型快照与本版清单不一致。')
    index = d.v.index(rev)
    demand(index['valid'] and index['indexed'] and documents(raw)[1] == index['digest'],
           '当前模型与保存时的原生索引不一致。')
    base = dict(project=p, branch=b, revision=r, number=rev['number'], git=rev['git'],
                readOnly=True, sources=files, scope=SCOPE, limits=dict(LIMITS))
    try:
        yield base, raw, index
    finally:
        # Always check again, even for a partially supported catalog or an
        # exception raised by a request whose access was revoked while running.
        d.require(a, 'read', p)
        demand(d.v.raw(rev, True) == raw, '回放期间模型原件已变化。')
        d.v.get(rev['idx'], 'indexes')
        demand(_head(d, a, p, b, r) == (selected, rev), '回放期间方案已更新，请重新载入。')
        d.require(a, 'read', p)


def _limits(raw):
    if not all(name.endswith('.sysml') for name in raw):
        return '当前仅支持由 .sysml 文件组成的模型，不会忽略其他模型文件后继续回放。'
    if any('/' in name for name in raw):
        return '当前回放器不支持多层模型目录，未展平路径或截取部分文件。'
    if len(raw) > 64 or sum(map(len,raw.values())) > native.MAX_BYTES:
        return '当前回放器最多支持 64 个同层模型文件，合计不超过 16 兆字节。'
    if not Path(os.getenv('NRTS_SYSML','')).is_file() or not Path(os.getenv('NRTS_LIB','')).is_dir():
        return NO_TOOL
    return ''


def _location(index):
    locations = {}
    for obj in index['objects']:
        key = obj['key']
        if key in locations:
            locations[key] = None
        else:
            locations[key] = dict(file=obj['file'], line=obj.get('line'), column=obj.get('column'))
    def locate(path, fallback=None):
        entry = locations.get(path)
        if entry and (not fallback or fallback == entry['file']):
            return dict(entry)
        return dict(file=fallback, line=None, column=None)
    return locate


def _located(model, locate, source, requirements, omitted):
    def place(edge):
        row = dict(edge, **locate(edge['path'], model['file']))
        if isinstance(edge.get('guard'), str):
            row['guardLocation'] = locate(edge['guard'])
        return row
    return dict(model, **locate(model['machine'],source),
                definitionLocation=locate(model['definition'],model['file']),
                transitions=[place(edge) for edge in model['transitions']],
                stateLocations={k:locate(k,model['file']) for k in model['states']},
                eventLocations={k:locate(k) for k in model['events']},
                requirements=[dict(q,**locate(q['requirement'],q['file'])) for q in requirements],
                omittedRequirements=omitted)


def _candidates(graph):
    result = []
    for item in graph.index.values():
        kind = item['metaclass']
        if kind not in ('StateDefinition', 'StateUsage'):
            continue
        parent = graph.items.get(item['owner'],{})
        if kind == 'StateUsage' and parent.get('metaclass') in ('StateDefinition','StateUsage'):
            continue
        result.append(item)
    return sorted(result, key=lambda i:(i['metaclass']!='StateUsage', i['path']))


def _decode(graph, path, folder, files, guards):
    model = graph.decode(path)
    definition = model['definition']
    if definition not in guards:
        sm._guards(folder,files,model['transitions'])
        guards[definition] = model['transitions']
    else:
        model['transitions'] = guards[definition]
    return model


def _compile(raw, inspect):
    # The original strings are kept byte-for-byte. The compiler works in its
    # own temporary directory, never inside the project or Git store.
    files = {k:v.decode('utf8') for k,v in raw.items()}
    items, checks = native.compile_model(files, instance_ports=True, inspect_graph=inspect)
    return dict(native=files,items=items,nativeView=2), checks


def _checked(checks):
    return dict(modelHash=checks['modelHash'], verification=checks['verification']['status'],
                checks=checks['verification'])


def catalog(d, a, p, b, r):
    """Discover executable models, supported observation contracts, and omissions."""
    with _snapshot(d,a,p,b,r) as (base,raw,index):
        answer = dict(base,available=False,machines=[],unsupported=[],reason='')
        if not any(o['metaclass'] in ('StateDefinition','StateUsage') for o in index['objects']):
            return dict(answer,reason=NO_MACHINE)
        reason = _limits(raw)
        if reason:
            return dict(answer,reason=reason)
        locate = _location(index)
        def inspect(folder, files, rows, items, origins):
            graph = sm.Machine(rows, items, origins)
            options, omitted, _ = trace_check.discover(graph, None)
            guards = {}
            for item in _candidates(graph):
                path = item['path']
                try:
                    model = _decode(graph,path,folder,files,guards)
                except Problem as exc:
                    answer['unsupported'].append(dict(machine=path,**locate(path,item['file']),
                                                      reason=_explain(exc)))
                    continue
                answer['machines'].append(_located(model,locate,item['file'],options,omitted))
        try:
            _, checks = _compile(raw,inspect)
        except (Problem,KeyError,TypeError,AttributeError,ValueError,RecursionError) as exc:
            return dict(answer,machines=[],reason=_explain(exc))
        answer.update(_checked(checks))
        answer['available'] = bool(answer['machines'])
        if not answer['available']:
            answer['reason'] = answer['unsupported'][0]['reason'] if answer['unsupported'] else NO_MACHINE
        return answer


def _request(x):
    demand(type(x) is dict and set(x) <= {'machine','events','maxSteps','pathBudget','requirement','bindings'},
           '仅接受状态机、事件、步数、探索预算、需求和观测绑定。')
    machine, events = x.get('machine'), x.get('events',[])
    steps, budget = x.get('maxSteps',64), x.get('pathBudget',0)
    requirement, bindings = x.get('requirement'), x.get('bindings')
    demand(type(machine) is str and 1 <= len(machine) <= 512, ERRORS['state.machine'])
    demand(type(events) is list and len(events) <= LIMITS['events']
           and all(type(v) is str and 1 <= len(v) <= 512 for v in events), '请输入至多 128 个完整事件名。')
    demand(type(steps) is int and 1 <= steps <= LIMITS['maxSteps'], '回放步数须为 1 到 256 的整数。')
    demand(type(budget) is int and 0 <= budget <= LIMITS['pathBudget'], '探索预算须为 0 到 256 的整数。')
    if requirement is None or requirement == '':
        demand(bindings is None or bindings == {}, ERRORS['trace.requirement'])
        requirement = bindings = None
    else:
        demand(type(requirement) is str and 1 <= len(requirement) <= 512, ERRORS['trace.requirement'])
        demand(type(bindings) is dict and 1 <= len(bindings) <= 16, ERRORS['trace.bindings'])
        for field, spec in bindings.items():
            demand(type(field) is str and len(field) <= 80 and type(spec) is dict
                   and set(spec) <= {'metric','target'} and type(spec.get('metric')) is str
                   and spec['metric'] in trace_check.TARGETS and
                   (spec.get('target') is None or type(spec['target']) is str and len(spec['target']) <= 512),
                   ERRORS['trace.binding'])
    return machine, list(events), steps, budget, requirement, deepcopy(bindings)


def run(d, a, p, b, r, x):
    """Return a deterministic trace and, when requested, independently checked observations."""
    with _snapshot(d,a,p,b,r) as (base,raw,index):
        machine, events, steps, budget, requirement, bindings = _request(x)
        reason = _limits(raw)
        demand(not reason,reason)
        locate = _location(index)
        def inspect(folder, files, rows, items, origins):
            nonlocal model, selected, placed
            graph = sm.Machine(rows,items,origins)
            model = _decode(graph,machine,folder,files,{})
            options, omitted, selected = trace_check.discover(graph,requirement)
            item = next(i for i in graph.index.values() if i['path']==machine)
            placed = _located(model,locate,item['file'],options,omitted)
        model = selected = placed = None
        try:
            state, checks = _compile(raw,inspect)
            result = sm._replay(model,events,steps)
            code = sm._trace_hash(base['number'],checks['modelHash'],machine,events,result)
            survey = sm._survey(model,budget,steps,base['number'],checks['modelHash']) if budget else None
            trial = trace_check.evaluate(state,model,result,selected,bindings,code)
        except (Problem,KeyError,TypeError,AttributeError,ValueError,RecursionError) as exc:
            raise ValueError(_explain(exc)) from exc
        edges = {e['path']:e for e in placed['transitions']}
        trace = [edges[e['path']] for e in result['trace']]
        visited = {model['initial'], *(e['target'] for e in trace)}
        taken = {e['path'] for e in trace}
        coverage = dict(statesVisited=len(visited),transitionsTaken=len(taken),
                        unvisited=[k for k in model['states'] if k not in visited],
                        untaken=[k for k in edges if k not in taken])
        fault = None
        if result['status'] != 'stable':
            fault = dict(status=result['status'],reason=FAULTS[result['status']],state=result['current'],
                         event=result.get('blockedEvent'),candidates=result.get('candidates',[]),
                         **placed['stateLocations'][result['current']])
        output = dict(base, **_checked(checks), **placed, **result)
        output.update(trace=trace,inputs=events,maxSteps=steps,pathBudget=budget,traceHash=code,
                      pathSurvey=survey,traceCheck=trial,coverage=coverage,fault=fault)
        output['receipt'] = fingerprint(output)
        return output
