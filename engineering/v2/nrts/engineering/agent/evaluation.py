"""Small deterministic tool tests for the local settings page and the command line.

The model index, interconnection view, identity and preview operation are fixtures.
Each scenario uses a private in-memory catalog and the real tool dispatcher. No
production accounts, runtime models, database files or network calls are used.
"""
from contextlib import closing, contextmanager
import json
import sqlite3
import time
from types import SimpleNamespace

from ...kernel import Problem, packed
from ..drawing import Panel
from ..engine_impacts import trace
from ..vault import DDL, manifest
from .catalog import CATALOG
from .contract import Answer, Ledger, describe
from .investigation import Comparison, Project

_CAMERA = 'Imaging::Camera'
_RECEIVER = 'Imaging::Receiver'
_FILE = 'Camera.sysml'
_GAIN = _CAMERA + '::Gain'
_RATE = _CAMERA + '::Rate'


def _snapshot(n, wiring=None, *, missing=(), fault='', long_names=False):
    """Return the same declarations in the index and the diagram unless testing gaps."""
    objects, links, nodes, edges = [], [], [], []
    def declare(key, kind, owner, metaclass):
        line = len(objects) + 1
        objects.append(dict(key=key, kind=kind, owner=owner, file=_FILE, line=line,
                            metaclass=metaclass, name=key.split('::')[-1]))
        if kind != 'connection' and key not in missing:
            nodes.append(dict(id=key, fqn=key, parent=owner, kind=kind,
                              origin=dict(file=_FILE, range=dict(start=dict(line=line-1)))))
    for part in (_CAMERA, _RECEIVER):
        declare(part, 'part', '', 'PartUsage')
    for i in range(n):
        declare(f'{_CAMERA}::DATA{i}', 'port', _CAMERA, 'PortUsage')
    for i, source in enumerate(range(n) if wiring is None else wiring):
        src, dst = f'{_CAMERA}::DATA{source}', f'{_RECEIVER}::RX{i}'
        wire = f'Imaging::Wire{i}' + ('测' * 120 if long_names else '')
        declare(dst, 'port', _RECEIVER, 'PortUsage')
        declare(wire, 'connection', '', 'ConnectionUsage')
        links.append(dict(key=wire, source=src, target=dst, file=_FILE, line=len(objects),
                          sourcePath=[_CAMERA,src], targetPath=[_RECEIVER,dst],
                          metaclass='ConnectionUsage'))
        edges.append({'from':src, 'to':dst, 'fqn':wire, 'kind':'connection',
                      'origin':dict(file=_FILE, range=dict(start=dict(line=len(objects)-1)))})
    if fault == 'ambiguous':
        objects[0]['ambiguous'] = True
        objects.append(dict(objects[0], line=77))
    if fault == 'duplicate_view':
        nodes.append(dict(nodes[0], id='second'))
    params = [dict(key=k, name=k.split('::')[-1], type='Integer', unit='', value='1',
                   file=_FILE, line=len(objects)+i+1, editable=True)
              for i,k in enumerate((_GAIN, _RATE))]
    index = dict(objects=objects, links=links, packages=['Imaging'], parameters=params,
                 valid=True, indexed=True, dependencies=[])
    return index, dict(file=_FILE, view='#interconnection', graph=dict(nodes=nodes, edges=edges))


class _Fixture:
    def __init__(self, db, current, view, *, main):
        self.db = db
        self.export = True
        self.edit = True
        self.previews = []
        self.panel = Panel(self)
        self.panel.open = lambda *args: view
        self.access = SimpleNamespace(allowed=self.allowed)
        self.engine = SimpleNamespace(impacts=trace)
        indexes = {'base':_snapshot(8)[0], 'now':current}
        # Two distinct in-memory byte strings suffice for file-level delta.
        files = {k:{_FILE:packed(v['links']).encode()} for k,v in indexes.items()}
        self.v = SimpleNamespace(db=lambda:db, index=lambda row:indexes[row['id']],
                                 raw=lambda row:files[row['id']])
        db.row_factory = sqlite3.Row
        db.executescript(DDL)
        db.execute("INSERT INTO projects VALUES ('p','demo','tester',?,'','[]',0)",
                   ('b' if main else 'main',))
        db.execute("INSERT INTO branches VALUES ('b','p','demo','base','now','tester','','open')")
        for number,(rev,ix) in enumerate(indexes.items(),1):
            summary = dict(models=1, objects=len(ix['objects']), connections=len(ix['links']),
                           parameters=len(ix['parameters']), checkable=True, blocks=[],
                           rules=[], native=dict(status='pass'))
            db.execute("""INSERT INTO revisions VALUES
                (?, 'p','b',?,'','','fixture','','tester','','',?,?,'{}','{}',?)""",
                       (rev, number, packed(manifest(files[rev])), packed(summary), rev))
        db.commit()

    def require(self, actor, action, project):
        if not self.export or action not in ('export','read') or project!='p':
            raise PermissionError()

    def allowed(self, actor, action, project, keys):
        return self.edit and action=='edit' and project=='p' and set(keys)<={_GAIN,_RATE}

    def trace(self, actor, project, rev, key):
        return trace(self.v.index({'id':rev}),[key])

    def preview(self, actor, project, branch, rev, op, options, *, simulate):
        self.previews.append((op, simulate, options['changes']))
        if simulate is not True:
            raise PermissionError()
        changes = [dict(key=k,before='1',after=v) for k,v in options['changes'].items()]
        return dict(delta=dict(parameters=changes), impact=dict(candidates=0,limited=False),
                    summary=dict(rules=[],native=dict(status='pass'),checkable=True,blocks=[]))


@contextmanager
def _session(n=4, *, main=False, compare=False, **snapshot):
    from ..conversation import BUDGET
    with closing(sqlite3.connect(':memory:')) as db:
        d = _Fixture(db, *_snapshot(n, **snapshot), main=main)
        scope = Comparison if compare else Project
        obj = scope(d, {'user':'tester'}, 'p', 'b', 'now', base='base' if compare else None)
        yield Ledger(obj, limit=BUDGET)


def _check(condition):
    # The settings page must still run every check when Python is optimized.
    if not condition:
        raise AssertionError()


def _read(ledger, tool, **args):
    reply = ledger.call(tool, args)
    _check(reply['ok'] and reply['revision']==2)
    return reply['data']


def _reject(ledger, expected, tool, **args):
    reply = ledger.call(tool,args)
    _check(not reply['ok'] and reply.get('error')==expected and 'data' not in reply)
    if expected not in ('agent.cancelled','agent.budget'):
        _check(bool(reply.get('hint')))


def _graph(ledger, key=_CAMERA, **args):
    return _read(ledger,'topology',key=key,**args)


def _catalog():
    # Exercise argument validation for conditional tools without enabling them.
    actions = {name:getattr(Comparison,name) for name in dir(Comparison)
               if not name.startswith('_') and hasattr(getattr(Comparison,name),'tool_args')}
    _check(actions.keys()==CATALOG.keys())
    for item in describe(actions):
        name = item['name']
        actions[name].tool_args.model_validate(CATALOG[name].example)
        schema = item['inputSchema']
        _check(item['description'] and schema['additionalProperties'] is False)
        _check(all(field.get('description') for field in schema['properties'].values()))


def _discovery():
    with _session() as led:
        names = set(led.actions)
        _check({'overview','topology','locate','parameters','checks','impact'} <= names)
        _check(not names.intersection(('difference','terminal','machines','trial','schedules')))
        schema = next(x['inputSchema'] for x in describe(led.actions) if x['name']=='topology')
        _check(schema['required']==['key'] and schema['additionalProperties'] is False)
        _check({'key','offset','section'} <= schema['properties'].keys())
        _reject(led,'agent.tool','difference')
    with _session(compare=True) as led:
        _check(set(led.actions) == names | {'difference'})


def _locate():
    with _session(8) as led:
        row, = _read(led,'locate',query='DATA6')['rows']
        edge, = _graph(led,row['key'])['connections']
        _check(row['owner']==_CAMERA and edge['source']==row['key'])
        _check(edge['name']=='Imaging::Wire6' and edge['target']==_RECEIVER+'::RX6')
        _check(edge['file']==_FILE and edge['line']>0)
        trail = _read(led,'impact',key=row['key'])['rows']
        _check(any(t['key']==edge['target'] and t['status']=='candidate' for t in trail))


def _turn_page(long_names=False):
    count = 24 if long_names else 25
    with _session(count, long_names=long_names) as led:
        page = _graph(led)
        _check(page['partial'] and 0<page['returned']<count and page['limitReason'])
        _check(page['limitReason']==('bytes' if long_names else 'rows'))
        _check(long_names or page['returned']==24)
        seen = []
        while True:
            _check(page['total']==count and page['offset']==len(seen))
            _check(page['returned']==len(page['connections']) and page['returned']>0)
            seen.extend(e['target'] for e in page['connections'])
            if page['next'] is None:
                break
            _check(page['next']==len(seen))
            page = _graph(led,offset=page['next'])
        _check(len(seen)==count and set(seen)=={f'{_RECEIVER}::RX{i}' for i in range(count)})
        _check(seen[-1]==f'{_RECEIVER}::RX{count-1}')


def _ports_page():
    with _session(25,wiring=[0,1]) as led:
        first = _graph(led,section='ports')
        _check(first['total']==2 and first['sectionTotal']==25 and first['next']==24)
        last = _graph(led,section='ports',offset=first['next'])
        _check(last['next'] is None and last['offset']==24)
        rows = first['ports']+last['ports']
        _check([r['key'] for r in rows]==[f'{_CAMERA}::DATA{i}' for i in range(25)])
        _check(last['ports'][0]['status']=='noEdge')


def _incomplete():
    with _session(missing=[_RECEIVER+'::RX3']) as led:
        graph = _graph(led)
        _check(graph['coverage']['connected']==3 and graph['coverage']['incomplete']==1)
        edge, = [x for x in graph['connections'] if x.get('incomplete')]
        _check(edge['source']==_CAMERA+'::DATA3' and not edge['target'])
        rows = _graph(led,section='ports')['ports']
        _check([x['key'] for x in rows if x['status']=='incomplete']==[edge['source']])


def _empty():
    with _session(wiring=[]) as led:
        graph = _graph(led)
        _check(graph['total']==0 and not graph['partial'] and graph['connections']==[])
        _check(graph['coverage']['noEdge']==4)
        _reject(led,'model.no_board','board')
        _check(_read(led,'checks')['physicalSignoff'] is False)


def _fanout():
    with _session(wiring=[0,1,2,2]) as led:
        graph = _graph(led)
        _check(graph['total']==graph['members']==4 and graph['coverage']['connected']==3)
        page = _graph(led,section='ports')
        ports = {p['key']:p for p in page['ports']}
        _check(page['sectionTotal']==4 and len(ports)==4)
        _check(ports[_CAMERA+'::DATA2']['edgeCount']==2)
        _check(ports[_CAMERA+'::DATA3']['status']=='noEdge')


def _mapping():
    with _session(wiring=[0,1], missing=[_CAMERA+'::DATA3']) as led:
        page = _graph(led,section='ports')
        counts = page['coverage']
        _check([counts[k] for k in ('declared','connected','noEdge','unmapped')]==[4,2,1,1])
        rows = {r['key']:r for r in page['ports']}
        _check(rows[_CAMERA+'::DATA3']['status']=='unmapped')
        _check(rows[_CAMERA+'::DATA2']['status']=='noEdge')


def _resolution():
    with _session(fault='ambiguous') as led:
        _reject(led,'model.object_ambiguous','topology',key=_CAMERA)
        _reject(led,'model.object_missing','topology',key='Unknown')
    with _session(missing=[_CAMERA]) as led:
        _reject(led,'model.view_missing','topology',key=_CAMERA)
    with _session(fault='duplicate_view') as led:
        _reject(led,'model.view_ambiguous','topology',key=_CAMERA)


def _difference():
    with _session(compare=True) as led:
        data = _read(led,'difference')
        _check(data['baseVersion']==1 and data['version']==2 and not data['nativeSyncChecked'])
        removed = [r['source'] for r in data['rows'] if r['kind']=='connectionRemoved']
        _check(data['counts']['connectionsRemoved']==len(removed)==4)
        _check(set(removed)=={f'{_CAMERA}::DATA{i}' for i in range(4,8)})
        _check(not data['changesLimited'] and not _read(led,'locate',query='DATA6')['rows'])


def _arguments():
    with _session() as led:
        for bad in ({'offset':-1},{'offset':'2'},{'section':'wrong'},{'file':'hidden'},{'revision':1}):
            _reject(led,'agent.arguments','topology',key=_CAMERA,**bad)
        _reject(led,'agent.arguments','topology',key='a'*641)
        _check(_graph(led)['total']==4)


def _stale(revoke=False):
    with _session() as led:
        _read(led,'overview')
        desk = led.project.d
        if revoke:
            desk.export = False
        else:
            desk.db.execute("UPDATE branches SET head='base'")
        _reject(led,'source.stale','topology',key=_CAMERA)
        _check(led.expired)
        _reject(led,'agent.cancelled','overview')


def _during():
    with _session() as led:
        desk = led.project.d
        open_view = desk.panel.open
        def change_head(*args):
            view = open_view(*args)
            desk.db.execute("UPDATE branches SET head='base'")
            return view
        desk.panel.open = change_head
        _reject(led,'source.stale','topology',key=_CAMERA)
        _check(led.expired and not led.context)


def _finish_stale():
    with _session() as led:
        _read(led,'overview')
        led.project.d.export = False
        try:
            led.finish(Answer(type='finding',message='查询成功',evidence=[1],display=0))
        except Problem as exc:
            _check(exc.code=='source.stale')
        else:
            raise AssertionError()


def _preview():
    with _session() as led:
        desk = led.project.d
        writes = desk.db.total_changes
        changes = [dict(key=_GAIN,value='2'),dict(key=_RATE,value='4')]
        data = _read(led,'preview_many',changes=changes)
        _check(not data['saved'] and desk.previews==[('parameters',True,{_GAIN:'2',_RATE:'4'})])
        _check(desk.db.total_changes==writes)
        _check(all(p['value']=='1' for p in _read(led,'parameters')['rows']))
        answer = Answer(type='preview',message='联合预演',evidence=[1],display=1)
        _check(led.finish(answer).proposal)


def _gates():
    with _session(main=True) as led:
        _reject(led,'model.branch','preview',key=_GAIN,value='2')
        _check(not led.project.d.previews)
    with _session() as led:
        desk = led.project.d
        _reject(led,'model.unchanged','preview',key=_GAIN,value='1')
        _reject(led,'model.duplicate','preview_many',changes=[dict(key=_GAIN,value='2')]*2)
        _reject(led,'model.permission','preview_many',
                changes=[dict(key=_GAIN,value='2'),dict(key='Outside',value='2')])
        desk.edit = False
        _reject(led,'model.permission','preview',key=_GAIN,value='2')
        _check(not desk.previews)


def _writes():
    with _session() as led:
        for name in ('save','submit','decide','approve','set_user'):
            _reject(led,'agent.tool',name)


def _receipts():
    finding = Answer(type='finding',message='四条连接',evidence=[1],display=0)
    with _session() as led:
        _graph(led)
        led.finish(finding)
        _reject(led,'agent.cancelled','overview')
    with _session() as led:
        _reject(led,'agent.arguments','topology')
        try:
            led.finish(finding)
        except Problem as exc:
            _check(exc.code=='agent.citation')
        else:
            raise AssertionError()


def _budget():
    with _session() as led:
        for i in range(led.limit):
            row = led.call('overview',{})
            _check(row['ok'] and row['remaining']==led.limit-i-1 and row['receipt']==i+1)
        _reject(led,'agent.budget','overview')
        _check(len(led.events)==led.limit and led.rejected==1)


# Only these literals are rendered. Engine exceptions and arguments stay private.
_CASES = (
    ('catalog','目录与参数','核对工具注册、参数说明和调试示例格式，包括按条件开放的工具',_catalog),
    ('discovery','按授权列出工具','选择基准后才开放版本比较',_discovery),
    ('locate','端口与影响追踪','从 DATA6 定位 Wire6 和 RX6，对端列为待复核对象',_locate),
    ('page','第 25 条连接','翻页后 25 个目标全部可见且无重复',_turn_page),
    ('bytes','长名称翻页','触及字节限制后能继续读取剩余连接',lambda:_turn_page(True)),
    ('ports','端口清单翻页','两条连接下可查到全部 25 个端口，包括末页未连端口',_ports_page),
    ('empty','空图与缺资料','区分图内零连接和缺少配对原件，不作实物签核',_empty),
    ('fanout','四条线与三个已接端口','识别一个端口接两条线、另一个端口图内无边',_fanout),
    ('mapping','端口映射','区分图内无连接和未能映射到图的端口',_mapping),
    ('incomplete','缺端连接','缺少接收端节点时，边和对应端口均提示依据不完整',_incomplete),
    ('resolution','对象定位失败','缺对象、重名、缺图节点、多图节点分别报告',_resolution),
    ('difference','相机八路改四路','跨版本识别 DATA4 至 DATA7 的四条被删连接',_difference),
    ('arguments','参数边界','拒绝多余参数、错误类型及非法区段，随后能正常查询',_arguments),
    ('revision','中途换版','旧版本的读取停止且不返回数据',_stale),
    ('authorization','中途撤权','撤权后的读取停止且不返回数据',lambda:_stale(True)),
    ('during','查询期间换版','在读取互连图时更换版本，旧回执不能返回数据',_during),
    ('finish','答复前撤权','成功查询后失去授权，不能再用旧回执提交结论',_finish_stale),
    ('preview','联合预演','只向模拟后端发出一次联合计算，原值和版本记录未改变',_preview),
    ('gates','预演条件','主线、重复项、未改变项及越权参数在预演前拦截',_gates),
    ('writes','写操作隔离','内置工具不允许保存、送审、批准或变更账号',_writes),
    ('receipts','结论回执','接受成功回执，拒绝以失败回执支持结论',_receipts),
    ('budget','本轮调用上限','剩余次数逐次递减，超额请求不再执行',_budget),
)


def run_suite():
    """Run all scenarios, continuing on failure without disclosing live data."""
    start = time.perf_counter()
    cases = []
    for name,title,expectation,check in _CASES:
        before = time.perf_counter()
        try:
            check()
            ok,detail = True,expectation
        except Exception:
            ok,detail = False,'未满足预期，需核查以下行为。' + expectation
        cases.append(dict(id=name,title=title,ok=ok,detail=detail,
                          durationMs=round((time.perf_counter()-before)*1000)))
    passed = sum(c['ok'] for c in cases)
    return dict(total=len(cases),passed=passed,failed=len(cases)-passed,
                durationMs=round((time.perf_counter()-start)*1000),cases=cases)


if __name__ == '__main__':
    report = run_suite()
    print(json.dumps(report,ensure_ascii=False,indent=2))
    raise SystemExit(int(report['failed']>0))
