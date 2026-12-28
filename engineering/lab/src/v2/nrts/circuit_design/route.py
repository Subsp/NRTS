"""Typed transport for the native two-layer solver. Geometry is independently verified."""
import math, subprocess, time, os, hashlib
from pathlib import Path
from .input import Halt,check
from .parts import actual_pads,networks,HERE
from .place import place,obstacles

EXE=HERE/('router.exe' if os.name=='nt' else 'router')
def route(d,b,*,step=.1,seed=0,rounds=10):
    begin=time.perf_counter();nets=list(networks(d['parts']))
    lookup={n:i for i,n in enumerate(nets)}
    pads=actual_pads(d['parts'],b['placed'])
    sizes={q['net']:q['mm']for q in d['widths']};ob=obstacles(d)
    lines=[[d['width'],d['height'],step,d['gap'],.65,.3,.55,seed,rounds,len(nets),len(pads),len(ob)],
           [sizes.get(n,d['trace']) for n in nets]]
    for p in pads:lines.append([lookup.get(p['net'],-1),p['x'],p['y'],p['w'],p['h'],p['drill'],int(p['shape']=='OVAL')])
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
    _,passes,first,exp=out[0].split()
    tracks=[];vias=[];failed=[]
    for row in out[1:-1]:
        k,index,*vals=row.split()
        net=nets[int(index)]
        if k=='T':
            layer,x1,y1,x2,y2,width=vals
            tracks.append(dict(net=net,layer=int(layer),x1=float(x1),y1=float(y1),x2=float(x2),y2=float(y2),width=float(width)))
        elif k=='V':
            x,y,diameter,drill=map(float,vals)
            vias.append(dict(net=net,x=x,y=y,diameter=diameter,drill=drill))
        elif k=='F':failed.append(net)
        else:raise Halt('router','未知布线记录。')
    return dict(**b,tracks=tracks,vias=vias,routing=dict(seed=seed,grid=step,passes=int(passes),
        failed=failed,firstFailed=int(first),expanded=int(exp),seconds=round(time.perf_counter()-begin,3),
        solver=hashlib.sha256(EXE.read_bytes()).hexdigest(),length=round(sum(math.hypot(t['x1']-t['x2'],t['y1']-t['y2'])for t in tracks),4)))
