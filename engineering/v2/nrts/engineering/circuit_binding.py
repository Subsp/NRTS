"""Read-only circuit handoff review against the selected engineering branch.

Local identity comes from an actual Git commit and a fresh OpenSysML export.
When available, Flexo's source archive and native elements are read separately.
No input can provide a repository address, credential, or management identity.
"""
from __future__ import annotations

import json
import re
import sqlite3

from .board_records import read_native, _json
from .electronics import SCOPE
from .engine_io import documents, elements, sha_file, staged
from .engine_index import Row, ids
from .replica import ident, meta_data, prefix
from .vault import (demand, digest, fingerprint, fresh, manifest, models, one,
                    project, revision, stamp)


REQUIRED = ('Board.epro2', 'Circuit.sysml', 'handoff.json')
VERSION_KEYS = ('submission', 'snapshot', 'requirementVersion', 'sourceGraph',
                'configuration', 'revision', 'condition')
PENDING = dict(decision='pending-human-review', writeAllowed=False, releaseAllowed=False)
HASH = re.compile(r'[0-9a-f]{64}')
MAX_LINKS = 5000

# The element service drops source coordinates. The immutable source archive
# supplies them. Resolve ownership, source vs. target and both hops in each.
QUERY = """PREFIX s: <https://www.omg.org/spec/SysML#>
PREFIX x: <urn:opensysml:sysml:>
SELECT ?path ?element ?rootId ?ref ?pin ?owner ?net ?line ?column WHERE {
 ?root a s:Package ; s:qualifiedName "Circuit" ; s:elementId ?rootId .
 ?wire a s:ConnectionUsage ; s:owner ?root ; s:qualifiedName ?path ;
       s:elementId ?element ; s:sourceFeature ?left ; s:targetFeature ?right .
 ?left s:chainingFeature ?part, ?src .
 ?part a s:PartUsage ; s:owner ?root ; s:declaredName ?ref .
 ?src a s:PortUsage ; s:owner ?part ; s:declaredName ?pin .
 ?right s:chainingFeature ?joint, ?dst .
 ?joint a s:PartUsage ; s:owner ?root ; s:declaredName ?owner .
 ?dst a s:PortUsage ; s:owner ?joint ; s:declaredName ?net .
 OPTIONAL { ?wire x:sourceLine ?line ; x:sourceColumn ?column }
} LIMIT 5001"""


def _permit(d, a, p):
    d.require(a, 'read', p)
    d.require(a, 'read', SCOPE)


def _current(d, a, p, b, r):
    _permit(d, a, p)
    with d.v.db() as db:
        proj = project(db, p)
        br = fresh(db, p, b, r)
        rev = revision(db, p, r)
        demand(rev['branch'] == b or br['fork'] == r, '版本不属于当前方案或其起点。')
        def job(kind, obj):
            return one(db, 'SELECT state,receipt FROM jobs WHERE project=? AND action=? AND object=?',
                       p, kind, obj)
        jobs = [job('revision', r)]
        if b != proj['main']:
            jobs.append(job('branch', b))
    return proj, br, rev, jobs


def _remote_rows(sync, url, root, rows, *, archive):
    remote = sync._query(url, QUERY)
    expected = {x['path']: x for x in rows}
    demand(len(remote) == len(rows), '共享提交中的连接数量与本机原生图不符。')
    for item in remote:
        row = expected.pop(item['path'], None)
        ends = [[item['ref'], item['pin']], [item['owner'], item['net']]]
        demand(row and item['element'] == row['element'] and item['rootId'] == root
               and ends == row['endpoints'], '共享提交的连接身份或端点归属不符。')
        if archive:
            demand(item.get('line') == str(row['line']) and item.get('column') == str(row['column']),
                   '归档提交中的模型位置已变化。')
    return len(remote)


def _shared(d, current, root, rows):
    proj, br, rev, jobs = current
    if not proj['shared']:
        return None, 'local'
    if not all(x and x['state'] == 'verified' for x in jobs):
        return None, ('failed' if any(x and x['state'] == 'failed' for x in jobs) else 'pending')
    sync = d.sync
    if not sync.status()['online']:
        return None, 'offline'
    p, b = proj['id'], br['id']
    proof = json.loads(jobs[0]['receipt'])
    native = proof['native']
    inherited = b != rev['branch']
    commit, branch_id, ncommit = ident(proof['head']), ident(native['branch']), ident(native['head'])
    demand(proof['branch'] == rev['branch'] and native['verified'] is True
           and branch_id == 'model-' + rev['branch'], '共享回读凭据与版本分支不一致。')
    if len(jobs) > 1:
        fork = json.loads(jobs[1]['receipt'])
        demand(fork['branch'] == b and fork['fork'] == br['fork']
               and (not inherited or fork['head'] == commit), '共享方案的起点不一致。')

    def tips():
        demand(sync._head(p, b) == commit and (inherited or sync._head(p, branch_id) == ncommit),
               '共享分支已经变化，无法绑定旧回执。')
    tips()
    locks = prefix(p) + '/locks/Commit.'
    data = sync.record(locks + commit)
    demand(data and fingerprint(data) == proof['manifest'] and data == meta_data(rev, data['files'])
           and {k: {f: v[f] for f in ('sha', 'bytes', 'model')} for k, v in data['files'].items()} == rev['files'],
           '当前工程与共享历史提交中的文件或版本清单不一致。')
    archive_count = _remote_rows(sync, locks + commit, root, rows, archive=True)
    native_count = _remote_rows(sync, locks + ncommit, root, rows, archive=False)
    tips()
    return dict(project=p, branch=b, commit=commit, nativeBranch=branch_id, nativeCommit=ncommit,
                archiveLinks=archive_count, nativeLinks=native_count, inherited=inherited,
                manifest=proof['manifest'], verified=True), 'verified'


def _packet(raw):
    demand(all(k in raw for k in REQUIRED), '当前版本需要同时包含 Board.epro2、Circuit.sysml 和 handoff.json。')
    p = _json(raw['handoff.json'])
    demand(p['contract'] == 'nrts.circuit-design/1.0.0' and p['decision'] == PENDING['decision']
           and p['writeAllowed'] is False and p['releaseAllowed'] is False
           and p['receiver'] == dict(projectId=None, branchId=None, commitId=None, elementId=None),
           '交接契约、复核状态或接收端身份无效。')
    demand(fingerprint({k:v for k,v in p.items() if k != 'submission'}) == p['submission'],
           '交接记录的提交摘要不一致。')
    demand(p['model'] == 'Circuit.sysml' and p['evidence'] == 'CircuitEvidence.sysml'
           and p['snapshot'] == digest(raw['Circuit.sysml']) and p['revision'] == p['snapshot'][:16]
           and p['candidate'] == digest(raw['Board.epro2']), '设计模型或电路板与交接版本不符。')
    demand(all(HASH.fullmatch(p[k]) for k in ('sourceGraph', 'requirementVersion', 'verification',
                                             'ruleLibrary', 'evidenceDigest'))
           and all(type(p[k]) is str and 0 < len(p[k]) <= 512 for k in ('configuration', 'condition'))
           and type(p['bindings']) is list and 1 <= len(p['bindings']) <= MAX_LINKS
           and type(p['diagnosticFailures']) is int and p['diagnosticFailures'] >= 0
           and type(p['blockingFailures']) is int and p['blockingFailures'] == 0,
           '版本依据不完整、连接数量不支持或仍有阻断项。')
    for name, key in [('UnifiedRules.sysml', 'ruleLibrary'), ('CircuitEvidence.sysml', 'evidenceDigest')]:
        if name in raw:
            demand(digest(raw[name]) == p[key], '当前版本的约束附件与交接摘要不同。')
    diagnostics = []
    if 'checks.json' in raw:
        checks = _json(raw['checks.json'])
        items = checks['verdicts']
        demand(fingerprint(checks) == p['verification'] and checks['design'] == p['snapshot']
               and checks['library'] == p['ruleLibrary'] and checks['evidence'] == p['evidenceDigest']
               and checks['checked'] == len(items) == checks['agreed']
               and all(x['agreed'] is True and type(x['ok']) is bool and type(x['blocking']) is bool
                       for x in items) and checks['passed'] == sum(x['ok'] for x in items)
               and checks['blockingFailed'] == 0 == sum(not x['ok'] and x['blocking'] for x in items)
               and checks['diagnosticFailed'] == p['diagnosticFailures'] == sum(not x['ok'] for x in items),
               '约束结果或未通过项与当前交接版本不符。')
        diagnostics = [{k:x.get(k) for k in ('key','label','measured','unit','limit','stage')}
                       for x in items if not x['ok']]
    return p, diagnostics


def _graph(d, raw, index, packet):
    """Re-export the version, retain ownership, typed literals and ordered ends."""
    docs, key = documents(models(raw))
    demand(index['valid'] and index['indexed'] and index['digest'] == key,
           '管理端模型索引与当前版本不一致。')
    graph, names, vals, connections = {}, {}, {}, {}
    with staged(d.engine.exe, d.engine.scratch, docs) as run:
        path = run.convert('api-json')
        graph_hash = sha_file(path)
        demand(graph_hash == index['evidence']['api_sha256'], '原生图与保存时的管理端索引不一致。')
        for data in elements(path):
            row = Row.read(data)
            demand(row.id not in graph, '原生图存在重复元素标识。')
            graph[row.id] = row
            if row.meta in ('LiteralString', 'LiteralBoolean'):
                vals[row.id] = data['value']
            if row.qualified == 'Circuit' or row.qualified.startswith('Circuit::'):
                if row.meta in ('Package', 'AttributeUsage', 'PartUsage', 'PortUsage', 'ConnectionUsage'):
                    demand(row.qualified not in names, '原生图中的电路完整名不唯一。')
                    names[row.qualified] = row
                if row.meta == 'ConnectionUsage':
                    demand(len(row.source) == len(row.target) == 1
                           and ids(data['relatedFeature']) == row.source + row.target
                           and len(ids(data['connectorEnd'])) == 2, '连接端点数量或顺序不符。')
                    connections[row.qualified] = row
    # A larger project has its own graph digest. The design-side conversion
    # always covered Circuit.sysml alone, so verify both identities separately.
    if len(docs) > 1:
        with staged(d.engine.exe, d.engine.scratch, {'Circuit.sysml':docs['Circuit.sysml']}) as run:
            graph_hash = sha_file(run.convert('api-json'))
    demand(graph_hash == packet['sourceGraph'], '设计端原生图与所选版本重新转换的结果不符。')
    root = names['Circuit']
    demand(root.meta == 'Package' and root.name == 'Circuit', '未找到唯一的电路模型根元素。')

    def attr(parent, name, boolean=False):
        rec = names[parent.qualified + '::' + name]
        val = graph[rec.value]
        demand(rec.meta == 'AttributeUsage' and rec.parent == parent.id and val.parent == rec.id
               and val.meta == ('LiteralBoolean' if boolean else 'LiteralString'),
               '器件属性类型或所属对象不正确。')
        return vals[rec.value]

    demand(attr(names['Circuit::board'], 'designKey') == packet['configuration'],
           '设计身份与电路模型不符。')
    ports, nets, opens = {}, {}, set()
    for row in names.values():
        if row.meta == 'PortUsage':
            owner = graph[row.parent]
            demand(owner.meta == 'PartUsage' and owner.parent == root.id, '模型端口缺少所属器件或接点。')
            if owner.name == 'nets':
                demand(row.name.startswith('n_'), '模型网络端口名称不符合契约。')
                nets[row.name[2:]] = row.id
                continue
            demand(re.fullmatch('p[1-9][0-9]*', row.name), '模型物理脚号不符合契约。')
            pin = owner.name + '.' + row.name[1:]
            demand(pin not in ports, '模型存在重复的器件脚号。')
            ports[pin] = dict(port=row.id, portLine=row.coords[0], stableKey=attr(owner,'stableKey'),
                              label=attr(owner, 'pinLabel' + row.name[1:]), nominal=attr(owner,'nominal'))
        if row.meta == 'AttributeUsage' and row.name.startswith('intentionallyOpen'):
            owner = graph[row.parent]
            num = row.name.removeprefix('intentionallyOpen')
            demand(attr(owner, row.name, True) is True, '空脚需要明确标记为留空。')
            opens.add(owner.name + '.' + num)
    demand(opens <= ports.keys(), '留空声明没有对应模型引脚。')

    def endpoint(ref):
        chain = graph[ref].chain
        demand(len(chain) == 2, '原生连接缺少完整端点链。')
        part, port = (graph[k] for k in chain)
        demand(part.meta == 'PartUsage' and part.parent == root.id
               and port.meta == 'PortUsage' and port.parent == part.id, '原生端点的器件归属不匹配。')
        return [part.name, port.name]

    loc = {x['key']:x for x in index['links'] if x['key'].startswith('Circuit::')}
    demand(set(loc) == set(connections), '工程索引与原生连接覆盖不同。')
    bindings = {}
    for path, wire in connections.items():
        ends = [endpoint(wire.source[0]), endpoint(wire.target[0])]
        (ref, terminal), (owner, net) = ends
        pin = ref + '.' + terminal[1:]
        pos = loc[path]
        demand(wire.parent == root.id and path == 'Circuit::wire_' + ref + '_' + terminal[1:]
               and terminal.startswith('p') and owner == 'nets' and net.startswith('n_')
               and pin in ports and pin not in opens and pin not in bindings and net[2:] in nets
               and pos['file'] == 'Circuit.sysml' and (pos['line'], pos['column']) == wire.coords[:2]
               and pos['source'] == 'Circuit::' + ref + '::' + terminal
               and pos['target'] == 'Circuit::nets::' + net, '模型位置、脚号或网络端点不一致。')
        bindings[pin] = dict(path=path, file=pos['file'], line=pos['line'], column=pos['column'],
                             element=wire.id, endpoints=ends, endpointHash=fingerprint(ends), net=net[2:])
    demand(bindings.keys() | opens == ports.keys(), '模型引脚缺少连接或明确的留空声明。')
    return root.id, ports, nets, opens, bindings


def _physical(raw, ports, nets, opens, bindings):
    native = read_native(raw['Board.epro2'])
    demand(len(native.layouts) == 1, '器件交接只支持具有单一版图的电路板。')
    layout = next(iter(native.layouts.values()))
    demand(layout.nets.keys() == nets.keys() and layout.component_lines.keys() == layout.designators.keys()
           and len(set(layout.designators.values())) == len(layout.designators),
           '板上器件位号或网络与模型不一致。')
    lines = native.stream.splitlines()
    placements = {}
    for owner, line in layout.component_lines.items():
        obj = _json(lines[line-1].partition(b'||')[2].removesuffix(b'|'))
        placements[owner] = obj['attrs']['Unique ID']
    demand(len(set(placements.values())) == len(placements)
           and set(placements.values()) == {x['stableKey'] for x in ports.values()},
           '版图器件身份与模型不同或重复。')
    physical = {}
    for pad in layout.pads.values():
        ref = layout.designators[pad.component]
        pin = ref + '.' + pad.terminal
        demand(pin in ports and pin not in physical and placements[pad.component] == ports[pin]['stableKey']
               and pad.native_id == 'pad' + pad.terminal, '版图焊盘缺少唯一的器件和物理引脚对应。')
        demand(pad.net == ('' if pin in opens else bindings[pin]['net']),
               '板上归网与模型的连接或留空声明不一致，涉及 ' + pin + '。')
        physical[pin] = dict(ports[pin], pin=pin, ref=ref, terminal=pad.terminal, board=layout.key,
                             physicalLine=pad.line, pad=pad.native_id, component=pad.component,
                             net=pad.net, matched=True)
    demand(physical.keys() == ports.keys(), '版图缺少模型声明的物理引脚。')
    if 'proposal.json' in raw:
        design = _json(raw['proposal.json'])
        expect = {q['ref'] + '.' + str(i):(net, q['value']) for q in design['parts']
                  for i, net in enumerate(q['pins'], 1)}
        demand(len(design['parts']) == len(placements)
               and expect == {k:(v['net'], v['nominal']) for k,v in physical.items()},
               '提案中的器件值或接线与当前工程不一致。')
    board = dict(name=layout.name, layout=layout.key, assembly=layout.parent, member=native.member,
                 components=len(placements), pads=len(physical), nets=len(layout.nets))
    return board, physical


def _reconcile(raw, packet, physical, opens, bindings):
    by_name = {v['path']:dict(physical[k], **v) for k,v in bindings.items()}
    rows = []
    for item in packet['bindings']:
        row = by_name.pop(item['qualifiedName'], None)
        demand(row and row['element'] == item['local'] and row['endpoints'] == item['endpoints']
               and row['endpointHash'] == item['endpointHash'] and type(item['line']) is int
               and row['line'] == item['line'], '交接中的连接、端点顺序、所属器件或行号与管理端不符。')
        rows.append(row)
    demand(not by_name, '交接没有完整覆盖管理端的全部连接。')
    if 'receiver.json' in raw:
        rec = _json(raw['receiver.json'])
        actual = {x['path']: dict(id=x['element'], pin=x['pin'], net=x['net'], line=x['line']) for x in rows}
        demand(rec['format'] == 'nrts.circuit.receiver.v1' and rec['modelHash'] == packet['snapshot']
               and rec['graphHash'] == packet['sourceGraph'] and rec['mode'] == 'read-only'
               and rec['allowWrite'] is False and len(rec['bindings']) == len(actual)
               and all(actual.pop(x['path'], None) == {k:x[k] for k in ('id','pin','net','line')}
                       for x in rec['bindings']), '接收端附件与管理端读取的连接不一致。')
    opened = [dict(physical[k], file='Circuit.sysml', line=physical[k]['portLine'],
                   path='Circuit::' + physical[k]['ref'] + '::p' + physical[k]['terminal'],
                   element=physical[k]['port'], intentionallyOpen=True) for k in sorted(opens)]
    return rows, opened


def _attachment(packet, p, b, commit, root, rows):
    """Use the published ManagementContext and circuit-design-attachment formats."""
    receiver = dict(projectId=p, branchId=b, commitId=commit)
    context = dict(contract='nrts.circuit-context/1.0.0', **receiver, rootElementId=root,
                   elementsByQualifiedName={x['path']:dict(elementId=x['element'], endpointHash=x['endpointHash'])
                                            for x in rows}, **{k:packet[k] for k in VERSION_KEYS})
    bound = [dict(path=x['path'], element=x['element'], endpoints=x['endpointHash']) for x in rows]
    proof = dict(contract='nrts.circuit-design-attachment/1.0.0', submission=packet['submission'],
                 links=len(rows), bindingHash=fingerprint(bound), contextHash=fingerprint(context),
                 receiver=dict(receiver, elementId=root), **PENDING)
    return context, proof


def _lab(d, p, raw, packet):
    """A saved experiment must still match this project's real candidate and recheck."""
    from .bench import MARK
    if MARK not in raw:
        return False
    from .gates import _bound
    try:
        rep = _bound(raw, d, p)
        demand(rep['operation'] == 'adc.verify' and rep['management']['submission'] == packet['submission'],
               '试验与当前交接对象不符。')
    except (KeyError, TypeError, AttributeError, ValueError, sqlite3.Error) as exc:
        raise ValueError('电路试验凭据已过期或不属于本工程，需重新试验。') from exc
    return True


def validate(d, a, p, b, r):
    """Review only a current, readable branch. Do not write, approve or publish."""
    demand(all(type(x) is str and x for x in (p,b,r)), '请选择有效工程、方案和当前版本。')
    current = _current(d, a, p, b, r)
    proj, br, rev, _ = current
    demand(all(k in rev['files'] for k in REQUIRED),
           '当前版本需要同时包含 Board.epro2、Circuit.sysml 和 handoff.json。')
    raw = d.v.raw(rev)
    demand(manifest(raw) == rev['files'], '工程版本文件清单不一致。')
    try:
        packet, diagnostics = _packet(raw)
        lab = _lab(d, p, raw, packet)
        root, ports, nets, opens, bindings = _graph(d, raw, d.v.index(rev), packet)
        board, physical = _physical(raw, ports, nets, opens, bindings)
        rows, opened = _reconcile(raw, packet, physical, opens, bindings)
        _permit(d, a, p)
        shared, status = _shared(d, current, root, rows)
        context, attachment = _attachment(packet, p, b, shared['commit'] if shared else rev['git'], root, rows)
        source = {k:packet[k] for k in VERSION_KEYS + ('candidate', 'verification', 'diagnosticFailures',
                  'blockingFailures', 'predecessor', 'sourceArchive', 'ruleLibrary', 'evidenceDigest')}
        source.update(handoff=digest(raw['handoff.json']), checksVerified='checks.json' in raw, labVerified=lab,
                      evidenceIncluded='CircuitEvidence.sysml' in raw, ruleLibraryIncluded='UnifiedRules.sysml' in raw)
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError, RecursionError) as exc:
        raise ValueError('交接或图服务返回的身份、端点、器件及版本依据不完整。') from exc
    # Re-read all content-addressed objects as well as the current policy,
    # head, fork and verified synchronization receipts before delivery.
    demand(d.v.raw(rev) == raw, '复核期间工程快照已变化。')
    d.v.get(rev['idx'], 'indexes')
    if lab:
        _lab(d, p, raw, packet)
    after = _current(d, a, p, b, r)
    demand(current[:3] == after[:3] and (not shared or current[3] == after[3]),
           '复核期间工程或共享回读凭据已变化，请重新核对。')
    _permit(d, a, p)
    return dict(ok=True, contract='nrts.circuit-review/1.0.0', checkedAt=stamp(),
                project=p, projectName=proj['name'], branch=b, branchName=br['name'], revision=r,
                number=rev['number'], git=rev['git'], sourceBranch=rev['branch'], source=source,
                context=context, attachment=attachment, shared=shared, sharedStatus=status,
                basis='flexo-archive' if shared else 'local-git', board=board, diagnostics=diagnostics,
                links=len(rows), pads=len(physical), nets=len(nets), rows=rows, openPins=opened,
                scope='逐脚核对器件身份、焊盘、网络与模型端点。未重测铜线导通、几何间距或电气性能。',
                **PENDING)

