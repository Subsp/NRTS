"""Cross-run validation for two independent local experiments."""
from pathlib import Path
import copy
from ..kernel import digest,require
from ..electronics.evidence import fingerprint
from ..electronics.route import Board
from .model import read
from .stage import STAGES
from .management import check_bundle
from .trial import verify_circuit

def differences(a,b):
    left,right=Board.open(a),Board.open(b)
    require(set(left.rows)==set(right.rows),'replay.keys',a.name)
    changed={};counts={}
    for k,(_,value)in left.rows.items():
        other=right.rows[k][1]
        if value==other:continue
        kind=k[0]
        old=copy.deepcopy(value);new=copy.deepcopy(other)
        changes={x for x in set(old)|set(new) if old.get(x)!=new.get(x)}
        if kind=='DOCHEAD':
            require(changes<={'version','updateTime','client'},'replay.header',changes)
        elif kind=='POURED':
            require(changes=={'pourFill'},'replay.pour',changes)
            for q in (old,new):
                for layer in q['pourFill']:layer.pop('id',None)
            require(old==new,'replay.filled','copper geometry differs')
            changes={'pourFill.id'}
        else:
            require(False,'replay.geometry',kind)
        changed.setdefault(kind,set()).update(changes)
        counts[kind]=counts.get(kind,0)+1
    return dict(original=left.checksum,repeated=right.checksum,activeRows=len(left.rows),differentRows=counts,
                 differentValueFields={k:sorted(v) for k,v in changed.items()},sameActiveGeometry=True)

def compare(first,original_study,second,repeated_study):
    phases=[];boards={}
    for folder in (first,second):
        verify_circuit(folder)
        expected=read(folder/'data/manager/pins.json')
        extra,checks,stages=check_bundle(folder,expected)
        m=read(folder/'indices/manager.json')
        require(extra==m['accepted']['evidenceDigest'] and checks==1523 and m['accepted']['linkCount']==236 and
                m['testFixture'] and not m['liveProject'] and not m['accepted']['writeAllowed'] and not m['accepted']['releaseAllowed'] and
                len(m['negative'])==9 and all(q['rejected']for q in m['negative']),'replay.manager','read-only checks')
    x,y=[read(root/'indices/circuits.json') for root in (first,second)]
    require(x['origin']==y['origin'] and x['records']==y['records']and x['groups']==y['groups'],'replay.scenarios','different observations')
    for name in STAGES:
        one,two=[read(i/'indices/stages'/(name+'.json'))for i in (first,second)]
        require(all(one[k]==two[k] for k in ('counts','metrics','decisions','ruleHash','nextAction','reference'))and
                one['pcb']['count']==two['pcb']['count']and one['schematic']['count']==two['schematic']['count'],
                'replay.phase',name)
        phases.append(dict(label=name,issues=one['pcb']['count'],warnings=one['schematic']['count'],
               identicalMetrics=True,identicalDecisions=True,identicalRules=True))
    for board in sorted((original_study/'evidence/boards').glob('*.epcb2')):
        boards[board.name]=differences(board,repeated_study/'evidence/boards'/board.name)
    require(len(boards)==5,'replay.coverage','expected five archived layouts')
    s1,s2=[(j/'evidence/Rainlily_R1_2_study.epro2').read_bytes()for j in (original_study,repeated_study)]
    require(s1==s2,'replay.archive','candidate bytes changed')
    runs=[read(i/'indices/manager.json')['accepted']for i in(first,second)]
    confirmations=[read(j/'evidence/confirmation.json')['counts']for j in(original_study,repeated_study)]
    require(runs[0]['candidate']==runs[1]['candidate']==digest(s1) and runs[0]['submission']!=runs[1]['submission']and
        confirmations==[[0,0,0,0]]*2,'replay.reference','not distinct runs with the same candidate')
    return dict(scope='local-study',inputs=x['origin'],candidate=digest(s1),candidateBytesEqual=True,
      submissions=[r['submission']for r in runs],confirmations=confirmations,activeBoards=boards,
      scenarios=sum(q['total']for q in x['groups'].values()),observations=fingerprint(x['records']),
      identicalScenarioRecords=True,phases=phases,management=dict(links=236,checks=1523,rejected=9),
      writeAllowed=False,releaseAllowed=False)
