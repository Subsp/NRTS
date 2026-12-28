"""One isolated electronics design study. Each operation records a machine-readable receipt.
No path or raw record is accepted from a conversational tool.
"""
from __future__ import annotations
import json
from pathlib import Path
import shutil
from datetime import datetime, timezone
from ..kernel import require,digest
from .archive import check_run,materialize,project_channels,check_roundtrip
from .client import Client,SCRIPT
from .evidence import Basis,fingerprint,decode
from .experiments import measurements,copper,loaded_segments,frozen,profile
from .route import Board,diffs
from .runtime import Runtime
from .intent import run_screen
from .rules import board_rules,history_rules,filter_rules,uncertain_probe

CANDIDATE='Rainlily_R1_2_study.epro2'
NAMES=('Source','Repour','Route','Candidate')
TARGET='c4618bc90a61ece188950bf4408aec64e25d1674191f6389670aa80cfe0b170d'


def utc():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    if not isinstance(value,bytes):
        value=(value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2)+'\n').encode()
    with path.open('xb')as f:
        f.write(value)


def board_at(project):
    file,=(project.parent/'pcb').glob('*.epcb2')
    return Board.open(file)


def project_at(folder):
    path,=folder.rglob("*.eprj3")
    return path


def qualify(basis,e):
    scope=e['scope']
    require(e['summary']['sha256']==TARGET==basis.hashes[basis.design] and e['files']==basis.hashes
           and scope['设计版本']=='R1.2' and scope['依据类型']=='板内设计 非实机'
           and e['orderedMatches']==len(e['links'])==43 and e['connectionMatches']==37 and e['pathMatches']==4
           and e['typeMatches']==len(e['tableParts'])==23
           and e['membership']==dict(expected=193,actual=193,keyMatches=193,missing=[],extra=[]),
           'eda.not_qualified','study is not qualified for this revision, scope or source')


def checked_snapshot(obj,receipt,result):
    require(receipt['source']==receipt['readback'] and receipt['source'].get('pcb/'+obj.path.name)==obj.checksum
            and len(result['grouped'])==2 and result['pinDelta']==0 and result['pinCount']==209 and
            result["ratlines"].get('hasMore') is False and type(result['ratlines']['count']) is int,
            'eda.snapshot','unverified readback or connectivity')
    return loaded_segments(obj,receipt)


def same_measure(a,b):
    keys=("count","categories","rules","failedItems","channelDelta","pinDelta","pinHashes","grouped","ratlines")
    return all(a[x]==b[x]for x in keys) and a["schematic"]["counts"]==b["schematic"]["counts"]


class Study:
    def __init__(self,base,basis=None,evidence=None,*,progress=None):
        self.basis=basis or Basis.read()
        self.e=evidence or self.basis.investigate()
        qualify(self.basis,self.e)
        self.root=Path(base).resolve()
        require(not any(self.root.is_relative_to(p.parent) for p in self.basis.paths.values()),
                'eda.output','private workspace required')
        self.root.mkdir(parents=True)
        self.jobs=self.root/'copies'
        self.jobs.mkdir()
        self.out=self.root/'evidence'
        self.out.mkdir()
        self.notify=progress or (lambda s:None)
        self.client=None
        self.created=utc()
        self.reports={}
        self.boards={}
        self.receipts={}
        self.enumeration={}
        self.controls={}
        self.cases=None
        self.precheck=None
        self.analysis=profile(self.basis,self.e)
        self.stage="Empty"
        self.bind=fingerprint(self.basis.hashes)
        self.manual=False

    def recheck(self):
        self.basis.recheck()
        require(self.bind==fingerprint(self.basis.hashes) and self.e['files']==self.basis.hashes,
                'eda.revision','frozen snapshot required')
        for board in self.boards.values():
            require(digest(board.path.read_bytes())==board.checksum,'eda.stale','source board copy changed')
        if hasattr(self,'delta'):
            require(digest((self.out/CANDIDATE).read_bytes())==self.delta['candidate'],'eda.stale','candidate changed')

    def check(self,stage):
        self.recheck()
        require(self.stage==stage,'eda.order','wrong stage')
    def inspect(self,tag,project,**opts):
        self.recheck()
        self.notify(tag)
        result=self.client.inspect(project,**opts)
        result.update(inputArchive=self.basis.hashes[self.basis.design] if tag=='Source'else
                self.delta['candidate'] if tag.startswith(('Candidate','Fresh')) else None)
        write(self.out/'native'/(tag+'.json'),result)
        self.receipts[tag]=result
        self.recheck()
        return result

    def collect(self,tag,project,probe=()):
        obj=board_at(project)
        receipt=self.inspect(tag,project,probe=probe)
        report=check_run(receipt,self.e)
        audit=checked_snapshot(obj,receipt,report)
        if self.enumeration:
            require(audit['idSetHash']==self.enumeration['Source']['idSetHash'],'eda.line_scope','lines dropped')
            require(audit['missing']==self.enumeration['Source']['missing'],'eda.line_gap','inconsistent enumeration')
        self.boards[tag]=obj
        self.reports[tag]=report
        self.enumeration[tag]=audit
        self.stage=tag
        return report

    def start(self):
        self.check('Empty')
        self.client=Client(self.jobs)
        project=self.client.import_archive(self.basis.data[self.basis.design],'base')
        self.base=project
        r=self.collect('Source',project)
        require(r['state']=='failed' and r['failedItems']==0,'eda.seed','an actionable board is required')
        return r

    def repour(self):
        self.check("Source")
        root=self.jobs/'repour'
        shutil.copytree(self.base.parent,root)
        path=project_at(root)
        first=self.inspect('RepourWrite',path,repour=True)
        before=first['results'][0]
        require(before['saved'] is True and before['rebuilt']==1 and
                before['drc']['totalCount']==self.reports['Source']['count'] and before['drc']['failedItems']==0,
                'eda.fill','rebuild failure')
        result=self.collect("Repour",path)
        require(before['after']['state']=='failed' and before['after']['failedItems']==0 and
                before['after']['totalCount']==result['count'] and result['count']<self.reports['Source']['count']
                and frozen(self.boards['Repour'])==frozen(self.boards['Source']),
                'eda.fill','inconsistent rebuild')
        return result

    def search(self,extra_um=10,budget=1600):
        self.check("Repour")
        require(type(extra_um)is int and 0<=extra_um<=100,'eda.margin','micrometres')
        report=self.receipts['Repour']['results'][0]['drc']
        self.cases=self.boards['Repour'].candidates(report,extra_mm(extra_um),budget)
        require(len(self.cases)==2 and all(x["exhaustive"]for x in self.cases),"eda.incomplete","search")
        self.budget=budget
        self.precheck=None
        self.screen((0,0))
        return self.cases

    def screen(self,ranks):
        self.check('Repour')
        self.notify('RoutingIntent')
        self.precheck=run_screen(Runtime(),self.basis,self.boards['Repour'],self.cases,ranks,self.bind)
        self.recheck()
        return self.precheck[1]

    def trial(self,ranks=(0,0)):
        self.check("Repour")
        require(self.cases is not None and self.precheck is not None,'eda.order','search first')
        require(len(ranks)==len(self.cases) and all(type(i)is int and 0<=i<c['feasible']
            for i,c in zip(ranks,self.cases)),'eda.no_candidate','no choice for requested clearance')
        if self.precheck[1]['binding']['selection']!=list(ranks):
            self.screen(ranks)
        text,proof=self.precheck
        require(proof['eligible']and proof['binding']['search']==fingerprint(self.cases)
            and proof['binding']['board']==self.boards['Repour'].checksum and
            proof['binding']['selection']==list(ranks),'eda.intent','model rejected the proposed layout')
        self.intent=fingerprint(proof)
        write(self.out/'intent/RoutingIntent.sysml',text)
        write(self.out/'intent/RoutingIntent.json',proof)
        dest=self.jobs/'trial'
        self.plan=self.boards['Repour'].apply_trial(dest,self.cases,ranks)
        self.ranks=list(ranks)
        result=self.collect('Route',project_at(dest))
        require(result["categories"]=={'Netlist Error':1} and result['pinDelta']==0 and
                result['ratlines']['count']==0,'eda.recheck','variant has residual non-netlist issues')
        return result

    def propose(self):
        self.check("Route")
        source,repour,routed=[self.boards[k] for k in NAMES[:3]]
        channels=project_channels(routed,self.receipts['Route'],self.e)
        raw=self.basis.data[self.basis.design]
        data,delta=materialize(raw,self.basis.hashes[self.basis.design],source,repour,routed,self.plan,channels)
        self.roundtrip=check_roundtrip(raw,data,delta)
        write(self.out/CANDIDATE,data)
        self.delta=delta
        self.channels=channels
        self.final=self.client.import_archive(data,'candidate')
        ids=[l["key"]for l in self.enumeration['Source']['missing']]
        ids+=[self.plan["operations"][0]["primitive"]]
        result=self.collect("Candidate",self.final,ids)
        candidate=self.boards["Candidate"]
        require(result['channelDelta']==0 and result['ratlines']['count']==0 and result['count']==0
             and frozen(source)==frozen(candidate) and candidate.lines==routed.lines
             and copper(candidate)['geometry']==copper(repour)['geometry']
             and all(candidate.rows['COMPONENT',k][1]['attrs']['Channel ID']==v for k,v in channels.items()),
             'eda.readback','reimported candidate mismatch')
        self.recheck()
        return result

    def repeat(self):
        self.check('Candidate')
        again=self.inspect("CandidateReopen",self.final)
        r=check_run(again,self.e)
        checked_snapshot(self.boards['Candidate'],again,r)
        require(same_measure(self.reports['Candidate'],r) and r['checkedAt']!=self.reports['Candidate']['checkedAt'],
                'eda.repeat','cached or inconsistent result')
        path=self.client.import_archive((self.out/CANDIDATE).read_bytes(),'fresh')
        rebuilt=self.inspect("FreshRebuild",path,repour=True)
        row=rebuilt['results'][0]
        require(row["saved"] and row['rebuilt']==1 and row['drc']['totalCount']==0 and row['drc']['failedItems']==0
             and row['after']['totalCount']==0 and row['after']['failedItems']==0,
             'eda.rebuild','failed repeated repour')
        fresh=self.inspect("FreshReopen",path)
        freshBoard=board_at(path)
        rep=check_run(fresh,self.e)
        checked_snapshot(freshBoard,fresh,rep)
        require(same_measure(rep,r) and copper(freshBoard)['geometry']==copper(self.boards['Candidate'])['geometry']
                and frozen(freshBoard)==frozen(self.boards['Candidate']) and freshBoard.lines==self.boards["Candidate"].lines,
                'eda.unstable','persistence')
        self.repeatAudit=dict(checkedAt=[self.reports["Candidate"]["checkedAt"],r['checkedAt'],row['after']['checkedAt'],rep['checkedAt']],
            counts=[self.reports["Candidate"]["count"],r['count'],row['after']['totalCount'],rep['count']],
            repoured=True,copperAfterSave=copper(freshBoard),copperBeforeSave=copper(self.boards['Candidate']),
            contourUnchanged=True,copies=2)
        self.stage='Repeated'
        return self.repeatAudit

    def evaluate(self,rt=None):
        self.check('Repeated')
        rt=rt or Runtime()
        self.notify('OpenSysML')
        mapping=rt.mapping(self.basis,self.e)
        write(self.out/'crosswalk.json',mapping)
        self.xref=mapping
        metrics={k:measurements(self.boards[k],self.boards['Source'],self.reports[k],self.cases,self.e)for k in NAMES}
        write(self.out/'measurements.json',metrics)
        self.metrics=metrics
        self.runtime=rt.identity
        self.evaluations={}
        cases=[board_rules(k,metrics[k],dict(source=self.bind,receipt=self.reports[k]['evidence'],
            geometry=self.boards[k].checksum,mode=k))for k in NAMES]
        cases.extend([history_rules(self.analysis['history'],dict(source=self.bind,scope="archived-events")),
                      filter_rules(self.analysis['filter'],dict(source=self.bind,scope="exploratory-input"))])
        for model in cases:
            self.notify(model.name)
            text=model.emit()
            result=rt.evaluate(model.name,text,model.rules,self.basis.model)
            write(self.out/'models'/result['file'],text)
            write(self.out/'checks'/(model.name+'.json'),result)
            self.evaluations[model.name]={k:v for k,v in result.items()if k!='outputs'}
        text,negative=uncertain_probe(rt)
        write(self.out/'controls'/negative['file'],text)
        write(self.out/'controls'/'InstanceProbe.json',negative)
        self.controls['instance']=negative['rules'][0]
        self.recheck()
        self.stage='Verified'
        return self.evaluations

    def save(self):
        self.check('Verified')
        raw=dict(source=self.e,profile=self.analysis,reports=self.reports,cases=self.cases,plan=self.plan,delta=self.delta,
            roundtrip=self.roundtrip,confirmation=self.repeatAudit,enumeration=self.enumeration,rules=self.evaluations,
            controls=self.controls,metrics=self.metrics,plot=self.boards["Source"].plot(),routed=self.boards["Candidate"].plot(),
            study=dict(source=self.bind,created=self.created,finished=utc(),ranks=self.ranks,budget=self.budget,intent=self.intent,
                  scriptHash=digest(SCRIPT.read_bytes()),client=self.client.version,
                  clientHash=digest(self.client.exe.read_bytes()),identity=self.runtime))
        for key in ('source','profile','reports','cases','plan','delta','roundtrip','confirmation','enumeration','controls','study'):
            write(self.out/(key+'.json'),raw[key])
        write(self.out/'board.json',dict(source=raw['plot'],routed=raw['routed']))
        self.stage='Saved'
        return raw


def extra_mm(n):
    return n/1000
