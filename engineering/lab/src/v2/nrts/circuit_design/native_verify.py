"""Closed-loop acceptance against a fresh local, headless JLCEDA Pro import."""
from __future__ import annotations
from pathlib import Path
from collections import Counter,defaultdict
import tempfile, json, io, zipfile, hashlib
from ..electronics.client import Client,sha,SCRIPT
from ..electronics.archive import grouped_nets
from .parts import networks,spec,FP
from .input import check
from .archive import uid,enc
from .audit import audit

def docs(src):
    items=defaultdict(list)
    for line in src.splitlines():
        if not line.strip():continue
        a,b=line.removesuffix('|').split('||',1)
        h=json.loads(a);v=json.loads(b)
        if h['type']=='DOCHEAD':
            section=defaultdict(list);items[v['docType']].append(section)
        section[h['type']].append((h.get('id'),v))
    return items
def mm(v):return round(v*.0254,5)
def readback(d,b,source):
    rows=docs(source)
    board,=rows['PCB']
    errors=[]
    def same(condition,scope):
        if not condition:errors.append(scope)
    # Rebuild the routing truth from the imported document rather than cached positions.
    placed={};tracks=[];vias=[];attribute=defaultdict(dict);polys=[]
    for key,q in board['ATTR']:attribute[q['parentId']][q['key']]=q['value']
    for key,p in board['COMPONENT']:
        ref=attribute[key]['Designator']
        same(ref not in placed and p['layerId']==1,'component:'+ref)
        placed[ref]=[mm(p['x']),mm(p['y']),p['angle']]
    for key,t in board['LINE']:
        if t['layerId'] not in (1,2):continue
        tracks.append(dict(net=t['netName'],layer=t['layerId'],x1=mm(t['startX']),y1=mm(t['startY']),
                           x2=mm(t['endX']),y2=mm(t['endY']),width=mm(t['width'])))
    for key,v in board['VIA']:
        vias.append(dict(net=v['netName'],x=mm(v['centerX']),y=mm(v['centerY']),
                         diameter=mm(v['viaDiameter']),drill=mm(v['holeDiameter'])))
    for key,q in board['POLY']:
        if q['layerId']==11:polys.append([mm(v) if isinstance(v,(int,float))else v for v in q['path']])
    W,H=d['width'],d['height']
    same(polys==[[0,0,'L',W,0,W,H,0,H,0,0]],'outline')
    same(len(board['REGION'])==2*len(d['keepouts']),'keepouts')
    same(placed=={k:list(pos)for k,pos in b['placed'].items()},'poses')
    def counted(rows):return Counter(json.dumps(t,sort_keys=True)for t in rows)
    same(counted(tracks)==counted(b['tracks']),'copper-segments')
    same(counted(vias)==counted(b['vias']),'vias')
    same(not any(q['use']and q['layerType']=='SIGNAL'for _,q in board['LAYER']),'stack')
    slots=0;padcount=0
    for f in rows['FOOTPRINT']:
        fp=f['META'][0][1]['title']
        lib=FP[fp];same(len(f['PAD'])==len(lib['pads']),'pad-count:'+fp)
        for k,z in f['PAD']:
            n=int(z['num']);u=lib['pads'][n-1]
            have=[n,mm(z['centerX']),mm(z['centerY']),mm(z['defaultPad']['width']),mm(z['defaultPad']['height']),
                  mm(z['hole']['width']) if z.get('hole')else 0,z['defaultPad']['padType']]
            same(have==[round(v,5) if type(v)is float else v for v in u],fp+':'+k)
            want=lib.get('holes',{}).get(str(n))
            if want:
                hole=z.get('hole') or {}
                same(want==hole,fp+':hole:'+k)
                slots+=int(hole.get('holeType')=='SLOT')
            padcount+=1
    recheck=audit(d,dict(placed=placed,tracks=tracks,vias=vias))
    return dict(differences=errors,footprints=len(rows['FOOTPRINT']),uniquePads=padcount,slots=slots,
        poses=len(placed),segments=len(tracks),vias=len(vias),geometry=recheck,importedFileHash=sha(source.encode()))

def pin_report(d,layer):
    expect={p['ref']:p for p in d['parts']}
    # Cross-check the JLCEDA pin maps with explicit membership blocks from an independent export format.
    expected={'networks':networks(d['parts'])}
    grouped={kind:grouped_nets(z.get('grouped'),expected) for kind,z in layer.items()}
    check(grouped['sch']==grouped['pcb'],'grouped','两份按网络分组的导出不一致。')
    pairs={};bad=[];strict=[]
    for name,z in layer.items():
        components=z['netlist']['components'];index={}
        check(len(components)==len(expect),'native','器件数量与模型不一致。')
        for identity,q in components.items():
            fields=q['props'];ref=fields['Designator']
            check(ref in expect and ref not in index,'native','位号集不一致。')
            p=expect[ref];s=spec(p)
            if (identity!=p.get('occurrence',uid(d['identity']+'/occurrence/'+ref)) or fields['Unique ID']!=identity or
                 fields.get('FootprintName')!=s['footprint'] or fields.get('Value')!=p['value']):bad.append(name+':'+ref)
            actual={str(f['number']):f for f in q['pinInfoMap'].values()}
            if len(actual)!=len(p['pins']):bad.append(name+':'+ref+'.pins')
            for n,pin in enumerate(p['pins'],1):
                where=ref+'.'+str(n)
                info=actual.get(str(n),{})
                row=pairs.setdefault(where,dict(terminal=where,expected=pin,modelName=s['names'][n-1]))
                row[name]=info.get('net')
                if info.get('net')!=pin:bad.append(name+':'+where)
                if name=='sch' and info.get('name')!=s['names'][n-1]:bad.append(name+':name:'+where)
            index[ref]=(identity,fields.get('Device'),fields.get('Footprint'),fields.get('Channel ID'))
        strict.append(index)
    if strict[0]!=strict[1]:bad.append('object-mapping')
    return expect,pairs,bad,grouped

def summary(d,b,r,read):
    check(r['state']=='ready' and len(r['results'])==2 and r['source']==r['readback'],'native','原生复查没有完整回读。')
    check(all(not q.get('error')for q in r['results']),'native','原生编辑器未能返回两侧数据。')
    layer={s['kind']:s for s in r['results']}
    pcb=layer['pcb'];sch=layer['sch']
    expect,pairs,bad,grouped=pin_report(d,layer)
    nativeFindings=pcb['drc']['totalCount'];schFindings=sch['drc']
    comp=r.get('audit',{}).get('loaded',{})
    result=dict(editor=r['client'],pins=len(pairs),explicitOpen=sum(not q['expected']for q in pairs.values()),
       pinsCompared=list(pairs.values()),pairsWrong=bad,summary=dict(board=nativeFindings,schematic=len(schFindings),
         unconnected=pcb['ratlines']['count'],unverified=int(bool(pcb['ratlines']['hasMore']or pcb['drc']['failedItems'])),
         mismatches=len(bad),importDifferences=len(read['differences']),importGeometry=read['geometry']['errors']),
       nativeBoard=pcb['drc'],nativeSchematic=schFindings,importAudit=read,
       crossComparison=r.get('audit'),comparisonRows=comp.get('count'),displayComparison='separate-diagnostic',
       grouped=grouped,components=len(expect),netCount=len(networks(d['parts'])),script=sha(SCRIPT.read_bytes()),
       importedSnapshot=r['source'],commandReceipts=r['commands'])
    result['passed']=not any(result['summary'].values())and pcb['drc']['state']=='passed'
    return result

def native_test(d,b,data,root):
    root=Path(root).resolve(strict=True)
    c=Client(root)
    project=c.import_archive(data,'imported')
    result=c.inspect(project)
    file,=project.parent.rglob('*.epcb2')
    geometry=readback(d,b,file.read_text(encoding='utf-8-sig'))
    evidence=summary(d,b,result,geometry)
    evidence.update(archiveHash=sha(data),commandReceipts=c.history)
    netlists={q['kind']:q['netlist'] for q in result['results']}
    netlists.update({q['kind']+'_blocks':q['grouped'] for q in result['results']})
    return evidence,netlists

def replay_native(root,d,b,native):
    """Rebuild the exact editor bytes and recompute both sets of exported memberships offline."""
    from .archive import Archive
    from .sheet_layout import plan
    from .input import unique_json
    root=Path(root).resolve(strict=True)
    def get(name):
        f=root/name
        check(f.is_file()and not f.is_symlink()and f.resolve().parent==root and f.stat().st_size<32*1024**2,
              'file','工程记录中缺少原生检查文件。')
        return f.read_bytes()
    sheet=plan(d);blob=Archive(d,b,sheet).build()
    check(json.loads(json.dumps(sheet))==unique_json(get('schematic.json')) and
          get('Board.epro2')==blob and native['archiveHash']==sha(blob),'replay','重新生成的原生器件或走线与候选不同。')
    files={side:dict(netlist=unique_json(get(name+'-netlist.json')),
            grouped=get(name+'-groups.net').decode('utf8'))for side,name in [('pcb','physical'),('sch','schematic')]}
    expect,pairs,bad,grouped=pin_report(d,files)
    check(not bad and len(pairs)==native['pins']==len(native['pinsCompared']) and len(expect)==native['components']
          and pairs=={q['terminal']:q for q in native['pinsCompared']} and grouped==native['grouped']
          and native['netCount']==len(networks(d['parts'])) and not native['pairsWrong'],
          'replay','两种原生网表与模型的器件、引脚或网络比较不一致。')
    pcb=native['nativeBoard'];rec=native['summary']
    check(native['passed']and not any(rec.values()) and pcb['state']=='passed' and not pcb['totalCount']
          and not pcb['failedItems'] and not native['nativeSchematic'] and not native['importAudit']['differences']
          and native['importAudit']['geometry']['ok']and native['script']==sha(SCRIPT.read_bytes())
          and native['comparisonRows']==native['crossComparison']['loaded']['count'],
          'replay','原生检查回执或脚本与汇总记录不一致。')
    return dict(pins=len(pairs),groups=grouped['pcb']['nets'],archive=sha(blob))
