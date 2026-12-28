"""Bounded 3-segment slide for track-to-circular-slot violations in a single-board
EPRJ3 copy. No library editing, rule editing, pad moves, width or net changes."""
from __future__ import annotations

import collections
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
import shutil

from ..kernel import digest, packed, require

MM = 0.0254   # board coordinates in mil
DRC_MM = 10 * MM
POSITION = ("startX", "startY", "endX", "endY")
EPS = 1.1e-5


def read_records(path: Path):
    data = {}
    for index, line in enumerate(path.read_bytes().splitlines(), 1):
        if not line.strip():
            continue
        raw_head, raw_body = line.split(b"||", 1)
        h = json.loads(raw_head.decode("utf-8-sig"))
        b = json.loads(raw_body.removesuffix(b"|"))
        if h["type"] == "DOCHEAD":
            group, uid = b["docType"], b["uuid"]
        key = group, uid, h["type"], h.get("id")
        require(key not in data and isinstance(b, dict), "eda.unmerged_document", [key, index])
        data[key] = (index, b)
    return data


def diffs(before, after):
    names = collections.Counter()
    changes = []
    for k in sorted(before.keys() | after.keys(), key=str):
        x, y = before.get(k, (0,None))[1], after.get(k, (0,None))[1]
        if x != y:
            names[k[0]+"."+k[2]] += 1
            if k[2] not in ("DOCHEAD","POURED","PRIMITIVE"):
                changes.append(dict(doc=k[1], kind=k[2], key=k[3], fields=sorted(
                    f for f in ((x or {}).keys() | (y or {}).keys()) if (x or {}).get(f)!=(y or {}).get(f))))
    return dict(counts=dict(names),changes=changes)


def point(x):
    return (x["startX"],x["startY"]), (x["endX"],x["endY"])


def sub(a,b):
    return a[0]-b[0], a[1]-b[1]


def add(a,b):
    return a[0]+b[0], a[1]+b[1]


def mul(a,k):
    return a[0]*k,a[1]*k


def cross(a,b):
    return a[0]*b[1]-a[1]*b[0]


def dot(a,b):
    return a[0]*b[0]+a[1]*b[1]


def project(p, a, b):
    line=sub(b,a)
    if line==(0,0):
        return a
    t=max(0,min(1,dot(sub(p,a),line)/dot(line,line)))
    return add(a,mul(line,t))


def gap(line,circle):
    center=circle["center"]
    return (math.dist(center,project(center,*point(line))) - circle["radius"] - line["width"]/2)*MM


def intercept(p,u,q,v):
    d=cross(u,v)
    if abs(d)<1e-10:
        return None
    return add(p,mul(u,cross(sub(q,p),v)/d))


def anchor(abc,old,new):
    t=point(abc)
    require(old in t and t[0]!=t[1],"eda.junction","coincident or missing")
    changed = dict(abc)
    for f,n in zip(POSITION[2:] if t[1]==old else POSITION[:2],new):
        changed[f]=round(n,5)
    return changed


def shifted(lines,keys,delta_mm):
    """Slide a centre segment parallel to itself, intersect its supporting neighbours.
    Keep the two external points fixed, and reject reversed/degenerate segments."""
    x,y,z=(lines[k] for k in keys)
    b,c=point(y)
    a=next(t for t in point(x) if t!=b)
    d=next(t for t in point(z) if t!=c)
    vec=sub(c,b)
    side=mul((-vec[1],vec[0]),delta_mm/MM/math.hypot(*vec))
    u=intercept(a,sub(b,a),add(b,side),vec)
    v=intercept(d,sub(c,d),add(c,side),vec)
    if u is None or v is None or max(math.dist(b,u),math.dist(c,v))*MM > .32:
        return None
    if any(dot(sub(n,m),sub(g,h))<=0 or math.dist(m,n)*MM<.03
           for m,n,h,g in ((a,u,a,b),(u,v,b,c),(v,d,c,d))):
        return None
    return dict(zip(keys,(anchor(x,b,u),anchor(anchor(y,b,u),c,v),anchor(z,c,v))))


@dataclass
class Board:
    path: Path
    checksum: str
    uid: str
    records: dict
    rows: dict
    lines: dict
    slots: dict
    pins: list
    vias: list
    bounds: list
    nodes: dict

    @classmethod
    def open(cls,path):
        records=read_records(path)
        uid,={u for family,u,t,k in records if family=='PCB'}
        info={(t,k):(n,b) for (family,u,t,k),(n,b) in records.items() if family=='PCB' and u==uid}
        def items(name):
            return {k:b for (t,k),(n,b) in info.items() if t==name}
        attrs=collections.defaultdict(dict)
        for r in items("ATTR").values():
            attrs[r['parentId']][r['key']]=r.get('value','')
        padnets={}
        for k,p in items("PAD_NET").items():
            _,part,num,pad=json.loads(k)
            padnets[part,pad]=p.get('padNet','')
        footprints=collections.defaultdict(list)
        for (family,u,kind,k),(n,b) in records.items():
            if family=='FOOTPRINT' and kind in ('PAD','FILL'):
                footprints[u].append((kind,k,b))
        slots,pins={},[]
        for part,comp in items("COMPONENT").items():
            # Only a neutral, top-side transform is allowed for this operation.
            require(comp.get('angle')==0 and comp.get('layerId')==1 and not any(
                comp.get(f) for f in ('mirror','flip','rotation','transform','groupId')),
                "eda.unsupported_transform",part)
            fp=attrs[part].get('Footprint')
            require(fp in footprints,"eda.missing_footprint",part)
            ref=attrs[part]['Designator']
            origin=comp['x'],comp['y']
            for kind,k,b in footprints[fp]:
                if kind=='FILL' and b.get('layerId')==12:
                    shapes=b.get("path",[])
                    if len(shapes)==1 and shapes[0][0]=='CIRCLE':
                        _,x,y,r=shapes[0]
                        slots[part+k]=dict(center=add(origin,(x,y)),radius=r,ref=ref,key=k)
                elif kind=='PAD':
                    shape=b.get('defaultPad',{})
                    if shape.get('padType') not in ('RECT','OVAL'):
                        continue
                    w,h=shape['width'],shape['height']
                    if b.get('padAngle',0)%180==90:
                        w,h=h,w
                    pins.append(dict(ref=ref,num=b['num'],id=part+k,net=padnets.get((part,k),""),
                                     center=add(origin,(b["centerX"],b["centerY"])),layer=b['layerId'],
                                     type=shape['padType'],w=w,h=h,hole=(b.get('hole') or {}).get('width',0)))
        for k,p in items("PAD").items():
            shape=p['defaultPad']
            pins.append(dict(ref="",num=p.get('num',''),net=p.get("netName",""),id=k,
                             center=(p["centerX"],p["centerY"]),layer=p['layerId'],
                             type=shape.get("padType"),w=shape["width"],h=shape["height"],hole=(p.get("hole")or {}).get("width",0)))
        lines=items("LINE")
        nodes=collections.defaultdict(set)
        for k,v in lines.items():
            for xy in point(v):
                nodes[v["layerId"],xy].add(k)
        outline,=[s for s in items('POLY').values() if s.get('polyType')=='BOARD_OUTLINE']
        path_data=outline['path']
        require(path_data[2]=='L' and len(path_data)==11,'eda.outline','simple polygon only')
        coords=path_data[:2]+path_data[3:]
        bounds=[min(coords[0::2]),min(coords[1::2]),max(coords[0::2]),max(coords[1::2])]
        return cls(path,digest(path.read_bytes()),uid,records,info,lines,slots,pins,list(items('VIA').values()),bounds,nodes)

    def plot(self):
        return dict(bounds=self.bounds,slots=self.slots,pins=self.pins,
                    traces={k:[*point(b),b['width'],b['layerId'],b.get("netName","")] for k,b in self.lines.items()},
                    vias=[[v["centerX"],v["centerY"],v["viaDiameter"],v["holeDiameter"],v.get("netName","")] for v in self.vias])

    def chain(self,key):
        line=self.lines[key]
        adjacent=[]
        for xy in point(line):
            others=self.nodes[line['layerId'],xy]-{key}
            if len(others)!=1:
                return None
            if any(math.dist((v['centerX'],v['centerY']),xy)<EPS for v in self.vias):
                return None
            if any(math.dist(p['center'],xy)<EPS for p in self.pins):
                return None
            other,=others
            adjacent.append(other)
        seq=adjacent[0],key,adjacent[1]
        if len(set(seq))!=3 or any(self.lines[k].get('locked') or self.lines[k].get('groupId') or
            not line.get('netName') or self.lines[k]['netName']!=line['netName'] or
            self.lines[k]['width']!=line['width'] for k in seq):
            return None
        return seq

    def seed(self,report):
        require(report['state']=='failed' and report['failedItems']==0 and
                report['totalCount']==len(report['violations']),'eda.incomplete','need a complete check')
        groups={}
        for v in report['violations']:
            if (v.get('obj1Type'),v.get('obj2Type'))!=('Track','Slot Region') or v.get('errorType')!='Safe Spacing':
                continue
            k,s=v['obj1'],v['obj2']
            require(k in self.lines and s in self.slots and self.lines[k]["layerId"] in v['layerIds'],
                    "eda.stale_geometry",k)
            d=gap(self.lines[k],self.slots[s])
            # Do not mix the editor's 10 mil spacing field and mil position field.
            limit=v['clearance']*DRC_MM
            require(abs(d-v['minDistance']*DRC_MM)<1e-4 and 0<=d<limit,"eda.geometry_units",k)
            groups.setdefault((s,self.lines[k]['netName'],limit),[]).append(k)
        return groups

    def candidates(self,report,extra=.01,budget=1600):
        require(type(budget) is int and 1<=budget<=5000 and 0<=extra<=.2,"eda.study","bounds")
        cases=[]
        for (s,net,limit),bad in sorted(self.seed(report).items()):
            work=set(bad)
            for k in bad:
                for x in point(self.lines[k]):
                    work.update(self.nodes[self.lines[k]['layerId'],x])
            rows=[]
            tested=0
            full=True
            for middle in sorted(work):
                seq=self.chain(middle)
                if not seq or not set(bad).issubset(seq):
                    continue
                for mm in range(-50,51):
                    if not mm:
                        continue
                    if tested>=budget:
                        full=False
                        break
                    tested+=1
                    changes=shifted(self.lines,seq,mm/200)
                    if not changes:
                        continue
                    dist=min(gap(l,self.slots[s]) for l in changes.values())
                    if dist<limit+extra:
                        continue
                    # A second slot may not be made worse than this design requirement.
                    if any(gap(l,slot)<limit and gap(l,slot)<gap(self.lines[k],slot)-1e-6
                           for k,l in changes.items() for slot in self.slots.values()):
                        continue
                    displacement=sum(math.dist(old,new)*MM for k,b in changes.items()
                                     for old,new in zip(point(self.lines[k]),point(b)))/2
                    operations=[dict(primitive=k,record=self.rows["LINE",k][0],field=f,before=self.lines[k][f],after=val)
                                for k,b in changes.items() for f,val in b.items() if f in POSITION and val!=self.lines[k][f]]
                    rows.append(dict(changes=operations,clearanceMm=round(dist,8),travelMm=round(displacement,8),
                                     offsetMm=mm/200,keys=list(seq)))
            rows.sort(key=lambda x:(x['travelMm'],-x['clearanceMm'],x['keys']))
            cases.append(dict(slot=s,housing=self.slots[s]["ref"],net=net,violations=bad,requiredMm=round(limit,8),
                    initialMm=round(min(gap(self.lines[k],self.slots[s]) for k in bad),8),
                    tested=tested,exhaustive=full,feasible=len(rows),extraMm=extra,options=rows))
        return cases

    def apply_trial(self,dest,cases,ranks=None):
        """Only use candidates from a fresh host-side search. Recheck before and after writing."""
        require(digest(self.path.read_bytes())==self.checksum,'eda.stale','board changed')
        ranks=ranks if ranks is not None else [0]*len(cases)
        require(bool(cases) and len(cases)==len(ranks) and all(type(i) is int and 0<=i<len(c['options'])
                for c,i in zip(cases,ranks)),"eda.no_candidate","incomplete plan")
        chosen=[c['options'][i] for c,i in zip(cases,ranks)]
        ops=[c for r in chosen for c in r['changes']]
        require(len(set(k for x in chosen for k in x['keys']))==3*len(chosen),'eda.overlap','overlap')
        require(len(set((op["primitive"],op["field"]) for op in ops))==len(ops),"eda.duplicate","field")
        for row,c in zip(chosen,cases):
            key=row['keys'][1]
            seq=self.chain(key)
            require(seq and list(seq)==row['keys'],"eda.bad_chain",key)
            expected=shifted(self.lines,seq,row['offsetMm'])
            require(expected and min(gap(line,self.slots[c["slot"]])for line in expected.values())>=c["requiredMm"]+c["extraMm"],
                    "eda.invalid_delta",key)
            expected_ops=[dict(primitive=k,record=self.rows["LINE",k][0],field=f,before=self.lines[k][f],after=val)
                          for k,b in expected.items() for f,val in b.items() if f in POSITION and val!=self.lines[k][f]]
            require(packed(expected_ops)==packed(row['changes']),"eda.operation","scope")
        lines=self.path.read_bytes().splitlines(keepends=True)
        for op in ops:
            k,f=op["primitive"],op["field"]
            require(f in POSITION and k in self.lines and not self.lines[k].get('locked') and
                    self.lines[k][f]==op['before'] and math.isfinite(op['after']) and
                    abs(op['after']-op['before'])*MM<=.32,"eda.field",k)
            n=self.rows['LINE',k][0]-1
            header,body=lines[n].split(b'||',1)
            require(json.loads(header)["id"]==k,"eda.line",k)
            pattern=rb'("'+f.encode()+rb'"\s*:\s*)([-+0-9.eE]+)'
            body,count=re.subn(pattern,lambda m:m[1]+str(op['after']).encode(),body)
            require(count==1,"eda.field","not unique")
            lines[n]=header+b'||'+body
        src=self.path.parent.parent
        require(not dest.exists() and not dest.resolve().is_relative_to(src.resolve()),"eda.destination","fresh sibling only")
        require(not any(p.is_symlink() or p.is_junction() for p in src.rglob('*')), "eda.link","unexpected link")
        shutil.copytree(src,dest)
        target=dest/self.path.relative_to(src)
        require(digest(target.read_bytes())==self.checksum,"eda.stale","copy changed")
        target.write_bytes(b''.join(lines))
        other=Board.open(target)
        diff=diffs(self.records,other.records)
        require(diff['counts']=={'PCB.LINE':len(set(o['primitive']for o in ops))} and
                {(x["key"],f)for x in diff["changes"]for f in x['fields']}=={(x['primitive'],x['field']) for x in ops}
                and all(other.lines[x['primitive']][x['field']]==x['after'] for x in ops),"eda.readback","unexpected semantic changes")
        require(self.checksum==digest(self.path.read_bytes()),'eda.stale','source changed')
        return dict(before=self.checksum,after=other.checksum,operations=ops,delta=diff,
                    inverse=[dict(op,before=op['after'],after=op['before'])for op in reversed(ops)])
