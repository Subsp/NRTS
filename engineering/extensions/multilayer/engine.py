"""Bounded layout search, independent copper checks and model statistics."""
from .knowledge import K
from .input import check, Halt
from .place import place
from .route import route
from .stackup import option
from .audit import audit
from .parts import actual_pads, bounds, networks, descriptors
from .system import parse

CONFIG=K.PhysicalPolicy.routing
WEIGHTS=K.PhysicalPolicy.quality

def synthesis(d, stage, *, fixed=None):
    """Choose by feasibility first, then copper length, vias, access to labels.
    Only a verified geometry is rendered as a board preview.
    """
    large=len(d['parts'])>CONFIG.largeAt
    dense=K.PhysicalPolicy.DenseSearch(pinCount=sum(len(p['pins']) for p in d['parts']),boundary=CONFIG.manyConnections)
    # A large collection of separate movable parts still needs the placement retries.
    limit=CONFIG.attemptsLarge if large else (CONFIG.attemptsDense if dense else CONFIG.attemptsSmall)
    rounds=CONFIG.roundsLarge if large else (CONFIG.roundsDense if dense else CONFIG.roundsSmall)
    if fixed is not None:
        limit = 1
    attempts=[];best=None
    for seed in range(limit):
        stage('求解布局与'+option(d).stackName+' · 第 '+str(seed+1)+' 轮')
        try:
            p=place(d,seed=seed) if fixed is None else fixed
            q=route(d,p,seed=seed,rounds=rounds)
            independent=audit(d,q)
            record=dict(seed=seed,passes=q['routing']['passes'],unrouted=q['routing']['failed'],
                     examples=independent['findings'][:3],
                     firstUnrouted=q['routing']['firstFailed'],geometricFindings=independent['counts'],
                     vias=len(q['vias']),length=q['routing']['length'],labels=len(q['labels']))
            attempts.append(record)
            if q['routing']['failed'] or not independent['ok']:continue
            score=K.PhysicalPolicy.PlacementScore(copperLength=q['routing']['length'],viaCount=len(q['vias']),
                lineCount=len(q['tracks']),hiddenLabels=len(d['parts'])-len(q['labels']),
                viaCost=WEIGHTS.viaCost,lineCost=WEIGHTS.segmentCost,hiddenCost=WEIGHTS.missingLabelCost)
            if best is None or score<best[0]:best=score,q,independent
            if large or dense or (seed>=CONFIG.smallSearchUntil and best):break
        except Halt as e:
            if e.code not in ('routeBudget','placement','routeTimeout'):raise
            attempts.append(dict(seed=seed,error=e.code))
    check(best is not None,'unrouted','当前搜索未找到满足布线和几何检查的方案，未生成板图交付件。',attempts)
    _,b,metrics=best
    b['attempts']=attempts
    b['pads']=actual_pads(d['parts'],b['placed'])
    b['boxes']={p['ref']:bounds(p,b['placed'][p['ref']])for p in d['parts']}
    return b,metrics

def compare_source(d,source):
    check(d==parse(source,basis=d if 'origin'in d else None),'source','模型与前一阶段不一致。')

def facts(d):
    return dict(parts=len(d['parts']),ports=sum(len(p['pins'])for p in d['parts']),
          connectedPins=sum(bool(n)for p in d['parts']for n in p['pins']),networks=len(networks(d['parts'])),
          nominalParameters=sum(1 for p in d['parts']if descriptors(p).get('quantityKey')),
          explicitLocks=len(d['locks']),keepouts=len(d['keepouts']))
