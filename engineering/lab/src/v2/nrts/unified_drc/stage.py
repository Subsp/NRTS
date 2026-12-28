"""Native report → SysML → decision, before allowing the next tool call on the disposable copy."""
from __future__ import annotations
import json
from pathlib import Path
from collections import Counter,defaultdict
from ..kernel import digest,require
from ..electronics.route import Board,MM
from ..electronics.evidence import fingerprint
from ..electronics.study import NAMES
from .model import Model,read,write,LAW
from .exchange import translate
from .geometry import resolve,restore_rules,rain_clearance
from .physical import scan_models,mm
from .batch import check_all
STAGES=(*NAMES,'CandidateReopen','FreshReopen')
def raw_view(label,board,receipt,origin):
    first,second=receipt['results']
    r=first['drc']
    require(receipt['source']==receipt['readback'] and board.checksum in receipt['source'].values() and
        all(v['ok']for v in receipt['commands']) and first['uuid']==board.uid and r['failedItems']==0
        and len(r['violations'])==r['totalCount'] and r['state']==('failed'if r['totalCount']else'passed')
        and len(second['pages'])==3,'stage.incomplete',label)
    rules=[dict(type=t,key=k,line=n,value=v)for(t,k),(n,v)in board.rows.items() if t in ('RULE','RULE_SELECTOR','RULE_GROUP','RULE_REGION')]
    meta=dict(source=label+'.epcb2',sample=90+STAGES.index(label),editor=receipt['client'],originalHash=board.checksum,
            boards={board.uid:dict(hash=board.checksum,definitions=rules)})
    attach=dict(snapshot=fingerprint(receipt),origin=origin)
    pcb=dict(kind='layouts',id='pcb-01',doc=dict(uuid=board.uid,name=first['name']),active=dict(active=board.uid,
           components=len(first['refs']),lines=first['lines'],nets=first['nets']),receipt=dict(uuid=board.uid,state=r['state'],
           failedItems=r['failedItems'],count=r['totalCount'],items=r['violations'],checkedAt=r['checkedAt']),**attach)
    sch=dict(kind='schematics',id='sch-01',doc=dict(uuid=second['uuid'],roster=sorted(p['id']for p in second['pages'])),
           active=dict(active=second['uuid'],pages=len(second['pages'])),
           receipt=dict(uuid=second['uuid'],items=second['drc'],count=len(second['drc'])),**attach)
    return meta,pcb,sch

def collect(out,refs):
    checks={}
    for ref in refs:
        rel=Path(ref['file'])
        meta=read(out/'plans'/rel.with_suffix('.json'))
        proof=read(out/'results'/rel.with_suffix('.json'))
        require(meta['ref']==ref and proof['model']==ref['sha256']==digest((out/'models'/rel).read_bytes()) and
               proof['plan']==fingerprint(meta)and proof['library']==digest(LAW.read_bytes()) and
               proof['agreed']==proof['checked']==len(proof['verdicts'])==len(meta['expected']),'stage.stale',ref['file'])
        for t in proof['verdicts']:
            require(t['key']in meta['expected'] and t['agreed'] and t['ok']==meta['expected'][t['key']]['ok']
                    ==(t['receiver']=='holds')==(t['toolkit']=='satisfied'),'stage.split',t['key'])
            path=ref['package']+'::'+t['key']
            require(path not in checks,'stage.repeat',path)
            checks[path]=dict(meta['expected'][t['key']],path=path)
    return checks

def clearance_set(out,stage,board,rules,items,binding,section):
    rows,_=rain_clearance(board.path,rules,items)
    write(out/'data/stages'/(stage+'Distances.json'),rows)
    # A minimum is sufficient for a uniform lower bound. Retain every witness, all observed
    # violations, and the extremum per net, slot and layer. Also keep the exhaustive measurement table.
    buckets=defaultdict(list)
    for row in rows:
        slot=next(k for t,k in row['objects'] if t=='Slot Region')
        buckets[slot,row['layer'],row['net'][0]].append(row)
    retained={min(group,key=lambda t:t['observed'])['objects'] for group in buckets.values()}
    selected=[r for r in rows if r['objects']in retained or not r['ok']]
    refs=scan_models(stage+'Gap',selected,fingerprint([binding,fingerprint(rows)]),out,section=section,mode='slotGeometry')
    worst={}
    for net in ('USB_5V','USB_CC1'):
        r=min((v for v in rows if v['net'][0]==net),key=lambda v:v['observed'])
        worst[net]=dict(key=next(k for t,k in r['objects']if t=='Track'),slot=next(k for t,k in r['objects']if t=='Slot Region'),
          minimum=mm(r['minimum'])[0],observed=mm(r['observed'])[0],margin=mm(r['observed']-r['minimum'])[0])
    return refs,dict(count=len(rows),retained=len(selected),failed=sum(not t['ok']for t in rows),worst=worst,
            table=fingerprint(rows),selected=fingerprint(selected))

def compile_stage(out,stage,board,receipt,report,origin):
    section='stages/'+stage
    meta,pcb,sch=raw_view(stage,board,receipt,origin)
    require(pcb['receipt']['count']==report['count']and report['checkedAt']==pcb['receipt']['checkedAt'] and
          report['pinDelta']==0 and report['failedItems']==0,'stage.report',stage)
    a,refs=translate(meta,pcb,out,section);b,more=translate(meta,sch,out,section);refs+=more
    definitions=restore_rules(out,a,meta['boards'][board.uid],section)
    rule_hash=fingerprint([(t['key'],t['value'])for t in definitions])
    rules=resolve(definitions)
    binding=fingerprint([board.checksum,fingerprint(receipt),rule_hash])
    gaps,metrics=clearance_set(out,stage,board,rules,pcb['receipt']['items'],binding,section)
    refs+=gaps
    m=Model(stage+'Admission',binding,'admission')
    channels={k:v['attrs'].get('Channel ID','')for(t,k),(_,v)in board.rows.items()if t=='COMPONENT'}
    require(len(channels)==58,'stage.channel','component count')
    empty=sum(not ch for ch in channels.values())
    duplicate=sum(n-1 for ch,n in Counter(channels.values()).items()if ch)
    require(empty==report['channelDelta'],'stage.channel',stage)
    m.part('stateFacts',dict(storedLines=len(board.lines),listedLines=pcb['active']['lines'],mismatchedPins=report['pinDelta'],
        incomplete=report['failedItems'],airwires=report['ratlines']['count'],blankInstances=empty,duplicateInstances=duplicate,
        warningRows=report['schematic']['warnings'],errorRows=report['schematic']['errors'],boardIssues=report['count']))
    for tag,value in [('mismatchedPins',report['pinDelta']),('incomplete',report['failedItems']),
          ('airwires',report['ratlines']['count']),('blankInstances',empty),('duplicateInstances',duplicate),
          ('warningRows',report['schematic']['warnings']),('errorRows',report['schematic']['errors']),('boardIssues',report['count'])]:
        m.check('no'+tag.title(),'NoFinding',dict(reported='stateFacts.'+tag),value==0,domain='admission',check=tag)
    m.check('allTracesVisible','ExactCount',dict(observed='stateFacts.listedLines',expected='stateFacts.storedLines'),
        pcb['active']['lines']==len(board.lines),domain='admission',check='enumeration')
    for net,info in metrics['worst'].items():
        key='powerPath' if net=='USB_5V'else 'configPath'
        m.part(key,dict(signalName=net,nearest=info['key'],gapNow=(info['observed'],'mm'),target=(round(info['minimum']+.010,9),'mm')))
        m.check(key+'Reserve','Clearance',dict(observed=key+'.gapNow',minimum=key+'.target'),
              info['observed']>=info['minimum']+.010,domain='admission',check=key)
    refs.append(m.freeze(out,sub=section))
    return refs,a,b,pcb,rule_hash,binding,metrics,empty,duplicate

def run_stage(out,stage,board,receipt,report,origin,rt,*,resume=False):
    refs,a,b,pcb,rule_hash,binding,metrics,empty,duplicate=compile_stage(out,stage,board,receipt,report,origin)
    score=check_all(out,refs,rt,resume=resume)
    checks=collect(out,refs)
    decisions={v['check']:v['ok']for v in checks.values()if v['domain']=='admission'}
    exceptions=[v['path']for v in checks.values()if not v['ok'] and v['domain']=='coverage']
    slot_fails=sum(not v['ok'] for v in checks.values() if v['domain']=='slotGeometry')
    trusted=not exceptions and all(decisions[k]for k in ('mismatchedPins','incomplete','errorRows','duplicateInstances'))
    clean=decisions['boardIssues'] and checks[a['id']+'Index::cleanDocument']['ok']
    free=decisions['airwires'] and slot_fails==0 and decisions['powerPath'] and decisions['configPath']
    if stage=='Source':
        permit=trusted and not clean and any(q['nativeRule']=='Ground pour clearance' and q['occurrences'] for q in a['groups'])
        action='rebuild_ground'
    elif stage=='Repour':
        permit=trusted and decisions['airwires'] and slot_fails>0 and all(q['nativeRule'] in ('safeClearance','')for q in a['groups'])
        action='explore_clearance'
    elif stage=='Route':
        permit=trusted and free and not decisions['blankInstances'] and {q['category']for q in a['groups']}=={'Netlist Error'}
        action='try_empty_channels'
    else:
        permit=trusted and free and clean and decisions['blankInstances']
        action={'Candidate':'recheck_candidate','CandidateReopen':'confirm_rebuild','FreshReopen':'verify_models'}[stage]
    obj=dict(label=stage,reference=origin,modelBinding=binding,archive=board.checksum,receipt=fingerprint(receipt),ruleHash=rule_hash,
          pcb=a,schematic=b,verification=score,models=refs,decisions=decisions,counts=dict(airwires=report['ratlines']['count'],
          blank=empty,duplicated=duplicate,stored=len(board.lines),listed=first_lines(pcb),pins=report['pinCount']),
          nextAction=action if permit else None,metrics=metrics,allClear=all(decisions.values()),releaseAllowed=False)
    write(out/'indices/stages'/(stage+'.json'),obj)
    require(permit,'stage.blocked',stage)
    return obj

def first_lines(pcb):return pcb['active']['lines']
