"""A bounded NRTS agent toolset. Thresholds, rules, evidence folders and publication are never agent inputs."""
import argparse
from pathlib import Path
from typing import Literal
from ..agent.contract import tool,Ledger,result,describe
from ..agent.gateway import Gateway
from ..kernel import digest,require
from ..electronics.agent import TrialProject,Margin,Rank
from ..electronics.client import disk
from ..electronics.study import Study,utc,board_at,NAMES
from ..electronics.evidence import Basis,fingerprint
from ..electronics.runtime import Runtime
from ..electronics.archive import check_run
from ..electronics.handoff import export,pins,Receiver
from .stage import run_stage,collect
from .batch import init
from .model import read,write,LAW

def log(*v):print(utc(),*v,flush=True)
def verify_circuit(folder):
    circuits=read(folder/'indices/circuits.json')
    checks=collect(folder,circuits['models'])
    require(len(checks)==circuits['verification']['checked']==circuits['verification']['agreed'],'trial.bench','coverage')
    tests={}
    for label,primary in circuits['primary'].items():
        r,=[r for r in circuits['records'][label]if r['name']==primary]
        seen=[v['ok'] for v in checks.values() if v.get('case')==primary]
        require(len(seen)==len(r['assertions'])>0 and all(seen) and r['ok'],'trial.bench',label)
        tests[label]=len(seen)
    require(all(x['ok'] for x in checks.values() if x['domain']=='binding'),'trial.bench','source')
    return dict(origin=circuits['origin'],snapshot=fingerprint(circuits),verified=len(checks),primary=tests)
class UnifiedTrial(TrialProject):
    stage='独立试验副本。每一步只能在上一轮模型核验成功后调用。模型试算未通过时不得试改。没有发布和改原件权限。'
    def __init__(self,study,folder,rt):
        super().__init__(study)
        self.root=folder
        self.rt=rt
        self.phases={}
        self.allowed='native_baseline'
        self.bench=verify_circuit(folder)
        require(self.bench['origin']==study.bind,'trial.bench','different revision')
        self.intent=None
        self.library=digest(LAW.read_bytes())
    def allow(self,action):
        self.check()
        require(self.allowed==action and self.library==digest((self.root/'models'/LAW.name).read_bytes())==digest(LAW.read_bytes())
                and self.bench==verify_circuit(self.root),'trial.order',action)
        if self.phases:
            stage=next(reversed(self.phases))
            info=read(self.root/f'indices/stages/{stage}.json')
            require(fingerprint(info)==self.phases[stage]['pin'],'trial.stale',stage)
            collect(self.root,info['models'])
    def admission(self,label,*,board=None,report=None):
        s=self.s
        obj=run_stage(self.root,label,board or s.boards[label],s.receipts[label],report or s.reports[label],s.bind,self.rt)
        require(not self.phases or self.phases['Source']['ruleHash']==obj['ruleHash'],'trial.relaxation',label)
        self.phases[label]=dict(pin=fingerprint(obj),ruleHash=obj['ruleHash'],action=obj['nextAction'],
                 boardIssues=obj['pcb']['count'],schematicIssues=obj['schematic']['count'],permitted=obj['nextAction']is not None,
                 slotFailures=obj['metrics']['failed'],verified=obj['verification']['checked'],approval=False)
        self.allowed=obj['nextAction']
        log('gated',label,self.phases[label]['boardIssues'],self.allowed)
    @tool
    def native_baseline(self):
        """在新副本核对设计、原生板级和原理图规则并运行约束模型，确认能否重算覆铜。"""
        self.allow('native_baseline')
        answer=super().native_baseline()
        self.admission('Source')
        return answer
    @tool
    def rebuild_ground(self):
        """只在新副本重算一次地覆铜，核对图层、网络和剩余避让对象。"""
        self.allow('rebuild_ground')
        answer=super().rebuild_ground()
        self.admission('Repour')
        return answer
    @tool
    def explore_clearance(self,extra_micrometres:Margin=10):
        """按微米试算留量，只有模型确认有解，才允许下一步选择两条走线。"""
        self.allow('explore_clearance')
        before=disk(self.s.jobs)
        answer=super().explore_clearance(extra_micrometres)
        text,proof=self.s.precheck
        # A group with no feasible choices emits only HasChoice. It has no fabricated distance or slide.
        expected=2+2*sum(x['feasible']>0 for x in self.s.cases)
        require(before==disk(self.s.jobs)and proof['verified']==proof['agreed']==expected and
            (not proof['eligible'] or expected==6)and proof['hash']==digest(text.encode()),
            'trial.intent','unknown or write during search')
        key='attempt%02d'%self.queries
        write(self.root/'data/intent'/(key+'.sysml'),text)
        write(self.root/'data/intent'/(key+'.json'),dict(micrometres=extra_micrometres,proof=proof,
            source=self.s.bind,disk=fingerprint(before),unchanged=True,eligible=proof['eligible']))
        self.intent=fingerprint(proof) if proof['eligible'] else None
        if proof['eligible']:self.allowed='try_spacing'
        return answer
    @tool
    def try_spacing(self,power_rank:Rank=1,config_rank:Rank=1):
        """对已通过预检的组合试改两组三段线，继续前重新独立计算全部直线与定位孔距离。"""
        self.allow('try_spacing')
        require(self.intent and self.intent==fingerprint(self.s.precheck[1])and self.s.precheck[1]['eligible'],
               'trial.intent','stale')
        answer=super().try_spacing(power_rank,config_rank)
        self.admission('Route')
        return answer
    @tool
    def try_empty_channels(self):
        """核对空白通道对应关系，在试验归档中补齐并重新导入。只生成可逆候选。"""
        self.allow('try_empty_channels')
        answer=super().try_empty_channels()
        self.admission('Candidate')
        return answer
    @tool
    def recheck_candidate(self):
        """两次导入交叉验证，重开和重算后的每份结果都须单独通过模型核查。"""
        self.allow('recheck_candidate')
        answer=super().recheck_candidate()
        for label,board in [('CandidateReopen',self.s.boards['Candidate']),
             ('FreshReopen',board_at(next((self.s.jobs/'fresh').rglob('*.eprj3'))))]:
            self.admission(label,board=board,report=check_run(self.s.receipts[label],self.s.e))
        return answer
    @tool
    def verify_models(self):
        """检查模型和三类电路的基准案例。仅生成待工程人工评审的本地记录。"""
        self.allow('verify_models')
        answer=super().verify_models()
        self.allowed='local_review'
        return answer
    @tool
    def circuit_status(self,kind:Literal['digital','analog','mixed']):
        """读取绑定此版本的三类电路仿真概况，包括预期拒绝的独立反例。"""
        require(self.bench==verify_circuit(self.root),'trial.bench','stale')
        obj=read(self.root/'indices/circuits.json')
        return result(dict(分类=kind,总用例=obj['groups'][kind]['total'],满足全部=obj['groups'][kind]['passing'],
          触发约束=obj['groups'][kind]['failing'],基准用例核验数=self.bench['primary'][kind],依据='行为仿真，未做硬件测量。'))

def channel(ledger):
    require(type(ledger.project)is UnifiedTrial,'trial.context','unexpected project')
    return Gateway(ledger,scoped=False,grouped=False)

def execute(folder,study_root):
    rt=Runtime();init(folder,rt)
    basis=Basis.read()
    study=Study(study_root,basis,progress=log)
    project=UnifiedTrial(study,folder,rt)
    ledger=Ledger(project,limit=26,timeout=3600)
    actions=[]
    def call(name,success=True,**args):
        log('invoke',name,args)
        before=project.allowed
        response=ledger.call(name,args)
        entry=dict(name=name,arguments=args,expectedSuccess=success,reply=response,before=before,after=project.allowed)
        actions.append(entry)
        write(study_root/'steps'/('%02d.json'%len(actions)),entry)
        if response['ok']!=success:log('failed dispatch',name,response.get('error'))
        require(response['ok']==success and (success or project.allowed==before),'trial.dispatch',[name,response.get('error')])
        return response
    call('coverage')
    call('event_order')
    for k in ('digital','analog','mixed'):call('circuit_status',kind=k)
    call('try_spacing',False)
    call('explore_clearance',False,extra_micrometres=51)
    call('native_baseline')
    call('rebuild_ground')
    call('explore_clearance',extra_micrometres=30)
    require(not study.precheck[1]['eligible'],'trial.negative','unexpected feasible route')
    disk_before=disk(study.jobs)
    call('try_spacing',False)
    require(not (study.jobs/'trial').exists() and disk(study.jobs)==disk_before,'trial.negative','unauthorised edit')
    call('explore_clearance',extra_micrometres=10)
    call('try_spacing')
    call('try_empty_channels')
    call('recheck_candidate')
    call('verify_models')
    require(project.allowed=='local_review'and study.stage=='Saved','trial.status','unfinished study')
    data=dict(mode='deterministic-local-dispatch',remoteInference=False,events=ledger.events,
        actions=actions,registry=describe(ledger.actions),stages=project.phases,circuit=project.bench,
        rules=project.library,origin=study.bind,decision=project.allowed,releaseAllowed=False,writeAllowed=False)
    write(folder/'indices/trial.json',data)
    log('review package')
    packet=export(study_root,basis)
    expected=pins(packet)
    receipt=Receiver().inspect(study_root,basis,expected,runtime=rt)
    require(receipt['submission']==packet.key(),'trial.receiver','wrong packet')
    write(folder/'data/manager/inspection.json',receipt)
    write(folder/'data/manager/pins.json',expected)
    basis.recheck()
    log('completed',packet.key(),study.repeatAudit['counts'])
    return data
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('work',type=Path)
    a=p.parse_args()
    execute(a.folder.resolve(),a.work.resolve())
