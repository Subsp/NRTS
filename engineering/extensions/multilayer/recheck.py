"""Rebuild contacts and check physical copper without reading the first check's verdict."""
import math

from .audit import audit
from .input import check, unique_json
from .knowledge import K
from .parts import actual_pads, bounds, networks
from .stackup import summary
from .via import length
from .workflow import base_report, context, digest, save


def finite(values):
    check(all(type(n) in (int, float) and math.isfinite(n) and abs(n) < 1e6 for n in values),
          'dimension', '存在非有限数值或坐标超限。')


def verify(design, revision, packet):
    check(type(packet) is dict and set(packet) == {'board', 'modelHash', 'knowledgeId'}
          and packet['modelHash'] == revision and packet['knowledgeId'] == K.id,
          'binding', '板图与模型或知识摘要不一致。')
    board = packet['board']
    check(type(board) is dict and not {'filledPlanes', 'planeBuild'}.intersection(board),
          'format', '此入口只接收未铺铜的布线试片。')
    poses = board['placed']
    check(set(poses) == {p['ref'] for p in design['parts']}, 'poses', '器件集合改变。')
    for x, y, r in poses.values():
        finite((x, y))
        check(type(r) is int and r in (0, 90, 180, 270), 'rotation', '器件转角不受支持。')
    pads = actual_pads(design['parts'], poses)
    boxes = {p['ref']: list(bounds(p, poses[p['ref']])) for p in design['parts']}
    check(pads == board['pads'] and boxes == board['boxes'], 'pads', '焊盘或器件外框无法从模型重建。')
    route = board['routing']
    check(route['knowledgeId'] == K.id and route['failed'] == [] and board['stackup'] == summary(design),
          'metadata', '存在布线失败记录或层叠不一致。')
    nets = networks(design['parts'])
    for key, dims in (('tracks', ('x1', 'y1', 'x2', 'y2', 'width')), ('vias', ('x', 'y', 'diameter', 'drill'))):
        check(type(board[key]) is list and len(board[key]) <= 60000, 'size', '布线记录超限。')
        for rec in board[key]:
            check(type(rec) is dict and rec['net'] in nets, 'net', '发现未知网络。')
            finite(rec[k] for k in dims)
            if key == 'tracks':
                check(set(rec) == {*dims, 'net', 'layer'} and rec['width'] > 0 and type(rec['layer']) is int,
                      'segment', '走线字段异常。')
            else:
                check(set(rec) == {*dims, 'net'} and 0 < rec['drill'] < rec['diameter'], 'drill', '过孔字段异常。')
    measured = audit(design, board)
    finite([route['length']])
    check(measured['ok'], 'geometry', '独立几何复核发现问题。', measured['findings'][:20])
    check(abs(length(board) - route['length']) <= 0.000051, 'length', '走线总长与逐段复算不一致。')
    return measured


def recheck(folder, raw, design, source, path):
    check(path.stat().st_size <= 16 * 1024 ** 2, 'size', '板图文件过大。')
    blob = path.read_bytes()
    packet = unique_json(blob, limit=16 * 1024 ** 2)
    view = context(design, source)
    report = base_report(raw, design, view)
    measured = verify(design, view['revision'], packet)
    K.check_pinned()
    report.update(status='rechecked', geometry='passed', connected=measured['connected'],
                  planes=measured['planes']['state'], boardHash=digest(blob), vias=measured['vias'],
                  tracks=measured['tracks'], lengthMm=round(length(packet['board']), 4))
    save(folder, 'geometry.json', measured)
    save(folder, 'report.json', report)
    return report
