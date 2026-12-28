"""Versioned, local review interface for the future engineering manager.
A local packet is a submission for review, never a publish token or an approval.
"""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from typing import Annotated,Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator
from ..kernel import require,digest,packed
from .evidence import decode,fingerprint
from .snapshot import check,rerun
from .reconstruction import capture
from .study import write,NAMES,CANDIDATE
from .route import POSITION

Hash=Annotated[str,Field(pattern='^[a-f0-9]{64}$')]
Text=Annotated[str,Field(min_length=1,max_length=500)]
Count=Annotated[int,Field(ge=0)]
FieldName=Literal['startX','startY','endX','endY','attrs.Channel ID','pourFill']
Scalar=str|int|float
Issue=Literal['schematic-warnings','cross-comparator','line-not-enumerated','unbound-firmware','bench-not-physical','unapproved-input-limits']


class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,allow_inf_nan=False,frozen=True)
    def key(self):
        return fingerprint(self.model_dump(mode="json"))


class ManagerRef(Strict):
    projectId:Text|None
    branchId:Text|None
    commitId:Text|None
    elementId:Text|None
    @model_validator(mode='after')
    def complete(self):
        n=sum(bool(v)for v in self.model_dump().values())
        if n not in (0,4):
            raise ValueError("manager reference must be complete or absent")
        return self


class DesignBasis(Strict):
    project:Text
    revision:Text
    configuration:Text
    condition:Text
    origin:Text
    receiver:ManagerRef
    sourceFiles:dict[Text,Hash]
    snapshot:Hash
    boardKey:Text
    baselineArchive:Hash
    requirementVersion:Hash
    approvedClaims:list[Text]=Field(max_length=0)
    frozen:dict[Literal['layout','ruleSet'],Hash]
    allowedFields:dict[Literal['LINE','COMPONENT','POURED'],list[FieldName]]
    sourceGraph:Hash


class Tools(Strict):
    editor:Text
    editorHash:Hash
    script:Hash
    toolkit:Text
    toolkitHash:Hash
    library:Hash
    receiver:Text
    receiverHash:Hash
    implementation:Hash


class DesignStudy(Strict):
    basis:Hash
    output:Literal["isolated-study-only"]
    studyStarted:Text
    purpose:Text
    assumptions:list[Text]
    extraClearanceMm:float=Field(ge=0,le=.2)
    incrementMm:Literal[0.005]
    maxTranslationMm:Literal[0.25]
    searchLimitPerGroup:int=Field(ge=1,le=5000)
    tried:list[Count]=Field(min_length=2,max_length=2)
    feasible:list[Count]=Field(min_length=2,max_length=2)
    selectedZeroBased:list[Count]=Field(min_length=2,max_length=2)
    objective:Literal["min-total-displacement-then-max-clearance"]
    toolchain:Tools
    engineInputs:dict[Text,Hash]
    preflight:Hash|None


class Operation(Strict):
    member:Text
    line:int=Field(ge=1)
    primitive:Text
    kind:Literal['LINE','COMPONENT','POURED']
    fields:list[FieldName]=Field(min_length=1,max_length=4)
    before:dict[FieldName,Scalar]
    after:dict[FieldName,Scalar]
    beforeHash:Hash
    afterHash:Hash
    @model_validator(mode='after')
    def constrained(self):
        fields=set(self.fields)
        if len(fields)!=len(self.fields) or fields!=set(self.before)or fields!=set(self.after):
            raise ValueError('field list mismatch')
        if self.beforeHash==self.afterHash or any(self.before[k]==self.after[k] for k in fields):
            raise ValueError('no change')
        if self.kind=='LINE':
            if not fields<=set(POSITION) or any(type(v) not in (int,float) for v in
                 [*self.before.values(),*self.after.values()]):
                raise ValueError('only numeric endpoint fields are supported')
        if self.kind=='COMPONENT' and (fields!={'attrs.Channel ID'} or self.before['attrs.Channel ID']!=''):
            raise ValueError('only empty channel fields are eligible')
        if self.kind=='POURED' and fields!={'pourFill'}:
            raise ValueError('only filled geometry is eligible')
        return self


class ChangeSet(Strict):
    basis:Hash
    study:Hash
    before:Hash
    candidate:Hash
    operations:list[Operation]=Field(min_length=1,max_length=4096)
    unchangedRecords:Count
    frozenProjection:Hash
    preconditions:list[Text]
    inverse:Literal["restore-original-records-in-reverse-order-from-pinned-source"]
    inverseRecordOrder:list[int]
    sourceByteStreamRestored:Literal[True]


class Stage(Strict):
    name:Literal['Source','Repour','Route','Candidate']
    receipt:Hash
    snapshot:Hash
    violations:Count
    failedItems:Literal[0]
    pins:Count
    pinDifferences:Count
    channelDifferences:Count
    airwires:Count
    schematicErrors:Count
    schematicWarnings:Count
    clearanceMm:dict[Text,float]
    limitMm:dict[Text,float]
    marginMm:dict[Text,float]


class Check(Strict):
    model:Text
    checkId:Text
    line:int=Field(ge=1)
    label:Text
    unit:Text
    value:float|int
    limit:float|int
    relation:Literal["==",">=","<=","<"]
    toolkit:Literal['satisfied','violated','undecided']
    receiver:Literal['holds','fails','unknown']
    status:Literal['satisfied','violated','unresolved']
    @model_validator(mode='after')
    def consistent(self):
        a,b=self.value,self.limit
        ok={"==":a==b,">=":a>=b,"<=":a<=b,"<":a<b}[self.relation]
        if self.status=='unresolved':
            return self
        if ((self.status=='satisfied')!=ok or self.toolkit!=self.status or
                self.receiver!=('holds' if ok else 'fails')):
            raise ValueError("inconsistent verdict")
        return self


class VerificationRun(Strict):
    basis:Hash
    study:Hash
    change:Hash
    candidate:Hash
    finished:Text
    condition:Text
    tools:Hash
    crosswalk:Hash
    stages:list[Stage]=Field(min_length=4,max_length=4)
    assertions:list[Check]=Field(min_length=1,max_length=1000)
    coverage:dict[Text,Count]
    repeatViolationCounts:list[Count]=Field(min_length=4,max_length=4)
    artifacts:dict[Text,Hash]
    openIssues:list[Issue]
    releaseAllowed:Literal[False]


class ReviewDecision(Strict):
    change:Hash
    verification:Hash
    decision:Literal["pending-human-review"]
    reviewer:None
    expiresAt:None
    supersedes:None
    scope:Literal["read-only"]
    reason:Text
    consumeWriteAuthority:Literal[False]


class Packet(Strict):
    contract:Literal['nrts.circuit-review/1.0.0']
    DesignBasis:DesignBasis
    DesignStudy:DesignStudy
    ChangeSet:ChangeSet
    VerificationRun:VerificationRun
    ReviewDecision:ReviewDecision
    @model_validator(mode='after')
    def bound(self):
        b,s,c,v,d=self.DesignBasis,self.DesignStudy,self.ChangeSet,self.VerificationRun,self.ReviewDecision
        if not (b.snapshot==fingerprint(b.sourceFiles) and s.basis==c.basis==v.basis==b.key() and
            c.study==v.study==s.key() and c.before==b.baselineArchive and v.candidate==c.candidate and
            v.change==d.change==c.key() and d.verification==v.key() and v.tools==s.toolchain.key() and
            b.condition==v.condition and b.frozen["layout"]==c.frozenProjection):
            raise ValueError('broken reference or stale revision')
        if b.receiver.projectId is not None:
            raise ValueError('this producer is not connected to a remote project')
        if tuple(x.name for x in v.stages)!=NAMES or len({(x.model,x.checkId)for x in v.assertions})!=len(v.assertions):
            raise ValueError('missing, unordered, or duplicate verification')
        if (len({o.line for o in c.operations})!=len(c.operations) or
            len({(o.kind,o.primitive)for o in c.operations})!=len(c.operations) or
            [o.line for o in reversed(c.operations)]!=c.inverseRecordOrder or
            any(not set(o.fields)<=set(b.allowedFields[o.kind])for o in c.operations)):
            raise ValueError('unapproved operation')
        if datetime.fromisoformat(s.studyStarted)>datetime.fromisoformat(v.finished):
            raise ValueError("time order")
        return self


def tree(root):
    root=Path(root).resolve(strict=True)
    files={}
    for p in sorted(root.rglob('*')):
        require(not p.is_symlink()and not p.is_junction() and p.resolve().is_relative_to(root),
                'eda.unsafe_member','link')
        if p.is_file():
            files[p.relative_to(root).as_posix()]=digest(p.read_bytes())
    return files


def implementation():
    base=Path(__file__).parent
    return fingerprint({name:digest((base/name).read_bytes())for name in
       ('evidence.py','route.py','rules.py','archive.py','study.py','native_check.js','client.py',
        'experiments.py','runtime.py','snapshot.py','handoff.py','agent.py','reconstruction.py','intent.py',
        '../agent/provider.py','../agent/contract.py')})


def build(d,artifacts):
    e,delta,info=d['source'],d['delta'],d['study']
    scope=e['scope']
    signatures=d['metrics']['Source']['signatures']
    overlays={k:v['hash']for k,v in d['rules'].items()}
    b=DesignBasis(project=scope['系统编号'],revision=scope['设计版本'],configuration=scope['构型'],
        condition=scope['工况'],origin=scope["依据类型"],receiver=ManagerRef(projectId=None,branchId=None,commitId=None,elementId=None),
        sourceFiles=e['files'],snapshot=fingerprint(e['files']),boardKey=e['pcb'],baselineArchive=delta['source'],
        requirementVersion=fingerprint(dict(model=e['modelSummary']['hash'],rules=signatures['ruleSet'],constraints=overlays)),
        approvedClaims=[],frozen=signatures,allowedFields=dict(LINE=list(POSITION),COMPONENT=['attrs.Channel ID'],POURED=['pourFill']),
        sourceGraph=e['modelSummary']['hash'])
    ident=info["identity"]
    left,right=ident["current"],ident["receiver"]
    tools=Tools(editor=info['client'],editorHash=info['clientHash'],script=info['scriptHash'],
        toolkit=left['name']+' '+left['version'],toolkitHash=left['sha256'],library=left["library"]["sha256"],
        receiver=right['name']+' '+right['version'],receiverHash=right['sha256'],implementation=implementation())
    s=DesignStudy(basis=b.key(),output="isolated-study-only",studyStarted=info['created'],
        purpose="复算接地覆铜，局部避让定位孔，按相同实例补齐空白通道并复核",
        assumptions=["仅适用于本次四工位虚拟台架修订。额外间距是试验目标。",
                     "探头按理想源计算，电容上浮、衰减和时间常数限值均未批准。",
                     "互锁仅按历史记录次序核对，固件尚未与该板卡绑定。"],
        extraClearanceMm=d['cases'][0]['extraMm'],incrementMm=.005,maxTranslationMm=.25,searchLimitPerGroup=info['budget'],
        tried=[x['tested']for x in d['cases']],feasible=[x['feasible']for x in d['cases']],
        selectedZeroBased=info['ranks'],objective='min-total-displacement-then-max-clearance',toolchain=tools,engineInputs=overlays,
        preflight=info.get('intent'))
    c=ChangeSet(basis=b.key(),study=s.key(),before=delta['source'],candidate=delta['candidate'],
        operations=[Operation.model_validate(o)for o in delta['changed']],unchangedRecords=delta['unchanged'],
        frozenProjection=b.frozen['layout'],preconditions=["按整包摘要锁定输入。","逐项复核记录类型、原生键、行号、旧值及前后行摘要。",
          "必须先核实同一修订、构型和工况。","覆铜值为填充数组摘要，逆向须从锁定原件重取原始字节。"],
        inverse='restore-original-records-in-reverse-order-from-pinned-source',
        inverseRecordOrder=[x['line']for x in reversed(delta['changed'])],
        sourceByteStreamRestored=d['roundtrip']['recordStreamRestored'])
    stages=[]
    for k in NAMES:
        r=d['reports'][k]
        g=d['metrics'][k]['geometry']
        stages.append(Stage(name=k,receipt=r['evidence'],snapshot=r['snapshot'],violations=r['count'],failedItems=r['failedItems'],
                pins=r['pinCount'],pinDifferences=r['pinDelta'],channelDifferences=r['channelDelta'],airwires=r['ratlines']['count'],
                schematicErrors=r['schematic']['errors'],schematicWarnings=r['schematic']['warnings'],
                clearanceMm={key:x['gapMm']for key,x in g.items()},limitMm={key:x['limitMm']for key,x in g.items()},
                marginMm={key:x['marginMm']for key,x in g.items()}))
    checks=[Check(model=name,checkId=x['id'],line=x['line'],label=x['title'],unit=x['unit'],value=x['actual'],limit=x['limit'],
                relation=x['relation'],toolkit=x['toolkit'],receiver=x['receiver'],
                status=x['toolkit'] if x['agreed'] else 'unresolved')
             for name,y in d['rules'].items()for x in y['rules']]
    r=d["reports"]["Candidate"]
    issues=['unbound-firmware','bench-not-physical','unapproved-input-limits']
    if r['schematic']['warnings']:issues.append('schematic-warnings')
    if r["comparator"].get('loaded',{}).get('count')!=0:issues.append('cross-comparator')
    if d['enumeration']['Candidate']['missing']:issues.append('line-not-enumerated')
    v=VerificationRun(basis=b.key(),study=s.key(),change=c.key(),candidate=c.candidate,finished=info['finished'],
        condition=b.condition,tools=tools.key(),crosswalk=artifacts['crosswalk.json'],stages=stages,assertions=checks,
        coverage=dict(ownedPins=r['pinCount'],layoutMemberships=e["membership"]["keyMatches"],relations=e['orderedMatches'],
            boardNets=len(e["networks"]),orderedLinks=d['mapping']['edges'],stateTransitions=len(d["mapping"]["transitions"]),
            verifiedChecks=len(checks),originalAssertions=e['modelSummary']['rules']),
        repeatViolationCounts=d['confirmation']['counts'],artifacts=artifacts,openIssues=issues,releaseAllowed=False)
    decision=ReviewDecision(change=c.key(),verification=v.key(),decision="pending-human-review",reviewer=None,expiresAt=None,
        supersedes=None,scope='read-only',reason="等待图板冲突、原理图警告、短线、需求和实测依据评审。",consumeWriteAuthority=False)
    return Packet(contract='nrts.circuit-review/1.0.0',DesignBasis=b,DesignStudy=s,ChangeSet=c,VerificationRun=v,ReviewDecision=decision)


def export(root,basis,*,copies=None):
    evidence=root/'evidence'
    capture(evidence,copies or root/'copies')
    d=check(evidence,basis)
    for name in basis.model:
        write(evidence/'sources'/name,basis.data[name])
    packet=build(d,tree(evidence))
    out=root/'interface'
    write(out/'submission.json',packet.model_dump(mode='json'))
    schema=Packet.model_json_schema()
    schema["$schema"]="https://json-schema.org/draft/2020-12/schema"
    write(out/'schema.json',schema)
    write(out/'pins.json',pins(packet))
    return packet


def pins(packet):
    return dict(submission=packet.key(),snapshot=packet.DesignBasis.snapshot,
        tools=packet.DesignStudy.toolchain.key(),candidate=packet.ChangeSet.candidate,
        condition=packet.DesignBasis.condition,configuration=packet.DesignBasis.configuration,
        revision=packet.DesignBasis.revision)


class Receiver:
    """Local receive contract. Trusted pins come from the caller; do not trust ones sent by a remote author."""
    def __init__(self):
        self.accepted={}
    def inspect(self,root,basis,expected,*,runtime=None):
        evidence=root/'evidence'
        interface=tree(root/'interface')
        require(set(interface)=={'submission.json','pins.json','schema.json'},'eda.artifacts','interface inventory')
        schema=Packet.model_json_schema()
        schema["$schema"]="https://json-schema.org/draft/2020-12/schema"
        require(decode((root/'interface'/'schema.json').read_bytes())==schema and
             decode((root/'interface'/'pins.json').read_bytes())==expected,'eda.stale_submission','contract mismatch')
        p=Packet.model_validate(decode((root/'interface'/'submission.json').read_bytes()))
        require(pins(p)==expected and p.DesignBasis.sourceFiles==basis.hashes,'eda.stale_submission','caller reference')
        basis.recheck()
        inventory=tree(evidence)
        require(inventory==p.VerificationRun.artifacts,'eda.artifacts','member drift')
        d=check(evidence,basis)
        require(build(d,inventory).key()==p.key(),'eda.tamper','reconstruction')
        require(all(inventory['sources/'+k]==basis.hashes[k]for k in basis.model),'eda.source_model','model files')
        if runtime is not None:
            rerun(evidence,basis,runtime,data=d)
        basis.recheck()
        require(tree(evidence)==inventory and tree(root/'interface')==interface,'eda.artifacts','changed during review')
        receipt=dict(submission=p.key(),review=p.ReviewDecision.key(),status="pending-human-review",
                     links=d['mapping']['edges'],checks=len(p.VerificationRun.assertions),releaseAllowed=False)
        return self.accepted.setdefault(p.key(),receipt).copy()
