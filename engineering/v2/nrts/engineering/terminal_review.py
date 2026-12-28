"""Read-only, revision-scoped investigation of a terminal on a paired board."""
from __future__ import annotations

import json
from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from .board import _load
from .model import board_pair
from .vault import demand, fresh, revision
from .workflows import local_home

_BUSY = threading.BoundedSemaphore(1)
_NOTICE = ('仅核对所选版图的设计记录。对端列出同网焊盘，原理图实例须分别核实。'
           '未确认信号方向、铜箔连续性、实物导通或跨板连接。')
_REASONS = {
    '': '所选引脚的原理图、封装、焊盘和版图网络已核对。',
    'missing_component': '未找到唯一的版图器件。',
    'missing_board': '这张版图没有明确的板卡归属，无法核对原理图实例。',
    'missing_key': '缺少原理图与版图共用的放置标识。',
    'ambiguous_key': '器件的放置标识不唯一。',
    'multiple_occurrences': '同一放置标识对应多个原理图或版图实例，不能选定唯一器件。',
    'no_peer': '缺少与版图器件匹配的原理图实例。',
    'designation_mismatch': '原理图和版图的位号不一致。',
    'device_mismatch': '原理图与版图的器件库标识不一致。',
    'library_mismatch': '器件库的符号与封装对应关系缺失或不一致。',
    'missing_pin': '没有找到编号完全一致的原理图引脚。',
    'missing_number': '原理图引脚缺少有效编号。',
    'ambiguous_pin': '符号单元或引脚编号存在歧义。',
    'missing_layout_pin': '版图缺少唯一的符号引脚映射。',
    'different_symbol_pin': '原理图与版图引用的符号引脚不同。',
    'pin_limit': '同号焊盘超过 16 个，请先检查原件中的映射关系。',
    'missing_pad': '未找到能与该引脚核对的封装焊盘。',
    'unassigned_pad': '原件已登记焊盘，但未给该焊盘分配网络。',
    'undeclared_net': '已登记焊盘的网络名称，但找不到对应网络声明。',
    'incomplete_group': '同号焊盘的映射不完整。',
    'competing_nets': '同一引脚的不同焊盘指向多个网络。',
    'incomplete_net': '所选引脚已核对，该网络仍有无法确认的焊盘记录。',
    'single': '所选引脚已核对，未找到同一网络上的其他器件。',
}


def _snapshot(d, a, p, b, r):
    d.require(a, 'read', p)
    with d.v.db() as db:
        fresh(db, p, b, r)
        rev = revision(db, p, r)
    names = board_pair(rev['files'])
    demand(names, '请先打开含单一电路原件与 D00.sysml 审阅模型的工程。')
    return tuple(d.v.get(rev['files'][k]['sha']) for k in names)


def _target(source, board, ref, pin, record):
    demand(type(board) is str and board in source.layouts, '请明确选择当前工程中的一张版图。')
    layout = source.layouts[board]
    demand(type(ref) is str and type(pin) is str, '位号和引脚号需要保留原文，包括前导零。')
    if record is not None:
        demand(type(record) is int and record in layout.pads, '所选记录不属于当前版图。')
        pad = layout.pads[record]
        label = layout.designators.get(pad.component)
        demand(label and pad.terminal, '独立焊盘没有可追溯的位号和引脚。')
        demand((not ref or ref == label) and (not pin or pin == pad.terminal),
               '所选记录与位号或引脚不一致，请刷新后重选。')
        ref, pin = label, pad.terminal
    demand(all(0 < len(x) <= 128 and x == x.strip() and x.isprintable() for x in (ref, pin)),
           '请填写完整、区分大小写的位号和引脚号。')
    matches = [k for k, value in layout.designators.items() if ref == value and k in layout.component_lines]
    demand(len(matches) == 1, '该版图中位号不存在或对应多个器件，无法唯一定位。')
    return layout, matches[0], ref, pin


def _failure(result):
    phase='';hint='请检查本机工具和原件，再重读复核。'
    if result.returncode==2 and len(result.stdout)<=256:
        try:
            info=json.loads(result.stdout)
            phase={'startup':'核对本机组件','source':'重读原件','prepare':'建立临时工程',
                   'import':'导入原件','trace':'追查原理图与焊盘'}.get(info['stage'],'')
            hint={'memory':'本机内存不足，请稍后重试。','io':'读写被中断，请检查可用空间与访问权限。'}.get(info['error'],hint)
        except (ValueError,KeyError,TypeError):
            pass
    if result.returncode in (0xC0000017,0xC000012D,0xC000009A):
        hint='本机可用资源不足，请稍后重试。'
    tag='停在“'+phase+'”' if phase else '进程返回值 '+str(result.returncode)
    return '未能完成端子复核，'+tag+'。'+hint+' 本次不沿用旧结论。'


def _worker(d, archive, request):
    home = local_home()
    demand(home and (home / 'lab/manifest.json').is_file(), '未安装本机端子复核组件。')
    scratch = Path(os.environ.get('NRTS_STUDIO_SCRATCH', d.root / 'temp')).resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    # This directory receives only one immutable source copy, never credentials or a caller-supplied path.
    with tempfile.TemporaryDirectory(prefix='pin-', dir=scratch) as tmp:
        source = Path(tmp) / 'input'
        source.mkdir()
        (source / 'board.epro2').write_bytes(archive)
        env = {k: v for k, v in os.environ.items()
               if k.upper() in {'SYSTEMROOT', 'WINDIR', 'SYSTEMDRIVE', 'PATH', 'PATHEXT', 'COMSPEC', 'LANG'}}
        env.update(TEMP=tmp, TMP=tmp, NRTS_STUDIO_HOME=str(home),
                   NRTS_SYSML=str(d.tools / 'nrts/sysmlv2.exe'), NRTS_LIB=str(d.tools / 'nrts/library'),
                   SYSMLV2_CACHE_DIR=str(Path(tmp) / 'cache'), NRTS_STORAGE=str(Path(tmp) / 'local'),
                   RAYON_NUM_THREADS='1', OMP_NUM_THREADS='1')
        cmd = [sys.executable, '-I', '-B', '-X', 'utf8', str(Path(__file__).with_name('terminal_worker.py'))]
        try:
            result = subprocess.run(cmd, input=json.dumps(request).encode('utf8'), cwd=tmp, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired as exc:
            raise ValueError('端子复核超时，请稍后再试。') from exc
        except OSError as exc:
            raise ValueError('无法启动本机端子复核组件。') from exc
        if result.returncode != 0 or not 0 < len(result.stdout) <= 512 * 1024:
            raise ValueError(_failure(result))
        try:
            report = json.loads(result.stdout)
        except (ValueError, UnicodeError) as exc:
            raise ValueError('端子复核结果格式无效。') from exc
        demand(type(report) is dict and report.get('status') in ('verified', 'partial', 'unresolved', 'conflict'),
               '无法确认端子复核状态。')
        return report


def _crosscheck(layout, req, outcome):
    """Reconcile the two independent native readers using layout identity and original line numbers."""
    pin, part = req['pin'], req['component']
    pads = outcome['pads']
    known = sorted(p.line for p in layout.pads.values() if p.component == part and p.terminal == pin)
    demand(all(k in known for k in pads), '封装映射与当前版图的原件记录不同。')
    if outcome['net']:
        net = outcome['net']
        demand(net in layout.nets and layout.nets[net] == outcome['netLine'] and known
               and sorted(pads) == known and all(layout.pads[line].net == net for line in pads),
               '原件网络或同号焊盘的核对不一致。')
        for peer in outcome['peers']:
            row = layout.pads.get(peer['line'])
            demand(row and row.component != part and row.component == peer['component']
                   and row.net == net and row.terminal == peer['pin']
                   and layout.designators.get(row.component, '') == peer['ref'],
                   '同网对端与当前版图的原件记录不符。')
        if outcome['status'] == 'verified':
            expected = sorted(k for k in layout.members[net] if layout.pads[k].component != part)
            demand(outcome['total'] == len(expected) and expected and
                   [v['line'] for v in outcome['peers']] == expected[req['offset']:req['offset'] + 12],
                   '同网对端的范围与当前版图不一致。')
    else:
        demand(not outcome['peers'] and outcome['status'] != 'verified', '缺少网络依据，无法确认同网对端。')
    demand(req['offset'] == 0 or req['offset'] < outcome['total'], '所选对端页已超出当前结果。')


def _peer_quotes(source, peers, allowed):
    """Quote the already reconciled assignments, including peers with an ambiguous schematic."""
    remaining = {}
    for peer in peers:
        peer.update(text='', truncated=False)
        if allowed:
            remaining[peer['line']] = peer
    if not remaining:
        return
    for number, raw in enumerate(BytesIO(source.stream), 1):
        if number in remaining:
            text = raw.rstrip(b'\r\n').decode('utf8')
            remaining.pop(number).update(text=text[:480], truncated=len(text) > 480)
            if not remaining:
                return
    raise ValueError('未能复读同网对端的焊盘分配。')


def inspect(d, a, p, b, r, board, ref='', pin='', *, record=None, offset=0):
    """Inspect one exact occurrence on an open branch head. No files or evidence are committed."""
    start = time.monotonic()
    d.require(a, 'read', p)
    demand(type(offset) is int and 0 <= offset <= 250_000, '请指定有效的对端页。')
    demand(_BUSY.acquire(blocking=False), '已有端子复核在运行，请稍后重试。')
    try:
        archive, model = _snapshot(d, a, p, b, r)
        projection = _load(archive, model)
        layout, component, ref, pin = _target(projection.source, board, ref, pin, record)
        req = dict(board=board, component=component, parent=layout.parent, ref=ref, pin=pin,
                   archiveSha=projection.source.sha, offset=offset)
        report = _worker(d, archive, req)
        _crosscheck(layout, req, report)
        # Authorizations and head may have changed during a multi-second native import.
        demand(_snapshot(d, a, p, b, r) == (archive, model), '复核期间工程原件已改变，请刷新后重试。')
        can_quote = d.access.allowed(a, 'export', p)
        if not can_quote:
            for proof in report['proofs']:
                proof.update(text='', truncated=False)
        _peer_quotes(projection.source, report['peers'], can_quote)
        for peer in report['peers']:
            peer['placementDetail'] = ('对端器件实例已定位，引脚需另查。' if peer['placement'] == 'corroborated'
                                       else _REASONS.get(peer['placement'], '对端原理图实例待核实。'))
        d.require(a, 'read', p)
        return dict(**report, **req, project=p, branch=b, revision=r, layout=layout.title or layout.name,
                    modelSha=projection.sha, member=projection.source.member, quoted=can_quote,
                    detail=_REASONS.get(report['reason'], '现有依据不足，无法核对此端子。'),
                    elapsedMs=round((time.monotonic() - start) * 1000), notice=_NOTICE,
                    direction='unknown', physicalContinuity='unknown', crossed=False, readOnly=True)
    finally:
        _BUSY.release()
