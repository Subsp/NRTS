"""Separate qualification experiments, never an alternative path into a released design."""
from __future__ import annotations
from pathlib import Path
from collections import Counter
import math
import re
import shutil
from ..kernel import require,digest
from .snapshot import read,load,extra_board
from .archive import check_run
from .route import MM,diffs,point
from .evidence import fingerprint
from .study import write,project_at,board_at,Client


def short_line(board,audit):
    x,=audit["missing"]
    k=x["key"]
    trace=board.lines[k]
    a,b=point(trace)
    via_key,v=next((key,v)for (kind,key),(_,v)in board.rows.items() if kind=='VIA'
              and v["netName"]==trace["netName"] and (v["centerX"],v["centerY"])==a)
    outer=MM*(math.dist(a,b)+trace['width']/2)
    hole=MM*v['holeDiameter']/2
    ring=MM*v['viaDiameter']/2
    near,=[t for t in board.nodes[trace['layerId'],b]if t!=k]
    n=board.lines[near]
    reach=max(math.dist(a,p)for p in point(n))*MM
    require(n['netName']==trace['netName'] and reach>hole and outer<ring and outer<hole,
            'eda.short_trace','cannot establish geometric containment')
    return dict(stored=x,via=via_key,adjacent=near,outerRadiusMm=outer,holeRadiusMm=hole,
        padRadiusMm=ring,neighborCenterlineReachMm=reach,insideHole=outer<hole,
        scope="名义几何下，整段线宽包络位于同网过孔钻孔内。相邻线中心穿过孔环。未推断工具省略原因或实物导通。")


def route_experiment(root,dest,progress=print):
    """Two alternative local search margins and independent native rechecks, without channel edits."""
    dest=Path(dest)
    jobs=dest/'private'
    jobs.mkdir(parents=True)
    c=Client(jobs)
    e=root/'evidence'
    d=load(e)
    b=board_at(project_at(root/'copies'/'repour'))
    report=read(e/'native'/'Repour.json')['results'][0]['drc']
    variations=[]
    for um in (0,20,30):
        groups=b.candidates(report,um/1000)
        row=dict(extraUm=um,feasible=[v['feasible']for v in groups],native=None)
        if all(row['feasible']):
            trial=jobs/('margin'+str(um))
            plan=b.apply_trial(trial,groups)
            p=project_at(trial)
            receipt=c.inspect(p)
            require(receipt['source']==receipt['readback'],'eda.unexpected_save','variant')
            result=check_run(receipt,d['source'])
            row.update(count=result['count'],types=result['categories'],gapsMm=[v['options'][0]['clearanceMm']for v in groups],
                    travelMm=sum(v['options'][0]['travelMm']for v in groups),native=fingerprint(receipt),edits=plan['operations'])
            write(dest/('margin'+str(um)+'.json'),receipt)
        variations.append(row)
        progress(um,row['feasible'],row.get('types'))
    write(dest/'margin.json',variations)
    return variations


def holdouts(survey,dest,progress=print):
    """Read-only tests against single-board, schematic-only and multiple-board inputs."""
    select=('ProPrj_IMX455-FMC_', 'Rainlily_R3_', 'ProPrj_fpc排线测试_')
    dest=Path(dest)
    jobs=dest/'private'
    jobs.mkdir(parents=True)
    client=Client(jobs)
    for key,prefix in zip(('fmc','schonly','ribbon'),select):
        item,=[x for x in survey if x["name"].startswith(prefix)]
        original=Path(item["source"])
        raw=original.read_bytes()
        require(digest(raw)==item['sha256'],'source.stale',key)
        project=client.import_archive(raw,key)
        audit=client.inspect(project,netlists=False)
        require(digest(original.read_bytes())==item['sha256'],'source.stale',key)
        audit.update(archiveHash=item['sha256'])
        summary=extra_board(audit)
        require(len(summary["layouts"])==item["layouts"] and sum(s['pages']for s in summary['schematics'])==item['sheets'],
                'eda.holdout_scope','scope')
        write(dest/(key+'-0.json'),audit)
        progress(key,[x['count']for x in summary['layouts']])


def field_tests(root,dest,progress=print):
    dest=Path(dest)
    jobs=dest/'private'
    jobs.mkdir(parents=True)
    e=root/'evidence'
    d=load(e)
    c=Client(jobs)
    trial=project_at(root/'copies'/'trial')
    a=board_at(trial)
    full=jobs/'sync-study'
    shutil.copytree(trial.parent,full)
    write(dest/'sync-update.json',c.inspect(project_at(full),repour=True,sync=True))
    b=board_at(project_at(full))
    controls={}
    for case,field in [('sync-study',None),('channel','Channel ID'),('device','DeviceName')]:
        target=jobs/case
        if field:
            shutil.copytree(trial.parent,target)
            board=board_at(project_at(target))
            lines=board.path.read_bytes().splitlines(keepends=True)
            import json
            def encode(value):
                return json.dumps(value,ensure_ascii=False,separators=(',',':')).encode()
            for (t,k),(n,x)in a.rows.items():
                if t!='COMPONENT':
                    continue
                y=b.rows[t,k][1]
                old=encode(x['attrs'])
                new=encode({**x['attrs'],field:y['attrs'][field]})
                require(lines[n-1].count(old)==1,'eda.field_test','source attribute')
                lines[n-1]=lines[n-1].replace(old,new)
            board.path.write_bytes(b''.join(lines))
        after=board_at(project_at(target))
        diff=diffs(a.records,after.records)
        if field:
            require(diff['counts']=={'PCB.COMPONENT':58},'eda.field_test','unrelated delta')
        receipt=c.inspect(project_at(target))
        require(receipt['source']==receipt['readback'],'eda.field_test','modified on read')
        q=check_run(receipt,d['source'])
        controls[case]=dict(field=field,delta=diff['counts'],count=q['count'],types=q['categories'],
          pinDelta=q['pinDelta'],channelDelta=q['channelDelta'],receipt=q['evidence'])
        write(dest/(case+'.json'),receipt)
        progress(case,q['count'],q['channelDelta'])
    write(dest/'fields.json',controls)
    return controls
