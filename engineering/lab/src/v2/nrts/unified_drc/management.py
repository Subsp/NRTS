"""Read-only attachment to the existing engineering management contract.
No URL, token, write, approval or branch creation is part of this adapter.
"""
from __future__ import annotations
import argparse,copy
from pathlib import Path
from typing import Literal
from pydantic import Field
from ..kernel import digest,require,Problem
from ..electronics.evidence import Basis,fingerprint
from ..electronics.runtime import Runtime
from ..electronics.handoff import Packet,Strict,Hash,ManagerRef,pins,Receiver
from ..electronics.manager import ManagementContext,bind,inspect_for_manager
from .model import LAW,Model,read,write
from .stage import collect,STAGES
from .batch import check_all

class ModelReceipt(Strict):
    contract:Literal['nrts.circuit-sysml/1.0.0']
    receiver:ManagerRef
    submission:Hash
    candidate:Hash
    snapshot:Hash
    sourceGraph:Hash
    requirementVersion:Hash
    contextHash:Hash
    bindingHash:Hash
    rulesDigest:Hash
    evidenceDigest:Hash
    linkCount:int=Field(gt=0)
    checkCount:int=Field(gt=0)
    unresolvedWarnings:int=Field(ge=0)
    boardIssueCount:int=Field(ge=0)
    status:Literal['pending-human-review']
    writeAllowed:Literal[False]
    releaseAllowed:Literal[False]

def local_fixture(packet,graph):
    """Test-only host context. No live project or remote ids are assumed."""
    b=packet.DesignBasis
    return dict(contract='nrts.circuit-context/1.0.0',projectId='local-test-project',branchId='local-test-branch',
        commitId='test-'+packet.key()[:24],rootElementId='test-root',submission=packet.key(),snapshot=b.snapshot,
        requirementVersion=b.requirementVersion,sourceGraph=b.sourceGraph,configuration=b.configuration,revision=b.revision,
        condition=b.condition,elementsByQualifiedName={r['path']:dict(elementId='test-element-%04d'%j,
           endpointHash=r['endpointHash'])for j,r in enumerate(graph['bindings'])})

def check_bundle(out,expected):
    trial=read(out/'indices/trial.json')
    lib=digest((out/'models'/LAW.name).read_bytes())
    require(lib==digest(LAW.read_bytes())==trial['rules'] and not trial['releaseAllowed']and not trial['writeAllowed'],
            'management.policy','unexpected rights or library')
    stages=[]
    for name in STAGES:
        g=read(out/'indices/stages'/(name+'.json'))
        require(fingerprint(g)==trial['stages'][name]['pin'] and g['reference']==trial['origin'] and
                 g['ruleHash']==trial['stages']['Source']['ruleHash']and not g['releaseAllowed'],
                'management.binding',name)
        require(g['metrics']['table']==fingerprint(read(out/'data/stages'/(name+'Distances.json'))),
                'management.stale',name)
        stages.append(g)
    circuits=read(out/'indices/circuits.json')
    require(fingerprint(circuits)==trial['circuit']['snapshot']and circuits['origin']==trial['origin'],
          'management.circuit','foreign revision')
    evidence={'trial':trial,'stages':stages,'circuits':circuits,'rules':lib,'expected':expected}
    refs=circuits['models']+[ref for item in stages for ref in item['models']]
    actual=collect(out,refs)
    return fingerprint(evidence),len(actual),stages

def inspect_addendum(root,out,basis,expected,expected_digest,read_current,*,runtime):
    """Caller pins both the validated submission AND the extra rule set. Check the branch before and after."""
    root=Path(root);out=Path(out)
    context=ManagementContext.model_validate(read_current())
    token=context.key()
    verified=inspect_for_manager(root,basis,expected,read_current,runtime=runtime)
    packet=Packet.model_validate(read(root/'interface/submission.json'))
    require(token==verified.contextHash and expected==pins(packet),'management.revision','changed base')
    extra,count,stages=check_bundle(out,expected)
    require(extra==expected_digest,'management.stale','evidence')
    for s in stages:
        label=s['label']
        require(fingerprint(read(root/'evidence/native'/(label+'.json')))==s['receipt'],'management.receipt',label)
        key='Candidate' if label=='CandidateReopen'else label
        require(digest((root/'evidence/boards'/(key+'.epcb2')).read_bytes())==s['archive'],'management.board',label)
    final=stages[-1]
    require(final['pcb']['count']==0 and final['decisions']['boardIssues'] and final['decisions']['errorRows'] and
       ManagementContext.model_validate(read_current()).key()==token,'management.head','required inspection failed')
    receipt=ModelReceipt(contract='nrts.circuit-sysml/1.0.0',receiver=verified.receiver,submission=verified.submission,
        candidate=expected['candidate'],snapshot=verified.snapshot if hasattr(verified,'snapshot')else expected['snapshot'],
        sourceGraph=context.sourceGraph,requirementVersion=context.requirementVersion,contextHash=token,
        bindingHash=verified.bindingHash,rulesDigest=digest(LAW.read_bytes()),evidenceDigest=extra,
        linkCount=verified.linkCount,checkCount=count,unresolvedWarnings=final['schematic']['count'],
        boardIssueCount=final['pcb']['count'],status='pending-human-review',writeAllowed=False,releaseAllowed=False)
    basis.recheck()
    return receipt

def exercise(root,out):
    rt=Runtime()
    packet=Packet.model_validate(read(root/'interface/submission.json'))
    graph=read(root/'evidence/crosswalk.json')
    context=local_fixture(packet,graph)
    expected=read(out/'data/manager/pins.json')
    extra,count,stages=check_bundle(out,expected)
    accepted=inspect_addendum(root,out,Basis.read(),expected,extra,lambda:context,runtime=rt)
    invalid=[]
    for case in ('sourceGraph','requirementVersion','submission','snapshot','configuration','condition','revision',
                   'reversedEndpoint','missingElement'):
        d=copy.deepcopy(context)
        if case in ('reversedEndpoint','missingElement'):
            row=next(k for k in graph['bindings']if len(k['endpoints'])>1 and k['endpoints']!=list(reversed(k['endpoints'])))
            if case=='missingElement':del d['elementsByQualifiedName'][row['path']]
            else:d['elementsByQualifiedName'][row['path']]['endpointHash']=fingerprint(list(reversed(row['endpoints'])))
        elif case in ('sourceGraph','requirementVersion','submission','snapshot'):d[case]='0'*64
        else:d[case]+='-changed'
        try:bind(packet,graph,d)
        except Problem as exc:invalid.append(dict(case=case,rejected=True,reason=exc.code))
        else:raise ValueError('stale attachment accepted: '+case)
    dest=out/'data/manager'
    write(dest/'test-context.json',context)
    write(dest/'attachment.schema.json',ModelReceipt.model_json_schema())
    write(dest/'context.schema.json',ManagementContext.model_json_schema())
    exported=accepted.model_dump(mode='json')
    write(dest/'attachment.json',exported)
    proof=dict(testFixture=True,liveProject=False,accepted=exported,negative=invalid)
    write(out/'indices/manager.json',proof)
    print('linked',accepted.linkCount,accepted.checkCount,len(invalid),accepted.status,flush=True)
    return proof
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args()
    exercise(a.root,a.out)
