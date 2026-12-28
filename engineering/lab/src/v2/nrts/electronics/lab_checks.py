"""Read-only checks on supplementary experiments. Never make a faulted file eligible for handoff."""
from __future__ import annotations
from collections import Counter
import math
from ..kernel import digest,require
from .client import SCRIPT
from .snapshot import read
from .archive import check_run
from .route import MM

def good_commands(commands):
    return bool(commands) and all(x['ok'] for x in commands) and commands[0]['op']=='open' and commands[-1]['op']=='session'

def validate_editor(raw,expected):
    require(raw['client']==expected and raw['scriptHash']==digest(SCRIPT.read_bytes())
            and raw['state']=='ready' and good_commands(raw['commands'])
            and raw['source']==raw['readback'],'eda.control','unstable input')
    a=raw['results'][0]
    d=a['drc']
    require(len(a['refs'])==len(set(a['refs']))==58 and d['failedItems']==0 and
        d['totalCount']==len(d['violations']) and d['state']==('failed'if d['totalCount']else'passed')
        and a['lines']==len(a['lineIds'])==len(set(a['listedIds'])) and sorted(a['lineIds'])==sorted(a['listedIds']),
        'eda.control','invalid receipt')
    for v in a['direct']:
        require((v['id']in a['lineIds'])==v['found'] and (not v['found'] or v['id']==v['reported']),
                'eda.control','direct and enumerated reads differ')
    return a

def injections(root,d):
    x=read(root/'entry.json')
    require(x['input']==d['delta']['candidate'] and x['editor']==d['study']['client']
        and good_commands(x['importCommands']) and x['scriptHash']==digest(SCRIPT.read_bytes()),'eda.control','source')
    book=read(root/'summary.json')
    ref=book['clean']['delta']['before']
    require(set(book)=={'clean','open','touch','channel','short_line'},'eda.control','control set')
    for k,record in book.items():
        raw=read(root/(k+'.json'))
        a=validate_editor(raw,x['editor'])
        drc=a['drc']
        q=check_run(raw,d['source'])
        require(record['receipt']==digest((root/(k+'.json')).read_bytes()) and
            record['count']==drc['totalCount'] and record['rats']==a['ratlines']['count']
            and record['channelDelta']==q['channelDelta'] and record['pinDelta']==q['pinDelta']==0
            and record['lines']==a['lines'] and record['direct']==[v['found']for v in a['direct']]
            and record['rules']==dict(Counter(v['errorType']for v in drc['violations'])),
            'eda.control','report disagreement')
        delta=record['delta']
        require(len(delta['keys'])==int(k!='clean') and delta['before']==ref and
            [h for name,h in raw['source'].items()if name.endswith('.epcb2')]==[delta['after']] and
            (delta['after']==ref)==(k=='clean'),'eda.control','scope')
        record['issues']=[{n:v.get(n)for n in ('errorType','obj1','obj2','ruleName','minDistance')}for v in drc['violations']]
    require(book['clean']['count']==0 and book['open']['rules']=={'No Connection':2}
            and book['open']['rats']==1 and book['touch']['rules']=={'Safe Spacing':3} and
            all(v['minDistance']==0 and v['obj1']=='dd99000000000001'for v in book['touch']['issues'])
            and book['channel']['channelDelta']==1 and book['channel']['rules']=={'Netlist Error':1},
            'eda.control','control missed')
    return book

def lengths(roots,d):
    rows=[]
    key,=d['enumeration']['Candidate']['missing']
    for root in roots:
        info=read(root/'input.json')
        require(info['candidate']==d['delta']['candidate'] and info['target']==key['key'] and
            info['client']==d['study']['client'] and info['scriptHash']==digest(SCRIPT.read_bytes())
            and (good_commands(info['commands']) if info.get('inputMode','fresh-import')=='fresh-import' else
                info['inputMode']=='copy-of-verified-import' and not info['commands'] and
                info['baseline']==read(root.parents[2]/'study/evidence/native/Candidate.json')['source']),
            'eda.control','source')
        for row in read(root/'summary.json'):
            tag=row['id']
            require(tag.replace('-','').isalnum()and tag.isascii(),'eda.control','invalid tag')
            p=root/(tag+'.json')
            r=read(p)
            a=validate_editor(r,info['client'])
            t=row['entry']
            dx,dy=t['endX']-t['startX'],t['endY']-t['startY']
            microns=round(math.hypot(dx,dy)*MM*1000,7)
            require(row['hash']==digest(p.read_bytes())and row['measuredUm']==microns and
                abs((t['startX']-info['initial']['startX'])*MM*1000-row['shiftUm'])<.001 and
                dx>0 and (abs(dx-dy)<1e-6 if row['diagonal']else dy==0) and
                all(v==info['initial'][k] for k,v in t.items() if k not in ('startX','endX','endY')) and
                [v['id']for v in a['direct']]==[key['key'],info['control']] and
                [v['found']for v in a['direct']]==[row['found'],True] and
                row['lines']==a['lines']==d['enumeration']['Candidate']['loaded']+int(row['found']) and
                row['violations']==a['drc']['totalCount'],'eda.control','changed length observation')
            rows.append({k:v for k,v in row.items()if k not in ['entry']})
    require(len(set(r['id']for r in rows))==len(rows),'eda.control','duplicate case')
    bounds={}
    for diag,k in [(True,'diagonal'),(False,'axis')]:
        points=[r for r in rows if r['diagonal']==diag and r['shiftUm']==0]
        low=max(r['measuredUm']for r in points if not r['found'])
        high=min(r['measuredUm']for r in points if r['found'])
        bounds[k]=dict(largestMissing=low,smallestFound=high,separated=low<high)
    return dict(values=rows,bounds=bounds)

def compared(root,d):
    packet=read(root/'documents/compare.json')
    known=read(root.parents[1]/'study/evidence/native/Candidate.json')
    t=packet['tests']
    require(packet['input']==known['inputArchive']==d['delta']['candidate']
            and packet['scriptHash']==digest((root/'scripts/compare_docs.js').read_bytes())
            and packet['editor']==d['study']['client'] and packet['inputMode']=='copy-of-verified-import'
            and packet['source']==packet['readback']==known['source']==known['readback']
            and good_commands(packet['commands']),'eda.control','comparison input')
    tags={'ids','reverse','same-board','same-sch','ids-board-active'}
    failed=[k for k,v in t.items()if 'error'in v and v['error']and k not in tags]
    require(len(packet['data'])==6 and all(x['size']>0 for x in packet['data'].values())
            and len(t)==20 and len(failed)==15 and t['same-board']['count']==t['same-sch']['count']==0
            and t['ids']['count']==t['ids']['blankRight']==t['reverse']['blankLeft']==t['reverse']['count']==44
            and t['ids-board-active']['count']==t['ids-board-active']['blankRight']==44
            and {v['object']for v in known['results'][0]['comparison']}==set(t['ids']['objects']),
            'eda.control','comparison outcome')
    return dict(filesUnavailable=len(failed),modes={k:{n:t[k][n]for n in ['count','blankLeft','blankRight']}
            for k in sorted(tags)},receipt=digest((root/'documents/compare.json').read_bytes()))
