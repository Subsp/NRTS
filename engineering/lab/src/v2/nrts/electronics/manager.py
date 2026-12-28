"""Pure adapter for an engineering manager. A host supplies the trusted version and link identities.
The packet is always immutable. A successful binding conveys no write or review authority.
"""
from __future__ import annotations

from typing import Literal,Annotated
from pathlib import Path
from pydantic import Field,model_validator
from ..kernel import require
from .handoff import Strict,Hash,Text,Packet,Receiver,ManagerRef
from .evidence import fingerprint
from .snapshot import read

Identifier=Annotated[str,Field(min_length=1,max_length=300,pattern=r'^\S+$')]


class RemoteLink(Strict):
    elementId:Identifier
    endpointHash:Hash


class ManagementContext(Strict):
    contract:Literal['nrts.circuit-context/1.0.0']
    projectId:Identifier
    branchId:Identifier
    commitId:Identifier
    rootElementId:Identifier
    submission:Hash
    snapshot:Hash
    requirementVersion:Hash
    sourceGraph:Hash
    configuration:Text
    revision:Text
    condition:Text
    elementsByQualifiedName:dict[Text,RemoteLink]=Field(min_length=1,max_length=5000)

    @model_validator(mode="after")
    def unique_elements(self):
        occupied=[self.rootElementId]+[x.elementId for x in self.elementsByQualifiedName.values()]
        if len(occupied)!=len(set(occupied)):
            raise ValueError("ambiguous element identifiers")
        return self


class ReviewAttachment(Strict):
    contract:Literal['nrts.circuit-attachment/1.0.0']
    receiver:ManagerRef
    contextHash:Hash
    submission:Hash
    bindingHash:Hash
    change:Hash
    verification:Hash
    review:Hash
    linkCount:int=Field(ge=1)
    issueCount:int=Field(ge=0)
    decision:Literal['pending-human-review']
    releaseAllowed:Literal[False]
    writeAllowed:Literal[False]


def bind(packet,graph,context):
    """Build a sidecar from already validated inputs. Bind by qualified name AND ordered endpoints."""
    reference=ManagementContext.model_validate(context)
    basis=packet.DesignBasis
    require(reference.submission==packet.key()and reference.snapshot==basis.snapshot and
            reference.sourceGraph==basis.sourceGraph==graph['sourceModelHash'] and
            reference.requirementVersion==basis.requirementVersion and reference.configuration==basis.configuration
            and reference.revision==basis.revision and reference.condition==basis.condition,
            'eda.management_revision','stale design context')
    local=graph["bindings"]
    expected=reference.elementsByQualifiedName
    require(len(local)==len(expected)==len({x["path"]for x in local})==graph['edges']
        and {x["path"]for x in local}==set(expected),'eda.management_coverage','unmapped or ambiguous links')
    bindings=[]
    for row in local:
        target=expected[row['path']]
        require(row['endpointHash']==target.endpointHash==fingerprint(row['endpoints']),
            'eda.management_endpoints','actual endpoint ordering required')
        bindings.append(dict(qualifiedName=row['path'],local=row['native'],remote=target.elementId,ends=target.endpointHash))
    bindings.sort(key=lambda x:x['qualifiedName'])
    home=ManagerRef(projectId=reference.projectId,branchId=reference.branchId,commitId=reference.commitId,
                    elementId=reference.rootElementId)
    return ReviewAttachment(contract='nrts.circuit-attachment/1.0.0',receiver=home,contextHash=reference.key(),
        submission=packet.key(),bindingHash=fingerprint(bindings),change=packet.ChangeSet.key(),
        verification=packet.VerificationRun.key(),review=packet.ReviewDecision.key(),linkCount=len(bindings),
        issueCount=len(packet.VerificationRun.openIssues),decision='pending-human-review',releaseAllowed=False,writeAllowed=False)


def inspect_for_manager(root,basis,pins,read_current,*,runtime):
    """The caller owns live storage and authentication. Read the branch twice and revalidate the packet."""
    root=Path(root)
    expected=ManagementContext.model_validate(read_current())
    expected_key=expected.key()
    receiver=Receiver()
    accepted=receiver.inspect(root,basis,pins,runtime=runtime)
    from ..kernel import digest
    from .evidence import decode
    packet=Packet.model_validate(read(root/'interface'/'submission.json'))
    graph=(root/'evidence'/'crosswalk.json').read_bytes()
    require(accepted['submission']==packet.key() and digest(graph)==packet.VerificationRun.crosswalk,
            'eda.stale_submission','binding changed')
    proposal=bind(packet,decode(graph),expected)
    require(ManagementContext.model_validate(read_current()).key()==expected_key==proposal.contextHash,
            'eda.management_revision','branch head moved during inspection')
    basis.recheck()
    return proposal
