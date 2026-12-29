"""Bounded, revision-local projection of an existing interconnection view.

Membership uses the two actual containment trees. A name prefix is insufficient
evidence of ownership, and a declaration missing from the view is not an open pin.
"""
from collections import Counter, defaultdict
import json

from ..kernel import packed
from .agent.contract import MAX_RESULT


class TopologyError(ValueError):
    """Safe reason for the external reader and a typed code for the assistant."""
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def declaration(objects, key, section, offset):
    if (type(key) is not str or not 1 <= len(key) <= 640 or
            section not in ('connections', 'ports') or
            type(offset) is not int or not 0 <= offset <= 10_000_000):
        raise TopologyError('agent.arguments', '请检查对象限定名、查询范围和分页位置。')
    hits = [x for x in objects if x.get('key') == key or x.get('qualified') == key]
    if not hits:
        raise TopologyError('model.object_missing', '本版未找到对象，请用 locate 核对完整限定名。')
    if len(hits) != 1 or hits[0].get('ambiguous'):
        raise TopologyError('model.object_ambiguous', '对象重名，请用 locate 核对归属与位置，不能自动选择。')
    return hits[0]


def _descendants(rows, root, child, parent):
    children = defaultdict(list)
    for row in rows:
        if row.get(parent) is not None:
            children[row[parent]].append(row[child])
    seen = set()
    pending = [root]
    while pending:
        ident = pending.pop()
        if ident not in seen:
            seen.add(ident)
            pending.extend(children.get(ident, ()))
    return seen


def _name(name):
    # Renderers may add quotes around a segment. Keep embedded apostrophes.
    return '::'.join(p[1:-1] if len(p) >= 2 and p[0] == p[-1] == "'" else p
                     for p in (name or '').split('::'))


def _page(data, rows, section, offset):
    """Never silently truncate a name. An oversized row must not block later rows."""
    data.update(section=section, sectionTotal=len(rows), offset=offset)
    limit = min(9000, MAX_RESULT - len(packed(data).encode()) - 192)
    page = []
    used = omitted = 0
    reason = None
    for row in rows[offset:offset+24]:
        size = len(json.dumps(row, ensure_ascii=False).encode()) + 1
        if size > limit:
            row = dict(omitted=True, reason='oversize')
            size = len(packed(row).encode()) + 1
        if used + size > limit:
            reason = 'bytes'
            break
        used += size
        omitted += int(bool(row.get('omitted')))
        page.append(row)
    end = offset + len(page)
    more = end < len(rows)
    if more and not page:
        raise TopologyError('agent.result', '回执过大，请缩小查询范围。')
    if more:
        reason = reason or 'rows'
    elif omitted:
        reason = 'oversize'
    elif offset:
        reason = 'offset'
    data[section] = page
    data.update(returned=len(page), next=end if more else None, limitReason=reason,
                partial=bool(offset or more or omitted), omitted=omitted)
    return data


def neighborhood(doc, objects, key, section, offset):
    graph = doc['graph']
    nodes = graph['nodes']
    by_id = {n['id']: n for n in nodes}
    if len(by_id) != len(nodes):
        raise TopologyError('model.view_ambiguous', '互连图节点标识重复，请核对图面。')
    lookup = defaultdict(list)
    for node in nodes:
        lookup[((node.get('origin') or {}).get('file'), _name(node.get('fqn')))].append(node)
    names = Counter((x.get('file'), _name(x['key'])) for x in objects)
    identity = (doc['file'], _name(key))
    hits = lookup.get(identity, ())
    if not hits:
        raise TopologyError('model.view_missing', '对象已定位，但未映射到互连图。请核对文件和图面范围。')
    if len(hits) != 1 or names[identity] != 1:
        raise TopologyError('model.view_ambiguous', '对象在互连图中无法唯一映射，请核对图面位置。')
    target = hits[0]['id']
    subtree = _descendants(nodes, target, 'id', 'parent')
    declarations = _descendants(objects, key, 'key', 'owner')

    def endpoint(ident):
        node = by_id.get(ident, {})
        return node.get('fqn') or node.get('name') or ''

    counts = Counter()
    incomplete = Counter()
    connections = []
    for edge in graph['edges']:
        left, right = edge.get('from'), edge.get('to')
        if left not in subtree and right not in subtree:
            continue
        origin = edge.get('origin') or {}
        entry = dict(name=edge.get('fqn') or edge.get('label') or '', kind=edge.get('kind'),
                     source=endpoint(left), target=endpoint(right), file=origin.get('file', ''),
                     line=origin.get('range', {}).get('start', {}).get('line', -1) + 1)
        # Count an edge once at each port, including for a self-loop.
        counts.update({left, right})
        if left not in by_id or right not in by_id or not entry['source'] or not entry['target']:
            entry['incomplete'] = True
            incomplete.update({left, right})
        if 'trace' in edge:
            entry['net'] = edge['trace']['net']
        connections.append(entry)

    ports = []
    coverage = dict(declared=0, connected=0, noEdge=0, unmapped=0, incomplete=0)
    for port in objects:
        if (port['key'] not in declarations or
                not (port.get('kind') == 'port' or port.get('metaclass') == 'PortUsage')):
            continue
        identity = (port.get('file'), _name(port['key']))
        matches = lookup.get(identity, ())
        status, count = 'unmapped', None
        if (not port.get('ambiguous') and names[identity] == 1 and len(matches) == 1
                and matches[0]['id'] in subtree and matches[0].get('kind', 'port') == 'port'):
            ident = matches[0]['id']
            count = counts[ident]
            status = 'incomplete' if incomplete[ident] else 'connected' if count else 'noEdge'
        coverage['declared'] += 1
        coverage[status] += 1
        ports.append(dict(key=port['key'], file=port.get('file', ''), line=port.get('line', 0),
                          status=status, edgeCount=count))

    data = dict(key=key, file=doc['file'], view=doc['view'], total=len(connections),
                members=sum(n.get('parent') == target for n in nodes), coverage=coverage,
                scope='当前文件互连图中对象及下属节点的关联边。仅核对本版索引中该对象及下属的显式端口，图内无边不证明实物未接。')
    # Source order stays stable if the renderer changes traversal order on a cache miss.
    if section == 'ports':
        ports.sort(key=lambda p: (p['file'], p['line'], p['key']))
        return _page(data, ports, section, offset)
    connections.sort(key=lambda e: (e['file'], e['line'], e['name'], e['source'], e['target'],
                                    e['kind'] or '', e.get('net', '')))
    return _page(data, connections, section, offset)
