"""Explore a one-via revision of a verified trace plan. Never mutate the baseline."""
from collections import defaultdict
from copy import deepcopy
from itertools import combinations
import math

from .audit import audit
from .input import check
from .knowledge import K

POLICY = K.ViaStudy.scope


def point(via):
    return via['x'], via['y']


def ends(track):
    return (track['x1'], track['y1']), (track['x2'], track['y2'])


def length(board):
    return math.fsum(math.dist(*ends(t)) for t in board['tracks'])


def proposals(board):
    """Identify a long, straight end that can slide away from a close, unrelated via."""
    joins = defaultdict(list)
    for index, track in enumerate(board['tracks']):
        a, b = ends(track)
        joins[track['net'], a].append((index, b, True))
        joins[track['net'], b].append((index, a, False))
    choices = []
    for i, j in combinations(range(len(board['vias'])), 2):
        p, q = (board['vias'][k] for k in (i, j))
        separation = math.dist(point(p), point(q))
        if p['net'] == q['net'] or separation >= POLICY.proposedPitch:
            continue
        for moving, fixed in ((i, j), (j, i)):
            via = board['vias'][moving]
            start, neighbor = point(via), point(board['vias'][fixed])
            lines = joins[via['net'], start]
            if len(lines) != 2:
                continue
            for (a, far, first), (b, other, _) in (lines, lines[::-1]):
                if board['tracks'][a]['layer'] == board['tracks'][b]['layer']:
                    continue
                dx, dy = (f - s for f, s in zip(far, start))
                size = math.hypot(dx, dy)
                if (dx and dy) or size <= POLICY.maxSlide:
                    continue
                # A continuation on the second foil may not double back over itself.
                ox, oy = (f - s for f, s in zip(other, start))
                if dx * oy == dy * ox and dx * ox + dy * oy > 0:
                    continue
                direction = dx / size, dy / size
                for k in range(1, steps() + 1):
                    target = shift(start, direction, k)
                    if math.dist(target, neighbor) >= POLICY.proposedPitch:
                        choices.append((k, separation, moving, fixed, a, b, first, direction))
                        break
    return sorted(choices)


def steps():
    check(0 < POLICY.slidePitch <= POLICY.maxSlide and POLICY.proposedPitch > 0
          and 1 <= POLICY.maxPairs <= 16, 'slidePolicy', '试移参数超限。')
    n = math.floor(POLICY.maxSlide / POLICY.slidePitch + 1e-9)
    check(1 <= n <= 64, 'slidePolicy', '试移步数超限。')
    return n


def shift(start, direction, k):
    return tuple(round(v + u * k * POLICY.slidePitch, 7) for v, u in zip(start, direction))


def change(board, proposal, k):
    _, _, moving, fixed, a, b, first, direction = proposal
    start = point(board['vias'][moving])
    x, y = shift(start, direction, k)
    # Even a single move invalidates all prior fill geometry and verification receipts.
    candidate = deepcopy({key: board[key] for key in (
        'placed', 'labels', 'placement', 'stackup', 'tracks', 'vias', 'pads', 'boxes', 'routing')})
    candidate['vias'][moving].update(x=x, y=y)
    candidate['tracks'][a].update(dict(x1=x, y1=y) if first else dict(x2=x, y2=y))
    candidate['tracks'].append(dict(board['tracks'][b], x1=x, y1=y, x2=start[0], y2=start[1]))
    candidate['routing'].update(length=round(length(candidate), 4), localChange=dict(
        via=moving + 1, neighbor=fixed + 1, track=a + 1, continuation=b + 1,
        fromMm=start, toMm=(x, y), method='retract-along-straight', policy=K.id))
    return candidate


def scan(design, board):
    """Keep every attempted observation. Select the first legal shift in model order."""
    n = steps()
    choices = proposals(board)
    trials = []
    selected = result = geometry = None
    original_length = length(board)
    for choice in choices[:POLICY.maxPairs]:
        _, pitch, moving, fixed, *_ = choice
        via, adjacent = (board['vias'][i] for i in (moving, fixed))
        for k in range(1, n + 1):
            candidate = change(board, choice, k)
            check(candidate['placed'] == board['placed'] and len(candidate['vias']) == len(board['vias']),
                  'slideInvariant', '试移改变了器件位置或过孔数量。')
            checked = audit(design, candidate)
            new = point(candidate['vias'][moving])
            facts = dict(movement=round(math.dist(new, point(via)), 8),
                         minimumStep=POLICY.slidePitch, slideLimit=POLICY.maxSlide,
                         holePitch=round(math.dist(new, point(adjacent)), 8),
                         minimumPitch=POLICY.proposedPitch,
                         addedLength=round(length(candidate) - original_length, 8),
                         maxIncrease=POLICY.copperLengthAllowance, geometryFailures=checked['errors'],
                         movedCount=sum(a != b for a, b in zip(board['vias'], candidate['vias'], strict=True)),
                         allowedCount=POLICY.expectedMovingHoles)
            legal = K.ViaStudy.SlideAllowed(**facts)
            trials.append(dict(via=moving + 1, neighbor=fixed + 1, net=via['net'], adjacent=adjacent['net'],
                               initialPitch=round(pitch, 8), inputs=facts, valid=legal, location=new,
                               connected=checked['connected'], findings=checked['findings'][:3]))
            if legal and selected is None:
                check(checked['ok'] and checked['connected'] == checked['totalNets'],
                      'slideGeometry', '试移后无法复核全部网络。')
                selected, result, geometry = len(trials) - 1, candidate, checked
        if selected is not None:
            break
    return dict(rule=K.ViaStudy.SlideAllowed.name, alternatives=len(choices), trials=trials,
                selectedIndex=selected, eligible=False, fillChecked=False), result, geometry


def verify(study, rt, revision, files):
    """Cross-check all trial outcomes with both native SysML runtimes when requested."""
    if not study['trials']:
        return
    from .rules import Model, evaluate, bound_package
    law = K.ViaStudy.SlideAllowed
    library = bound_package({law.name: law})
    for start in range(0, len(study['trials']), 120):
        name = 'ViaTrial' + str(start // 120 + 1)
        plan = Model(name, revision, 'via')
        for i, item in enumerate(study['trials'][start:start + 120], start + 1):
            ref = 'sample' + str(i)
            plan.part(ref, {k: (v, 'mm') if law.params[k] == 'LengthValue' else v
                            for k, v in item['inputs'].items()})
            plan.check('trial' + str(i), law.name, {k: ref + '.' + k for k in law.params}, item['valid'])
        body = plan.emit()
        receipt = evaluate(rt, name, body, plan.expected, library)
        check(receipt['agreed'] == receipt['checked'] == len(plan.expected),
              'slideAgreement', '试移条件复算不一致。')
        files[f'checks/{name}/{name}.sysml'] = body
        files[f'checks/{name}/UnifiedRules.sysml'] = library
        study.setdefault('proofs', []).append(receipt)
