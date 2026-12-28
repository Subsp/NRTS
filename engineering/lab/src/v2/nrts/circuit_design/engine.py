"""Revision-bound, read-only tool surface and deterministic local design host."""
from __future__ import annotations
from pathlib import Path
import math,time,json,io,copy,hashlib,os
from collections import Counter
from ..agent.contract import Ledger,Answer,Presentation,tool,result
from ..kernel import Problem,digest
from ..electronics.runtime import Runtime
from .input import validate,Halt,check
from .archive import Archive,enc
from .system import emit,parse,validate_native
from .parts import networks,actual_pads,bounds,spec
from .sheet_layout import plan
from .place import place
from .route import route
from .audit import audit
from .native_verify import native_test
from .rules import rulebook
from .bench import simulation

def synthesis(d,stage):
    """Choose by feasibility first, then copper length, vias, access to labels.
    A failed attempt never enters the final CAD archive.
    """
    large=len(d['parts'])>30
    attempts=[];best=None
    for seed in range(10 if large else 6):
        stage('求解布局与双层走线 · 第 '+str(seed+1)+' 轮')
        try:
            p=place(d,seed=seed)
            q=route(d,p,seed=seed,rounds=12 if large else 8)
            independent=audit(d,q)
            record=dict(seed=seed,passes=q['routing']['passes'],unrouted=q['routing']['failed'],
                     firstUnrouted=q['routing']['firstFailed'],geometricFindings=independent['counts'],
                     vias=len(q['vias']),length=q['routing']['length'],labels=len(q['labels']))
            attempts.append(record)
            if q['routing']['failed'] or not independent['ok']:continue
            score=q['routing']['length']+len(q['vias'])*5.5+.23*len(q['tracks'])+7*(len(d['parts'])-len(q['labels']))
            if best is None or score<best[0]:best=score,q,independent
            if large or (seed>=2 and best):break
        except Halt as e:
            if e.code not in ('routeBudget','placement','routeTimeout'):raise
            attempts.append(dict(seed=seed,error=e.code))
    check(best is not None,'unrouted','当前搜索未找到满足布线和几何检查的方案，未生成板图交付件。',attempts)
    _,b,metrics=best
    b['attempts']=attempts
    b['pads']=actual_pads(d['parts'],b['placed'])
    b['boxes']={p['ref']:bounds(p,b['placed'][p['ref']])for p in d['parts']}
    return b,metrics

def compare_source(d,source):
    check(d==parse(source,basis=d if 'origin'in d else None),'source','模型与前一阶段不一致。')

def facts(d):
    return dict(parts=len(d['parts']),ports=sum(len(p['pins'])for p in d['parts']),
          connectedPins=sum(bool(n)for p in d['parts']for n in p['pins']),networks=len(networks(d['parts'])),
          nominalParameters=sum(1 for p in d['parts']if spec(p)['symbol']in ('resistor','capacitor','inductor')),
          explicitLocks=len(d['locks']),keepouts=len(d['keepouts']))

class DesignTools:
    """This host only acts on the submitted proposal. The model cannot choose paths, run
    commands, mutate the source or approve a preview. All artefacts stay in the host."""
    def __init__(self,source,*,basis,rt,native_root,clock,stage,allow_native):
        self.source=source;self.basis=basis
        self.rev=digest(source.encode());self.rt=rt
        self.native_root=native_root;self.using_native=allow_native
        self.stage=stage;self.start=clock;self.steps=[];self.level=0
        self.d=self.receiver=self.sch=self.board=self.geo=self.archive=self.native=self.netlists=None
        self.sim=self.rules=self.ruletext=self.law=None
        self.spice={};self.halted=None
    def check(self):
        check(digest(self.source.encode())==self.rev,'revision','模型修订发生变化，需从头复查。')
    def need(self,n):
        self.check()
        check(self.level==n,'order','前一阶段没有可用的核查回执。')
        if self.d:compare_source(self.d,self.source)
    @tool
    def circuit_model(self):
        """编译电路模型并在工程管理接收端核对接点。"""
        self.need(0)
        self.d=parse(self.source,basis=self.basis)
        self.receiver=validate_native(self.source,self.d,self.rt)
        self.sch=plan(self.d);self.level=1
        return result(dict(**facts(self.d),modelHash=self.rev,receiverPins=len(self.receiver['bindings']),
                           wires=len(self.sch['wires']),assertions=len(self.receiver['assertions'])))
    @tool
    def circuit_simulate(self):
        """从已编译引脚和参数生成电气台架，读回测量。"""
        self.need(1)
        self.sim,self.spice=simulation(self.d)
        self.level=2
        return result(dict(runs=self.sim['runs'],measurements=len(self.sim['checks']),status=self.sim['status'],
                     uncovered=self.sim['goals']-self.sim['evaluatedGoals']))
    @tool
    def circuit_route(self):
        """按模型约束自动布局、双层寻路，提交独立几何复核。"""
        self.need(2)
        check(self.sim['status']!='failed' and self.sim['goals']==self.sim['evaluatedGoals'],
              'electrical','电气指标尚未满足，已停止板图生成。')
        self.board,self.geo=synthesis(self.d,self.stage)
        self.archive=Archive(self.d,self.board,self.sch).build()
        self.level=3
        return result(dict(nets=self.geo['connected'],errors=self.geo['errors'],passes=len(self.board['attempts']),
                           tracks=self.geo['tracks'],vias=self.geo['vias'],sha256=digest(self.archive)))
    @tool
    def circuit_readback(self):
        """用原生工具从隔离副本重新导入并核对全部引脚和铜线。"""
        self.need(3)
        check(self.using_native and self.native_root,'local','本次未启用原生复核。')
        self.native,self.netlists=native_test(self.d,self.board,self.archive,self.native_root)
        self.level=4
        return result(dict(**self.native['summary'],crossDiagnostic=self.native['comparisonRows'],
                     compared=self.native['pins'],passed=self.native['passed']))
    @tool
    def circuit_preview(self):
        """双运行时求值规则。仅交付待用户复核的候选，不产生写入许可。"""
        check(self.level in (2,3,4),'order','需要完成建模和电气测试。')
        blocked=self.sim['status']=='failed' or self.sim['goals']!=self.sim['evaluatedGoals']
        check(self.level==2 and blocked or self.level==(4 if self.using_native else 3),'order','缺少布线或原生复核。')
        compare_source(self.d,self.source)
        self.rules,self.ruletext,self.law=rulebook(self.d,self.board,self.geo,self.sim,self.native,
                                                    self.source,self.rt)
        self.level=5
        return result(dict(checked=self.rules['checked'],matched=self.rules['agreed'],
              blocked=self.rules['blockingFailed'],diagnostic=self.rules['diagnosticFailed'],
              saved=False,approved=False,review='pending-human-review'),'preview',hash=self.rev)
    def perform(self):
        ledger=Ledger(self,timeout=1400)
        start=self.start
        def run(op,label):
            self.stage(label);at=time.perf_counter()
            # A narrow adapter keeps private exception details off the public tool channel.
            fn=ledger.actions[op]
            def envelope(**kwargs):
                try:return fn(**kwargs)
                except (Halt,Problem)as e:
                    self.halted=e
                    raise Problem('circuit.stop','local operation stopped')from e
                except Exception as e:
                    self.halted=e
                    raise
            envelope.tool_args=fn.tool_args;ledger.actions[op]=envelope
            v=ledger.call(op,{})
            if self.halted:raise self.halted
            check(v['ok'],'host','本机工具执行失败。',[v.get('error')])
            self.steps.append(dict(action=op,label=label,seconds=round(time.perf_counter()-at,3),
                      receipt=v['receipt'],summary=v['data'],resultHash=ledger.events[-1]['resultHash']))
        run('circuit_model','编译系统模型并核对逐脚连接')
        run('circuit_simulate','生成电气台架并测量')
        if self.sim['status']!='failed' and self.sim['goals']==self.sim['evaluatedGoals']:
            run('circuit_route','绘制原理图并求解板图')
            if self.using_native:run('circuit_readback','在独立会话中重开工程并核对网表')
        run('circuit_preview','两套内核复核规则与回执')
        ids=[q['receipt']for q in self.steps]
        a=Answer(type='preview',message='本地候选，等待人工复核。',evidence=ids,display=ids[-1])
        pres=ledger.finish(a)
        check(pres.proposal and pres.args['hash']==self.rev and len(ids)==len(ledger.events),'receipt','结果回执与修订不一致。')
        gate=not self.rules['blockingFailed'] and self.board is not None and self.geo['ok'] and (
            self.native is None or self.native['passed'])
        self.preview=dict(transport='nrts.agent.contract.Ledger',actions=self.steps,events=ledger.events,
                    seconds=round(time.perf_counter()-start,3),eligible=gate,mode='candidate'if gate else'blocked',
                    nativeChecked=self.using_native and self.native is not None,
                    decision='pending-human-review',writeAllowed=False,releaseAllowed=False)
        return self

def build(d=None,*,source=None,basis=None,rt=None,native_root=None,stage=lambda s:None,native=True):
    start=time.perf_counter()
    if source is None:
        validate(d,original=basis is not None)
        source=emit(d)
    design=DesignTools(source,basis=basis,rt=rt or Runtime(),native_root=native_root,clock=start,stage=stage,allow_native=native)
    return design.perform()
