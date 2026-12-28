"""Local single-request verifier. Only the immutable archive copy in the working directory is read."""
from __future__ import annotations

from pathlib import Path
import json
import runpy
import sys

_LIMIT = 12
_NAMES = {
    'board': '版图所属板卡', 'layout': '版图器件与放置标识', 'sheet': '原理图器件',
    'placement': '原理图放置标识', 'library': '器件库符号与封装',
    'pin': '原理图符号引脚', 'number': '引脚编号', 'footprint': '封装焊盘',
    'pad': '版图焊盘分配', 'net': '版图网络声明',
}


def _quote(data, evidence):
    """Reopen only locations produced by the verified reader. Never trust browser coordinates."""
    from nrts.native_quote import _records
    from nrts.kernel import require

    anchors = {}
    for field, proof in evidence:
        anchors.setdefault((proof['archive'], proof['line']), (field, proof))
    original = _records(data, list(anchors))
    rows = []
    for address, (field, proof) in anchors.items():
        scope, header, _, text = original[address]
        require(scope == (proof['scope'], proof['uuid']) and header.get('id', '') == proof['record']
                and header.get('ticket') == proof['ticket']
                and (not proof.get('kind') or header.get('type') == proof['kind']),
                'source.locator', 'different terminal evidence')
        rows.append(dict(kind=field, label=_NAMES[field], line=proof['line'],
                         text=text[:480], truncated=len(text) > 480))
    return rows


def _trace(req, lib, data):
    from nrts import placement, terminal_trace, net_segments
    from nrts.kernel import digest, require

    w = lib.workspace(lib.default)
    rev, state = w.read()
    require(len(state['bindings']) == 1, 'source.stale', 'one input required')
    doc, binding = next(iter(state['bindings'].items()))
    sha = digest(data)
    require(sha == req['archiveSha'] == binding['sha256'] and binding['ext'] == '.epro2',
            'source.stale', 'different input')
    reader = placement.Reader(lib, lib.default)
    _, reopened, index = reader._open(w, rev, doc, sha)
    require(reopened == data, 'source.stale', 'different original')
    matches = [v for v in index.items.values() if v['nativeKey'] == ['PCB', req['board'], req['component']]]
    evidence = []
    report = dict(net='', netLine=None, peers=[], total=0, next=None, pads=[], model='', symbol='', footprint='',
                  issues=0, netState='', placement='', verifiedPaths=0, padCount=0)

    def finish(status, reason=''):
        report.update(status=status, reason=reason, proofs=_quote(data, evidence))
        terminal_trace._finish(reader, w, state, rev, doc, sha)
        return report

    if len(matches) != 1:
        return finish('unresolved', 'missing_component')
    layout = matches[0]
    evidence.append(('layout', layout['proofs']['placement']))
    if layout['ref'] != req['ref']:
        return finish('unresolved', 'designation_mismatch')
    chain = layout['chain']
    if (len(chain) != 2 or chain[1]['kind'] != 'BOARD' or chain[1]['id'] != layout['board']
            or not chain[0]['parentFact'] or chain[1]['uuid'] != req['parent']):
        return finish('unresolved', 'missing_board')
    evidence.extend(('board', row) for row in chain[0]['parents'])
    check = index.assess(layout['id'])
    if check['alignment'] != 'corroborated':
        return finish('unresolved', check['reason'])
    sheet = check['peer']
    report.update(model=check['library'].get('model') or '', placement=layout['placementKey'],
                  symbol=check['library']['symbol'], footprint=check['library']['footprint'])
    evidence.extend([('sheet', sheet['proofs']['placement']), ('placement', sheet['proofs']['key']),
                     ('library', check['library']['proof'])])
    args = reader, w, rev, doc, sha, layout['member'], layout['id']
    _, _, _, _, review = terminal_trace._open(*args)
    paths = [row for row in review['rows'] if row['number'] == req['pin']]
    if not paths:
        return finish('unresolved', 'missing_pin')
    if len(paths) > 16:
        return finish('unresolved', 'pin_limit')
    for row in paths:
        evidence.extend(row['proofs'].items())
        assignment = row['proofs'].get('pad')
        if assignment:
            report['pads'].append(assignment['line'])
    report.update(verifiedPaths=sum(row['status'] == 'verified' for row in paths),
                  padCount=len(report['pads']))
    failed = [row for row in paths if row['status'] != 'verified']
    if failed:
        fault = next((row for row in failed if row['status'] == 'conflict'), failed[0])
        return finish('unresolved' if fault['status'] == 'unverified' else fault['status'],
                      fault['reason'] or 'unverified')
    if len({p['sheetPin'] for p in paths}) != 1 or len({p['net'] for p in paths}) != 1:
        return finish('conflict', 'competing_nets')
    _, graph = net_segments._read(*args, None)
    contacts = [v for v in graph.contacts.get(layout['id'], ()) if v['number'] == req['pin']]
    require(len(paths) == len(contacts) and all(v['verified'] for v in contacts)
            and {(r['layoutPin'], r['pad'], r['net']) for r in paths}
            == {(v['pin'], v['pad'], v['net']) for v in contacts},
            'placement.snapshot', 'layout contacts disagree')
    net = graph.nets[paths[0]['net']]
    report.update(net=net['name'], netLine=net['line'], netState=net['state'], issues=net['issues'])
    peers = []
    for owner, points in graph.contacts.items():
        if owner == layout['id']:
            continue
        for point in points:
            if point['net'] != net['id']:
                continue
            part = index.items[owner]
            require(part['member'] == layout['member'], 'placement.snapshot', 'different layout')
            peers.append(dict(ref=part['ref'] or '', component=part['nativeKey'][-1], pin=point['number'] or '',
                              line=point['line'], verified=point['verified'], reason=point['reason'] or '',
                              placement=index.assess(owner)['reason'] or 'corroborated'))
    peers.sort(key=lambda x: x['line'])
    offset = req['offset']
    end = offset + _LIMIT
    report.update(peers=peers[offset:end], total=len(peers), next=end if len(peers) > end else None)
    if net['state'] == 'incomplete':
        return finish('partial', 'incomplete_net')
    if net['state'] != 'group' or not peers:
        return finish('partial', 'single')
    return finish('verified')


_stage='startup'

def main():
    global _stage
    # Loading nrts before activate() would select the workbench package instead of the legacy verifier.
    runpy.run_path(str(Path(__file__).with_name('lab_runner.py')))['activate'](reader=True)
    from nrts.launcher import prepare
    from nrts.kernel import digest, require

    _stage='source'
    here = Path.cwd()
    req = json.loads(sys.stdin.buffer.read(16384))
    src = here / 'input'
    data = (src / 'board.epro2').read_bytes()
    require(digest(data) == req['archiveSha'], 'source.stale', 'immutable input changed')
    work = here / 'work'
    work.mkdir()
    _stage='prepare'
    lib = prepare(src, work)
    key = lib.default
    revision = lib.workspace(key).read()[0]
    _stage='import'
    ticket = lib.request(key, 'library_preview', dict(kind='directory', base=revision))
    lib.request(key, 'library_confirm', dict(ticket=ticket['ticket']))
    _stage='trace'
    print(json.dumps(_trace(req, lib, data), ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Only stable categories are allowed to cross the subprocess boundary.
        kind='memory' if isinstance(error,MemoryError) else 'io' if isinstance(error,OSError) else 'check'
        print(json.dumps(dict(stage=_stage,error=kind)))
        sys.exit(2)
