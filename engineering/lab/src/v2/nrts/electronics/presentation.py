"""Local, self-contained view. Embedded data is JSON escaped as text, never evaluated."""
from __future__ import annotations
from pathlib import Path
from collections import Counter
from ..kernel import require,digest,packed
from .evidence import fingerprint
from .snapshot import read,load
from .study import project_at,board_at,NAMES,write
from .route import point
from .controls import short_line
from .bundle import files

WEB=Path(__file__).parent/'web'


def drawing(root,study):
    b=board_at(project_at(root/'copies'/'base'))
    f=board_at(project_at(root/'copies'/'candidate'))
    require(fingerprint(b.plot())==fingerprint(study['plot']) and fingerprint(f.plot())==fingerprint(study['routed']),
          'eda.drawing_input','layout changed')
    attrs={v['parentId']:v['value']for (kind,k),(n,v)in b.rows.items()if kind=='ATTR'and v['key']=='Footprint'}
    parts=study['source']['parts']
    boxes={}
    drill={}
    for ref,source in parts.items():
        k=source['primitive']
        fp=attrs[k]
        v=b.rows['COMPONENT',k][1]
        corners=[(v['x']+x,v['y']+y)for (ns,uid,t,it),(n,l)in b.records.items()
                  if ns=='FOOTPRINT'and uid==fp and t=='LINE'and l['layerId']==48 for x,y in point(l)]
        require(len(corners)==8,'eda.footprint','assembly box')
        xs,ys=zip(*corners)
        boxes[ref]=[min(xs),min(ys),max(xs),max(ys)]
        for (family,u,t,key),(_,pad) in b.records.items():
            if family=='FOOTPRINT' and u==fp and t=='PAD' and pad.get("hole"):
                h=pad['hole']
                require(h["holeType"] in ("ROUND","SLOT") and pad["padAngle"]==pad["relativeAngle"]==0
                        and h["width"]<=pad["defaultPad"]["width"] and h["height"]<=pad["defaultPad"]["height"],
                        "eda.hole","unsupported drilled pad geometry")
                drill[k+key]=[h["width"],h["height"],h["holeType"]]
    ink=[dict(text=v['text'],x=v['x'],y=v['y'],size=v['fontSize'])for (t,k),(_,v)in b.rows.items()
        if t=='STRING'and v['layerId']==3 and v['angle']==0]
    fill,=[v['pourFill'][0]['path']for (kind,key),(_,v)in f.rows.items()if kind=='POURED']
    pool=board_at(project_at(root/'copies'/'repour')).candidates(
        read(root/'evidence/native/Repour.json')['results'][0]['drc'],extra=0)
    return dict(boxes=boxes,drill=drill,ink=ink,ground=fill,search=pool,shortLine=short_line(b,study['enumeration']['Source']))


def payload(evidence,extra,packet):
    data=load(evidence)
    e=data["source"]
    data['source']={k:v for k,v in e.items() if k not in ('projection',)}
    data['mapping']={k:v for k,v in data["mapping"].items() if k not in ('bindings','transitions')}
    data['studies']={k:(evidence/'models'/v['file']).read_text(encoding='utf-8')for k,v in data['rules'].items()}
    data['membership']={v['native']:{k:v[k]for k in ("runtimeId","line")}for v in read(evidence/'crosswalk.json')['bindings']}
    data["cases"]=[{**g,'options':[g['options'][i]]}for g,i in zip(data["cases"],data['study']['ranks'])]
    data['reports']={k:dict(r,schematic={key:v for key,v in r["schematic"].items()if key!='findings'})
                     for k,r in data['reports'].items()}
    data["warnings"]=read(evidence/'reports.json')["Candidate"]["schematic"]["findings"]
    data['agent']=read(evidence/'agent.json') if (evidence/'agent.json').exists()else None
    if (evidence/'intent/RoutingIntent.json').is_file():
        measured=read(evidence/'intent/RoutingIntent.json')
        data['screen']={key:measured[key]for key in ('eligible','rules','verified','passed','agreed','hash')}
        data['studies']['RoutingIntent']=(evidence/'intent/RoutingIntent.sysml').read_text(encoding='utf-8')
    data.update(extra)
    if (evidence.parent/'interface'/'submission.json').is_file():
        data['exports']={**files(evidence.parent),**data.pop('alternateFiles',{})}
    data['packet']=packet.model_dump(mode="json")
    data['submission']=packet.key()
    return data


def safe_json(value):
    return packed(value).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026').replace(
               '\u2028','\\u2028').replace('\u2029','\\u2029')


def render(data,*,key='',nonce='offline'):
    page=(WEB/'index.html').read_text(encoding='utf-8')
    js='\n'.join((WEB/name).read_text(encoding='utf-8')for name in ('base.js','layout.js','views.js','details.js','chat.js','app.js'))
    css='\n'.join((WEB/name).read_text(encoding='utf-8')for name in ('style.css','scenes.css'))
    css+='\n'+(WEB.parents[1]/'ui/system.css').read_text('utf8')
    require('</script' not in js.lower() and '</style' not in css.lower(),'eda.template','unsafe contents')
    return page.replace('@@STYLE@@',css).replace('@@SCRIPT@@',js).replace('@@NONCE@@',nonce).replace(
           '@@SESSION@@',safe_json(key)).replace('@@DATA@@',safe_json(data))
