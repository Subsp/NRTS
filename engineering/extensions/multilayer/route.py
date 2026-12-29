"""Typed transport for the native full-depth multilayer solver. Geometry is independently verified."""
import math, subprocess, time, os, hashlib
from pathlib import Path
from .input import Halt,check
from .parts import actual_pads,networks,HERE
from .place import place,obstacles
from .knowledge import K
from .escape import plan as escape_plan,F
from .stackup import slots,reserved,ids,P,summary
CONFIG=K.PhysicalPolicy.routing
PARAMS='trackMargin viaMargin keepViaPad slowRadius slowPenalty largeBusPads largeBusDelay fanoutBias spanBias tightPad narrowPad tinyFirst narrowFirst widthPriority highFanout fanViaPrice retryViaPrice normalViaPrice turnPrice sharpMultiplier viaPrice segmentPrice failedPriority hardFailurePrice jitterStart jitterIncrement heuristicBias diagonalAllowed viaAllowed engineSeed'.split()


def route(d,b,*,step=None,seed=0,rounds=None):
    EXE=Path(os.environ['NRTS_ROUTER']).expanduser().resolve() if os.environ.get('NRTS_ROUTER') else HERE/('router.exe' if os.name=='nt' else 'router')
    begin=time.perf_counter();nets=list(networks(d['parts']))
    step=CONFIG.gridPitch if step is None else step
    rounds=CONFIG.roundsSmall if rounds is None else rounds
    order=ids(d);planes=reserved(d);layer_plan=slots(d)
    lookup={n:i for i,n in enumerate(nets)}
    pads=actual_pads(d['parts'],b['placed'])
    launch=escape_plan(d,b['placed'],pads)
    A=K.PhysicalPolicy.throughArray
    array=K.PhysicalPolicy.ThroughArraySearch(terminalCount=len(pads),drilledCount=sum(bool(p['drill'])for p in pads),
             minimumCount=A.minimumTerminals,minimumFraction=A.minimumThroughFraction)
    settings={k:CONFIG[k] for k in PARAMS}
    if array:settings.update(heuristicBias=A.heuristicBias,fanoutBias=A.fanoutBias,normalViaPrice=A.normalViaPrice)
    params=[int(v) if type(v)is bool else v for v in settings.values()]
    params.extend([A.planarAllowance if array else 0,A.planarStretch if array else 0])
    sizes={q['net']:q['mm']for q in d['widths']};ob=obstacles(d)
    lines=[[d['width'],d['height'],step,d['gap'],CONFIG.viaDiameter,CONFIG.viaDrill,CONFIG.routingInset,seed,rounds,len(nets),len(pads),len(ob)],[5,*params],
           [len(order),P.transverseCost,P.obliqueCost,P.driveIntoPlane,P.balanceAllowance if len(order)>2 else 0]]
    for i,layer in enumerate(layer_plan):
        plane=planes.get(layer.editorId)
        lines.append([{'any':0,'horizontal':1,'vertical':2}[layer.preferredAxis],
                      lookup[plane]if plane else -1,P.outsidePenalty if i in (0,len(order)-1)else P.internalPenalty])
    lines.append([sizes.get(n,d['trace'])for n in nets])
    for p in pads:
        rec=launch.get(p['key'])
        point=[1+int(F.requireLowerTrace),rec['via']['x'],rec['via']['y']]if rec else [0,0,0]
        lines.append([lookup.get(p['net'],-1),p['x'],p['y'],p['w'],p['h'],p['drill'],int(p['shape']=='OVAL'),*point])
    lines.extend(ob)
    inp='\n'.join(' '.join(str(i) for i in r)for r in lines)+'\n'
    try:
        proc=subprocess.run([str(EXE)],input=inp.encode('ascii'),timeout=85,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                            cwd=HERE,capture_output=True)
    except subprocess.TimeoutExpired:raise Halt('routeTimeout','布线搜索超时，未交付工程。')from None
    except OSError:raise Halt('router','未找到本机布线求解器。')from None
    check(proc.returncode==0,'routeBudget','布线规模超出本轮搜索范围。',[proc.returncode])
    out=proc.stdout.decode('ascii').splitlines()
    check(out and out[-1]=='END' and out[0].startswith('S '),'route','布线结果不完整。')
    _,passes,first,exp,flatTest,flatOk,truncated=out[0].split()
    tracks=[];vias=[];failed=[]
    for row in out[1:-1]:
        k,index,*vals=row.split()
        check(0<=int(index)<len(nets),'route','返回了未登记的网络编号。')
        net=nets[int(index)]
        if k=='T':
            layer,x1,y1,x2,y2,width=vals
            check(1<=int(layer)<=len(order),'route','求解器返回非法铜层。')
            tracks.append(dict(net=net,layer=order[int(layer)-1],x1=float(x1),y1=float(y1),x2=float(x2),y2=float(y2),width=float(width)))
        elif k=='V':
            x,y,diameter,drill=map(float,vals)
            vias.append(dict(net=net,x=x,y=y,diameter=diameter,drill=drill))
        elif k=='F':failed.append(net)
        else:raise Halt('router','未知布线记录。')
    for rec in launch.values():
        if rec['net']not in failed:
            tracks.append(rec['trace']);vias.append(rec['via'])
    return dict(**b,tracks=tracks,vias=vias,stackup=summary(d),routing=dict(throughArray=array,planarTests=int(flatTest),planarSuccesses=int(flatOk),budgetHit=bool(int(truncated)),matrixStubs=len(launch),seed=seed,grid=step,passes=int(passes),
        failed=failed,firstFailed=int(first),expanded=int(exp),seconds=round(time.perf_counter()-begin,3),
        knowledgeId=K.id,solver=hashlib.sha256(EXE.read_bytes()).hexdigest(),length=round(sum(math.hypot(t['x1']-t['x2'],t['y1']-t['y2'])for t in tracks),4)))
