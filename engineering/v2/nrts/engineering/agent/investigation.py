"""Read and simulation tools for one explicitly selected project scope.

Only a user-selected comparison revision can extend the read scope. No tool accepts
a project id, path, session, revision id, native archive bytes, or write capability.
"""
from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from ...kernel import Problem, packed, require
from ..electronics import SCOPE as ELECTRONICS
from ..model import board_pair, delta, impact, param_map
from ..topology_query import TopologyError
from ..vault import branch, demand, project, revision
from .contract import Offset, STRICT, result, tool
from .exercises import Exercises

Name = Annotated[str, Field(min_length=1, max_length=640)]
Filter = Annotated[str, Field(max_length=640)]
LiteralNumber = Annotated[str, Field(min_length=1, max_length=100)]


class ProposedNumber(BaseModel):
    model_config = STRICT
    key: Name
    value: LiteralNumber


def fields(row, names):
    return {name: row[name] for name in names.split() if name in row}


def bounded(rows, max_count=22, offset=0, limit=9500):
    """A stable page. Explicitly flag a too-large item instead of hiding later items."""
    output = []
    used = 0
    skipped = 0
    for row in rows[offset:offset+max_count]:
        size = len(packed(row).encode())
        if size > limit:
            row = {'omitted': True, 'reason': 'oversize'}
            size = 48
            skipped += 1
        if used + size > limit:
            break
        used += size
        output.append(row)
    end = offset + len(output)
    return dict(rows=output, total=len(rows), offset=offset,
                next=end if end < len(rows) else None,
                partial=len(output) != len(rows) or bool(skipped), omitted=skipped)


def matches(text, row, keys):
    term = text.strip().casefold()
    return not term or any(term in str(row[k]).casefold() for k in keys.split() if k in row)


def scoped(d, actor, p, b, r):
    d.require(actor, 'export', p)
    with d.v.db() as db:
        demand(branch(db, p, b)['head'] == r, '所选方案已更新，请先刷新。')
        return revision(db, p, r)


def check_rows(s):
    for item in s['rules']:
        yield dict(fields(item, 'label key op other unit left right shift rhsRaw status detail parts terms'), kind='numeric')
    board = s.get('board') or {}
    layouts = {x['key']: x for x in board.get('boards', [])}
    for item in board.get('rules', []):
        row = fields(item, 'label key status record line expected_net expected_peer detail')
        if item.get('board') in layouts:
            layout = layouts[item['board']]
            row.update(layout=layout['name'], assigned=layout['assigned'])
        yield dict(row, kind='interface')
    for item in board.get('checks', []):
        yield dict(fields(item, 'label key status detail'), kind='board')
    for item in s['native'].get('invalid', []):
        yield dict(fields(item, 'name file line status'), kind='native')


def interface_status(s):
    board = s.get('board') or {}
    return dict(checkable=s['checkable'], blockedReasons=len(s['blocks']),
                interfaceFailures=board.get('failed_rules'),
                native=s['native'].get('status'), physicalSignoff=False)


def scope_summary(s):
    lab = s.get('lab') or {}
    trial = fields(lab, 'state operation links checks diagnostics warnings comparisonRows decision')
    if trial:
        trial['parameters'] = fields(lab.get('parameters', {}), 'loadPf adjustPullups extraUm')
    return dict(interface_status(s), blocks=s['blocks'][:8],
                recordedTrial=trial or None,
                registration=fields(s.get('register') or {}, 'state counts checks failed study') or None,
                partialBlocks=len(s['blocks']) > 8,
                unverifiedNative=s['native'].get('undecided'),
                failedNative=s['native'].get('violated'))


class Project(Exercises):
    """Immutable snapshot plus liveness checks on every operation and before reply."""
    def __init__(self, d, actor, p, b, r, *, base=None, focus=''):
        self.d, self.actor, self.p, self.b, self.r = d, actor, p, b, r
        self.record = scoped(d, actor, p, b, r)
        self.rev = self.record['number']
        self.index = d.v.index(self.record)
        self.objects = {x['key']: x for x in self.index['objects'] if not x.get('ambiguous')}
        self.focus = focus or ''
        if self.focus:
            demand(self.focus in self.objects, '焦点对象不存在、重名或已过期，请重新选择。')
        self.base = base
        with d.v.db() as db:
            self.base_rev = revision(db, p, base)['number'] if base else None
            self.is_main = project(db, p)['main'] == b
            self.open = branch(db, p, b)['state'] == 'open'
        self.scope = dict(version=self.rev, baseVersion=self.base_rev, focus=self.focus,
                          master=self.is_main, open=self.open)
        self._comparison = None
        self._board = None
        self._catalog = None
        self.muted_tools=set()
        if 'register-index.json' not in self.record['files']:
            self.muted_tools.add('schedules')
        else:self.scope['hasRegister']=True
        if not any(o.get('metaclass') in ('StateDefinition','StateUsage') for o in self.index['objects']):
            self.muted_tools.update(('machines','trial'))
        else:self.scope['stateModels']=True
        self.circuit = all(f in self.record['files'] for f in ('Board.epro2', 'Circuit.sysml', 'handoff.json'))
        self.pin_export = self.circuit and d.access.allowed(actor, 'export', ELECTRONICS)
        if self.circuit:
            self.scope['pinReview'] = self.pin_export
        from ..workflows import local_home
        h=local_home()
        if not (self.record['summary'].get('board') and h and (h/'lab/manifest.json').is_file()):
            self.muted_tools.add('terminal')
        else:self.scope['terminalReview']=True

    def check(self):
        try:
            self.d.require(self.actor, 'export', self.p)
            if self.pin_export:
                self.d.require(self.actor, 'export', ELECTRONICS)
            with self.d.v.db() as db:
                current = branch(db, self.p, self.b)
                demand(current['head'] == self.r and (current['state'] == 'open') == self.open,
                       '所选方案已更新。')
        except (PermissionError, ValueError) as exc:
            raise Problem('source.stale', 'scope changed') from exc

    def targets(self, data):
        """Extract navigation from cited local receipts only, never from generated text."""
        selected = {}
        for payload in data:
            rows = [payload]
            for collection in ('changes', 'rows', 'connections', 'ports', 'checks'):
                items = payload.get(collection)
                # The same label can denote a count in an overview and a
                # collection in the graph. Only concrete rows identify objects.
                if isinstance(items, list):
                    rows.extend(item for item in items if isinstance(item, dict))
            for row in rows:
                names = ('key', 'source', 'target', 'other', 'via','machine','sourceKey','targetKey','current','path')
                if 'source' in row and 'target' in row:
                    names += ('name',)
                for field in names:
                    key = row.get(field)
                    if isinstance(key, str) and key in self.objects:
                        selected[key] = fields(self.objects[key], 'key file line kind')
                        if len(selected) >= 24:
                            return list(selected.values())
        return list(selected.values())

    @tool
    def overview(self):
        """查询当前模型、授权范围、归网覆盖、检查状态。blockedReasons 为独立阻断理由数，不等于失败规则数。"""
        s = self.record['summary']
        package_page = bounded(self.index['packages'], 25, limit=3500)
        return result(dict(fields(s, 'models objects connections parameters unresolved warnings errors'),
                           **scope_summary(s), **self.scope, packages=package_page['rows'],
                           packagesPartial=package_page['partial'],
                           boardCoverage=(s.get('board') or {}).get('coverage')))

    @tool
    def locate(self, query: Name, offset: Offset = 0):
        """按声明限定名或名称片段查对象、归属和行号。重名须消歧。分页请把 next 填入 offset。"""
        rows = [fields(x, 'key kind owner file line ambiguous') for x in self.index['objects']
                if matches(query, x, 'key name')]
        return result(bounded(rows, offset=offset))

    @tool
    def parameters(self, query: Filter = '', offset: Offset = 0):
        """查参数声明值、类型、单位、位置。query 筛选名称，editable 代表可定位，写入另受权限和分支限制。"""
        rows = [fields(x, 'key value unit type file line editable') for x in self.index['parameters']
                if matches(query, x, 'key name')]
        return result(bounded(rows, 30, offset))

    @tool
    def topology(self, key: Name, offset: Offset = 0, section: Literal['connections','ports'] = 'connections'):
        """按 locate 的唯一限定名查互连图。connections 查边，ports 查显式端口及直接关联边数。
        total 是匹配边数，members 是直接子节点数，coverage 按端口统计，noEdge 仅表示图内无边，
        unmapped 表示无法映射，incomplete 表示有边缺端点依据。端点顺序不代表信号方向。
        partial 仅指当前分区本页不完整，保持 key 和 section，用 next 作为 offset 继续，omitted 为遗漏数。"""
        try:
            links = self.d.panel.neighborhood(self.actor, self.p, self.r, self.index, key,
                                              offset=offset, section=section)
        except TopologyError as exc:
            raise Problem(exc.code, str(exc)) from exc
        except ValueError as exc:
            raise Problem('model.unresolved', 'locate a unique object in the interconnection view') from exc
        return result(links)

    @tool
    def impact(self, key: Name, offset: Offset = 0):
        """按完整限定名追踪依赖、复核候选和定位上下文。candidate 需要复核，context 只供定位。"""
        try:
            trail = self.d.trace(self.actor, self.p, self.r, key)
        except ValueError as exc:
            raise Problem('model.unresolved', 'check qualified name') from exc
        return result(bounded([fields(x, 'key file line via basis distance reason status')
                               for x in trail], offset=offset))

    @tool
    def checks(self, query: Filter = '', offset: Offset = 0):
        """查询数值、板级接口、归网规则及未通过的模型约束。可按对象、规则、状态筛选。无实物签核。
        statusCounts 仅统计数值和接口判据。board 含汇总状态，不能重复相加。
        有 shift 时，rhsRaw 是右侧字段原值，right = rhsRaw + shift 为实际比较值。不可重复加减。"""
        s = self.record['summary']
        rows = list(check_rows(s))
        rows.sort(key=lambda x: x.get('status') == 'holds')
        filtered = [x for x in rows if matches(query, x, 'key name label other status detail kind layout record parts terms')]
        counts = {kind: dict(Counter(x.get('status', 'unknown') for x in rows if x['kind'] == kind))
                  for kind in ('numeric', 'interface', 'board', 'native')}
        return result(dict(bounded(filtered, offset=offset, limit=7900),
                           statusCounts=dict(Counter(counts['numeric']) + Counter(counts['interface'])),
                           byKind=counts, basis='saved_version_checks',
                           nativeDetailsLimited=(s['native'].get('undecided', 0) +
                                                 s['native'].get('violated', 0)) >
                                                len(s['native'].get('invalid', [])),
                           **scope_summary(s)))

    @tool
    def board(self, query: Filter = '', layout: Filter = '', offset: Offset = 0):
        """核对已配对原件的归网记录。按网络、器件位号或记录筛选。layout 为完整的版图名称。
        器件交接包支持逐脚复核。net:网络名 或 pin:位号.脚号 是精确匹配，open: 只查明确留空。
        同名网络和未绑定版图不证明跨板实物连通。direct 为双端，branch 是分支记录，unmapped 表示没有模型连接。"""
        if self.circuit:
            return self._pins(query, layout, offset)
        pair = board_pair(self.record['files'])
        require(bool(pair), 'model.no_board', 'no paired layout')
        if self._board is None:
            try:
                self._board = self.d.inspect_board(self.actor, self.p, self.r)
            except ValueError as exc:
                raise Problem('model.unverified_board', 'unverified layout') from exc
        data = self._board
        boards = {x['key']: x for x in data['boards']}
        layout = layout.strip().casefold()
        selected = [k for k, v in boards.items() if not layout or v['name'].casefold() == layout]
        require(not layout or len(selected) == 1, 'model.unknown_layout', 'select a unique layout')
        object_at = {}
        for link in self.index['links']:
            if link['file'] == pair[1]:
                object_at.setdefault(link['line'], []).append(link['key'])
        rows = []
        for src in (*data['traces'], *data.get('unmapped', [])):
            key = src['board']
            if key not in selected or not matches(query, src, 'net endpoints records net_record'):
                continue
            row = fields(src, 'line net net_record endpoints reason same_name_boards pads')
            row.update(layout=boards[key]['name'], assigned=boards[key]['assigned'],
                       kind=src.get('kind', 'unmapped'), records=src['records'][:20],
                       partialRecords=len(src['records']) > 20)
            if src.get('line'):
                row['file'] = pair[1]
                links = object_at.get(src['line'], [])
                if len(links) == 1:
                    row['key'] = links[0]
            rows.append(row)
        layouts = [fields(v, 'name assigned connections networks total_nets') for v in boards.values()]
        page = bounded(layouts, 20, limit=2300)
        return result(dict(bounded(rows, 18, offset, limit=8300),
                           layouts=page['rows'], layoutsPartial=page['partial'],
                           sameNameNets=data.get('same_name_nets'), coverage=data['coverage'],
                           basis='reread_paired_files',
                           physicalSignoff=False))

    @tool
    def terminal(self, layout: Name, ref: Name, pin: Name, offset: Offset=0):
        """按 board 中完整的版图 name、器件位号 ref 和原引脚号 pin 复读本版原件。
        原理图实例、封装、焊盘与网络分层核对。本端 verified 不表示对端原理图或实物已核实。
        多实例须另行取证。peer.verified 仅指版图记录。对端分页传 next 到 offset。"""
        from ..terminal_review import inspect
        matches=[v for v in self.record['summary']['board']['boards'] if v['name']==layout]
        require(len(matches)==1,'model.unknown_layout','use a unique layout')
        try:
            x=inspect(self.d,self.actor,self.p,self.b,self.r,matches[0]['key'],ref,pin,offset=offset)
        except PermissionError as exc:
            raise Problem('model.permission','no access') from exc
        except (OSError,ValueError) as exc:
            raise Problem('model.terminal','check layout, pin and availability') from exc
        proof=bounded([fields(row,'kind line label') for row in x['proofs']],30,limit=3000)
        peers=bounded([fields(t,'ref pin line verified placement placementDetail') for t in x['peers']],12,limit=5800)
        taken=len(peers['rows'])
        return result(dict(basis='terminal_review',layout=layout,physicalSignoff=False,
            **fields(x,'ref pin status reason detail net netLine placement pads padCount verifiedPaths total offset notice'),
            records=proof['rows'],recordsPartial=proof['partial'],peers=peers['rows'],
            next=offset+taken if offset+taken<x['total'] and taken else None,partial=taken!=x['total']))

    def _pins(self, query, layout, offset):
        from ..circuit_binding import validate
        require(self.pin_export, 'model.permission', 'separate board evidence permission required')
        try:
            self.d.require(self.actor, 'export', ELECTRONICS)
            if self._board is None:
                self._board = validate(self.d, self.actor, self.p, self.b, self.r)
            self.d.require(self.actor, 'export', ELECTRONICS)
        except PermissionError as exc:
            raise Problem('model.permission', 'board evidence permission required') from exc
        except (OSError, ValueError) as exc:
            raise Problem('model.unverified_board', 'handoff could not be verified') from exc
        x = self._board
        name = x['board']['name']
        require(not layout.strip() or name.casefold() == layout.strip().casefold(), 'model.unknown_layout', 'unknown board')
        term, _, exact = query.strip().partition(':')
        mode, exact = term.casefold(), exact.strip().casefold()
        rows = []
        for pin in (*x['rows'], *x['openPins']):
            if ':' in query and mode in ('net', 'pin', 'open'):
                if mode == 'open':
                    if not pin.get('intentionallyOpen') or exact:
                        continue
                elif not exact or str(pin.get(mode) or '').casefold() != exact:
                    continue
            elif not matches(query, pin, 'pin label nominal net path ref pad'):
                continue
            item = fields(pin, 'pin label nominal net file line physicalLine pad intentionallyOpen portLine')
            item['key'] = pin['path']
            if pin.get('endpoints'):
                src, dst = pin['endpoints']
                item.update(source='Circuit::' + '::'.join(src), target='Circuit::' + '::'.join(dst))
            rows.append(item)
        diags = bounded([fields(v, 'label measured unit limit') for v in (x.get('diagnostics') or [])], 5, limit=1200)
        return result(dict(bounded(rows, 18, offset, limit=8050), layout=name[:150], physicalSignoff=False,
                           basis='verified_pin_binding', crossChecked=x['sharedStatus'], pins=x['pads'],
                           linked=x['links'], nets=x['nets'], explicitlyOpen=len(x['openPins']),
                           diagnostics=diags['rows'], diagnosticsPartial=diags['partial'],
                           **fields(x['source'], 'checksVerified labVerified')))

    def _simulate(self, changes):
        require(not self.is_main and self.open, 'model.branch', 'first create an editable branch')
        # Reject a mixed-scope request before loading any original file or
        # classifying protected parameters. The core checks the same grant again.
        require(self.d.access.allowed(self.actor, 'edit', self.p, sorted(changes)),
                'model.permission', 'restricted area')
        source = param_map(self.index)
        require(all(key in source and source[key]['editable'] for key in changes),
                'model.unresolved', 'locate editable parameters')
        require(all(source[key]['value'] != val for key, val in changes.items()),
                'model.unchanged', 'exclude unchanged literals')
        try:
            draft = self.d.preview(self.actor, self.p, self.b, self.r, 'parameters',
                                   dict(changes=changes), simulate=True)
        except PermissionError as exc:
            raise Problem('model.permission', 'restricted area') from exc
        except ValueError as exc:
            raise Problem('model.preview', 'check branch, values and unit') from exc
        s = draft['summary']
        related = [x for x in s['rules'] if x['key'] in changes or x['other'] in changes or
                   any(t['key'] in changes for t in x.get('terms',[]))]
        related.sort(key=lambda x: x['status'] == 'holds')
        page = bounded(related, 12, limit=3500)
        data = dict(changes=draft['delta']['parameters'], checks=page['rows'],
                    checksPartial=page['partial'], affectedChecks=page['total'],
                    blocked=not s['checkable'], candidates=draft['impact']['candidates'],
                    limited=draft['impact']['limited'], saved=False, **scope_summary(s))
        if 'register' in draft:
            data['sourceRows']=bounded(draft['register']['rows'],12,limit=2100)
        return result(data, 'preview', changes=changes)

    @tool
    def preview(self, key: Name, value: LiteralNumber):
        """用户明确要求时，预演单个可编辑十进制数值字面量。只在独立方案中计算，不保存。"""
        return self._simulate({key: value})

    @tool
    def preview_many(self, changes: Annotated[list[ProposedNumber], Field(min_length=2, max_length=12)]):
        """用户明确要求时在同一副本中联合预演 2 至 12 项参数。每项填完整 key 和新值字符串 value。
        先读 parameters，禁止重复项、未改变项和附带单位。只算联合结果，不保存。"""
        proposed = {item.key: item.value for item in changes}
        require(len(changes) == len(proposed), 'model.duplicate', 'duplicate key')
        return self._simulate(proposed)


class Comparison(Project):
    """Only constructed if the user supplied a concrete baseline from the same project."""

    def _local_diff(self):
        """Use the same indexes, paired originals and impact calculus as Desk.compare.

        The assistant never consumes textual diffs, submitted files or repository
        synchronization results. Skip those expensive operations entirely here.
        """
        from ..desk import board_compare
        self.check()
        self.d.require(self.actor, 'read', self.p)
        with self.d.v.db() as db:
            prior = revision(db, self.p, self.base)
            current = revision(db, self.p, self.r)
        demand(prior['number'] == self.base_rev and current['idx'] == self.record['idx']
               and current['files'] == self.record['files'], '比较版本已变化。')
        old = self.d.v.raw(prior)
        new = self.d.v.raw(current)
        previous = self.d.v.index(prior)
        self.check()
        change = delta(previous, self.index, old, new, details=False)
        try:
            board = board_compare(old, new)
        except ValueError:
            board = dict(notice='not comparable', changes=[])
        effects = impact(self.d.engine, self.index, change, before=previous)
        self.check()
        return dict(base=prior['number'], target=current['number'], delta=change,
                    board=board, impact=effects, checksBefore=prior['summary'], summary=current['summary'])

    @tool
    def difference(self, query: Filter = '', offset: Offset = 0):
        """比较本轮明确授权的基准版到当前版。按参数、连接、网络、对象或文件名过滤。
        仅核对本机已验索引与快照，不做原生仓库同步。before 属于基准，after 属于当前。
        changesLimited 为真时，未列出的差异仍需在工作台复核。同名声明差异不证明器件物理变更。"""
        require(bool(self.base), 'model.no_base', 'comparison scope not authorized')
        if self._comparison is None:
            try:
                self._comparison = self._local_diff()
            except ValueError as exc:
                raise Problem('model.compare', 'cannot verify comparison') from exc
        diff = self._comparison
        d = diff['delta']
        bd = diff.get('board') or {}
        rows = [dict(item, kind='parameter') for item in d['parameters']]
        for item in bd.get('changes', []):
            rows.append(dict(fields(item, 'board_name net line net_record before after record_before record_after'),
                             kind='wiring'))
        for kind, items in [('connectionAdded', d['addLinks']), ('connectionRemoved', d['removeLinks'])]:
            rows.extend(dict(kind=kind, key=k, source=src, target=dst) for k, src, dst in items)
        for kind, items in [('added', d['addObjects']), ('removed', d['removeObjects'])]:
            rows.extend(dict(kind=kind, key=k) for k in items)
        for item in d['files']:
            rows.append(dict(kind='file', file=item['name'], role=item['role'],
                             change='created' if item['before'] is None else
                                    'deleted' if item['after'] is None else 'modified'))
        matched = [item for item in rows if matches(query, item,
                   'key file role kind source target before after board_name net net_record record_before record_after')]
        limited = any(d[n] > len(d[k]) for n, k in (
            ('connectionsAdded', 'addLinks'), ('connectionsRemoved', 'removeLinks'),
            ('added', 'addObjects'), ('removed', 'removeObjects')))
        totals = fields(d, 'added removed connectionsAdded connectionsRemoved')
        totals.update(files=len(d['files']), parameters=len(d['parameters']),
                      wiring=bd.get('changed_connections'), unchangedWiring=bd.get('unchanged_connections'))
        return result(dict(bounded(matched, offset=offset, limit=8500), counts=totals,
                           baseVersion=diff['base'], version=diff['target'],
                           basis='local_indexes_and_verified_snapshots', nativeSyncChecked=False,
                           changesLimited=limited, before=interface_status(diff['checksBefore']),
                           after=scope_summary(diff['summary']),
                           wiringUnavailable=bool(bd.get('notice') and 'changed_connections' not in bd),
                           limitedImpact=diff['impact']['limited'], candidates=diff['impact']['candidates']))

