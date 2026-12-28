"""Verify the stored run against the original input, not against the human-facing dashboard."""
from __future__ import annotations
from pathlib import Path
from ..kernel import digest, require
from ..agent.contract import Answer
from .archive import check_run,materialize,project_channels
from .client import SCRIPT
from .evidence import decode, fingerprint
from .experiments import measurements,copper,loaded_segments,frozen
from .route import Board
from .study import project_at,board_at,write,CANDIDATE,NAMES,same_measure

COPIES={'Source':'base','Repour':'repour','Route':'trial','Candidate':'candidate','FreshReopen':'fresh'}

def capture(root,copies):
    """Isolate the five layout snapshots actually read by the client. Preserve the source bytes."""
    for key,directory in COPIES.items():
        project=project_at(copies/directory)
        path,=(project.parent/'pcb').glob('*.epcb2')
        raw=path.read_bytes()
        report=decode((root/'native'/(key+'.json')).read_bytes())
        require(digest(raw)==report['source']['pcb/'+path.name],'eda.snapshot','board mismatch')
        write(root/'boards'/(key+'.epcb2'),raw)


def ledger_proof(record):
    """Recompute each successful host receipt and validate the model's citations."""
    a=Answer.model_validate(record['answer'])
    entries=record['events']
    receipts=record['receipts']
    numbers=[e['receipt']for e in entries]
    successes=[e['receipt']for e in entries if e['ok']]
    q=record['summary']
    require(numbers==list(range(1,len(entries)+1))and len(entries)<=18 and
       q['calls']==len(entries)and q['successful']==len(successes)and
       set(receipts)=={str(n)for n in successes}and set(a.evidence)<=set(successes)and
       len(a.evidence)==len(set(a.evidence))and (not a.display or a.display in a.evidence)
       and a.type!='preview'and (a.type!='finding'or a.evidence),'eda.ledger','invalid host ledger')
    if record['provider']=='codex':
        s=record['stats']
        require(s['turns']==1 and s['exitCode']==0 and s['toolCalls']==q['calls']+q['rejected'],
                'eda.ledger','invalid provider event count')
    for event in entries:
        if not event['ok']:
            continue
        n=event['receipt']
        response=dict(receipt=n,revision=1,remaining=18-n,ok=True,data=receipts[str(n)],
                      canDisplay=True,preview=False)
        if response['remaining']<=2:
            response['budgetNotice']='请汇总已核对范围、遗漏与阻塞原因。避免重复查询，未完成的任务保留在后续调查。'
        require(fingerprint(response)==event['resultHash'],'eda.ledger','receipt digest')
    return len(successes)


def reconstruct(root,d,basis,reports):
    """Replay the bounded solver, membership checks, delta, archive construction and all geometry."""
    e=d['source']
    for tag in ('RepourWrite','FreshRebuild'):
        reports[tag]=decode((root/'native'/(tag+'.json')).read_bytes())
    require(digest(SCRIPT.read_bytes())==d['study']['scriptHash'],'eda.script','native probe drift')
    for k,r in reports.items():
        require(r['scriptHash']==d['study']['scriptHash']and r['client']==d['study']['client'],
             'eda.toolchain','native version mismatch')
    boards={k:Board.open(root/'boards'/(k+'.epcb2')) for k in COPIES}
    a,p,t,b,f=[boards[k]for k in COPIES]
    for k,board in boards.items():
        expected,=[v for path,v in reports[k]['source'].items()if path.endswith('.epcb2')]
        require(expected==board.checksum and board.uid==e['pcb']and frozen(board)==frozen(a),
                'eda.geometry_identity','layout snapshot')
        audited=loaded_segments(board,reports[k])
        if k in NAMES:
            require(fingerprint(audited)==fingerprint(d['enumeration'][k]),'eda.line_ids',k)
            require(measurements(board,a,d['reports'][k],d['cases'],e)==d['metrics'][k],
                    'eda.metrics','measurements differ')
        require(audited['idSetHash']==d['enumeration']['Source']['idSetHash'],'eda.line_ids','changed enumeration')
    require(fingerprint(a.plot())==fingerprint(d['plot']) and fingerprint(b.plot())==fingerprint(d['routed']),
            'eda.geometry_identity','display data')
    require(reports['RepourWrite']['source']==reports['Source']['source']and
            reports['RepourWrite']['readback']==reports['Repour']['source'] and
            reports['CandidateReopen']['source']==reports['Candidate']['source'] and
            reports['FreshRebuild']['readback']==reports['FreshReopen']['source'],
            'eda.rebuild','unbound snapshot')
    for k,before,after in [('RepourWrite','Source','Repour'),('FreshRebuild','Candidate','Candidate')]:
        r=reports[k]
        for phase,source in [('drc',before),('after',after)]:
            proof=check_run(r,e,phase)
            original=d['reports'][source]
            # Metadata of a write receipt is sampled *after* repour, even for its "before" count.
            require(all(proof[key]==original[key]for key in (
                'count','failedItems','categories','rules','pinDelta','channelDelta','pinHashes','grouped')),
                'eda.rebuild','bad before/after evidence')
    cases=d['cases']
    extra=cases[0]['extraMm']
    require(0<=extra<=0.1 and abs(extra*1000-round(extra*1000))<1e-10,'eda.margin','bad increment')
    replay=p.candidates(reports['Repour']['results'][0]['drc'],extra,d['study']['budget'])
    require(fingerprint(replay)==fingerprint(cases)and len(replay)==2 and all(v['exhaustive']for v in replay),
            'eda.search','solver data')
    ranks=d['study']['ranks']
    require(len(ranks)==len(cases)and all(type(i)is int and 0<=i<c['feasible']for i,c in zip(ranks,cases)),
            'eda.no_candidate','ranks out of range')
    coords=[o for i,c in zip(ranks,cases)for o in c['options'][i]['changes']]
    require(coords==d['plan']['operations'] and d['plan']['inverse']==
       [dict(o,before=o['after'],after=o['before'])for o in reversed(coords)],'eda.plan','selection')
    channels=project_channels(t,reports['Route'],e)
    original=basis.data[basis.design]
    binary,proof=materialize(original,basis.hashes[basis.design],a,p,t,d['plan'],channels)
    require(proof==d['delta']and binary==(root/CANDIDATE).read_bytes()and
            all(b.rows['COMPONENT',k][1]['attrs']['Channel ID']==v for k,v in channels.items()),
            'eda.rebuild_archive','reconstructed archive differs')
    require(t.lines==b.lines==f.lines and copper(b)['geometry']==copper(p)['geometry']==copper(f)['geometry']
            and d['confirmation']['copperBeforeSave']==copper(b)and d['confirmation']['copperAfterSave']==copper(f),
            'eda.persistence','routed geometry or copper changed')
    final=d['reports']['Candidate']
    require(final['count']==final['channelDelta']==final['ratlines']['count']==0 and
            final['ratlines'].get('hasMore') is False and final['pinCount']==209,
            'eda.recheck','candidate has unresolved board violations')
    keys=['Candidate','CandidateReopen','FreshRebuild','FreshReopen']
    sequence=[reports[k]['results'][0]['after' if k=='FreshRebuild' else 'drc']for k in keys]
    times=[x['checkedAt'] for x in sequence]
    require(d['confirmation']['checkedAt']==times==sorted(set(times)) and
          d['confirmation']['counts']==[x['totalCount']for x in sequence]==[0]*4 and
          d['confirmation']['repoured'] is True and d['confirmation']['contourUnchanged'] is True and
          d['confirmation']['copies']==2 and reports['FreshRebuild']['inputArchive']==digest(binary),
          'eda.repeat','confirmation rows')
    if (root/'agent.json').is_file():
        ledger_proof(decode((root/'agent.json').read_bytes()))
