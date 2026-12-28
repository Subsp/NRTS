"""Export a preview to a new local folder. No in-place updates of engineering inputs."""
from __future__ import annotations
from pathlib import Path
import io,csv,json,hashlib,zipfile
from .input import check
from .handoff import packet,inspect_packet
from .parts import spec,networks
from .engine import facts
from .archive import uid
from ..kernel import digest
def write(root,name,data):
    f=root/name
    f.parent.mkdir(parents=True,exist_ok=True)
    if isinstance(data,str):data=data.encode('utf8')
    if not isinstance(data,bytes):data=(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf8')
    with f.open('xb')as handle:handle.write(data)
def csvdata(cols,rows):
    def safe(x):return "'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@','\t'))else x
    f=io.StringIO(newline='')
    wo=csv.writer(f);wo.writerow(cols)
    wo.writerows([[safe(k) for k in row]for row in rows])
    return f.getvalue().encode('utf-8-sig')
def portable(root):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED,compresslevel=7)as z:
        for f in sorted(root.rglob('*')):
            if f.is_file() and not f.is_symlink():z.write(f,f.relative_to(root).as_posix())
    return buf.getvalue()
def seal(root):
    paths={p.relative_to(root).as_posix():digest(p.read_bytes()) for p in sorted(root.rglob('*'))if p.is_file() and p.name!='SHA256SUMS.json'}
    write(root,'SHA256SUMS.json',paths)

def export_design(r,root,*,request=None,receipt=None,parent=None):
    root=Path(root);root.mkdir(parents=True,exist_ok=False)
    d=r.d;b=r.board;geo=r.geo;sim=r.sim;preview=r.preview
    native=r.native
    data=dict(design=d,info=facts(d),board=b,geometry=geo,schematic=r.sch,simulate=sim,checks=r.rules,
      host=preview,revision=r.rev,source=r.source,evidence=r.ruletext,receipt=receipt,
      native=({k:native[k]for k in ('editor','summary','passed','pins','pairsWrong','comparisonRows','archiveHash','grouped')}if native else None),
      request=request,parts={p['ref']:spec(p)for p in d['parts']},nets=networks(d['parts']))
    hand=packet(r,receipt,parent)
    data['handoff']={k:v for k,v in hand.items() if k!='bindings'}
    for rel,obj in [('Circuit.sysml',r.source),('CircuitEvidence.sysml',r.ruletext),('UnifiedRules.sysml',r.law),
       ('proposal.json',d),('schematic.json',r.sch),('receiver.json',r.receiver),('checks.json',r.rules),
       ('host.json',preview),('handoff.json',hand),('simulation.json',sim),('netlist.json',data['nets'])]:
        write(root,rel,obj)
    if receipt:write(root,'generation.json',dict(input=request,receipt=receipt))
    if r.spice:
        for name,content in r.spice.items():write(root,'simulation/'+name,content)
        write(root,'simulation/nodes.json',sim['nodes'])
    if native:
        write(root,'editor.json',native)
        write(root,'schematic-netlist.json',r.netlists['sch'])
        write(root,'physical-netlist.json',r.netlists['pcb'])
        write(root,'physical-groups.net',r.netlists['pcb_blocks'])
        write(root,'schematic-groups.net',r.netlists['sch_blocks'])
    if preview['eligible'] and r.archive:
        write(root,'Board.epro2',r.archive)
        write(root,'layout.json',b)
        write(root,'geometry.json',geo)
    material=[];pins=[];by={row['terminal']:row for row in (native or {}).get('pinsCompared',[])}
    for p in d['parts']:
        s=spec(p);ref=p['ref']
        position=b['placed'][ref] if b else ['','','']
        material.append([ref,p['name'],p['kind'],p['value'],s['footprint'],len(p['pins']),*position,
                         p.get('occurrence',uid(d['identity']+'/occurrence/'+ref))])
        for i,n in enumerate(p['pins'],1):
            name=ref+'.'+str(i);t=by.get(name,{})
            pins.append([ref,str(i),s['names'][i-1],n,t.get('sch',''),t.get('pcb',''),'明确留空'if not n else '已声明',
                         ('一致'if n==t.get('sch')==t.get('pcb')else '差异')if t else '未执行'])
    write(root,'物料与位置.csv',csvdata(['位号','功能','类型','标称值','封装','脚数','横坐标（毫米）','纵坐标（毫米）','逆时针角度','稳定身份'],material))
    write(root,'逐脚对照.csv',csvdata(['位号','脚号','引脚名','系统模型','原生原理图','原生板图','意图','核对'],pins))
    write(root,'约束明细.csv',csvdata(['断言','项目','阶段','测量值','单位','条件','阻断项','当前工具','接收端','是否一致'],
        [[q['key'],q['label'],q['stage'],q['measured'],q['unit'],q['limit'],q['blocking'],q['toolkit'],q['receiver'],q['agreed']]for q in r.rules['verdicts']]))
    inspect_packet(hand,root)
    return data
