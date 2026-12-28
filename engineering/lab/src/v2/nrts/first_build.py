"""One review for an unambiguous register package on a completely empty draft.

Use the ordinary bounded directory reader, register replayer, native compiler,
evidence binder and revision transaction. The temporary row view is in memory.
Nothing, including the source blocks, is attached before the host accepts.
"""
from copy import deepcopy
from dataclasses import dataclass,field
from types import SimpleNamespace

from . import assembly,intake
from .kernel import digest,require
from .store import decode,empty


@dataclass
class Prepared:
    state:dict
    blocks:dict
    folder:str
    transient:dict|None=field(default=None,init=False,repr=False)
    design_inputs:dict=field(default_factory=dict,init=False)
    verified_pairs:int=field(default=0,init=False)

    # Only the read methods needed by assembly.choices and assembly.records.
    roots=None
    frozen=()

    def read(self):
        return 0,self.state

    def source_rows(self,descriptor):
        count=0
        for h in descriptor["blocks"]:
            block=self.blocks.get(h)
            require(block is not None and digest(block)==h,"source.block_integrity",h)
            chunk=decode(block)
            count+=len(chunk)
            yield from chunk
        require(count==descriptor["count"],"schedule.snapshot","record count changed")

    def stage(self,target,rev,plan):
        require(not self.state["issues"],"first.manifest","unresolved register issues")
        require(not plan.rejected and self.design_inputs.keys().isdisjoint(plan.inputs)
                and bool(self.design_inputs)==bool(self.verified_pairs)
                and all(self.state["bindings"][doc]["ext"]==".epro2" for doc in self.design_inputs),
                "first.manifest","unexpected support for the register package")
        self.stage_sources(target,rev,{**plan.inputs,**self.design_inputs})

    def stage_sources(self,target,rev,inputs):
        require(rev==0 and target==empty(),"first.occupied","first draft only")
        require(self.state["bindings"] and not self.state["items"]
                and not self.state["retired"] and self.state["native"]==intake.STARTER
                and not self.state["locked"] and not self.state["pin_names"],
                "first.manifest","unexpected pre-existing declarations")
        require(set(self.state["sources"])==set(self.state["bindings"])==set(inputs)
                and all(row["sha256"]==inputs[key] and row["snapshot"] and not row["links"]
                        for key,row in self.state["bindings"].items()),"first.manifest","input set changed")
        required={h for r in self.state["sources"].values() for h in r["blocks"]}
        require(set(self.blocks)==required and all(digest(block)==h for h,block in self.blocks.items()),
                "source.block_integrity","first draft")
        for field in ("bindings","sources","native","locked","pin_names"):
            target[field]=deepcopy(self.state[field])
        self.transient=target


def capture(lib,key,w,base,progress,expected,*,preview=True,cache=None):
    """Stage all ready sources once. Each caller must also validate its own model inputs."""
    rev,state=w.read()
    require(type(base) is int and base==rev,"edit.conflict",rev)
    require(base==0 and state==empty(),"first.occupied","first draft only")
    cfg=lib.projects[key]
    require(w.roots is None and not w.frozen and cfg["draft"] and "approved" in cfg and
            w.path==lib.workspace(key).path,"access.ingest","host-approved folder only")
    # No silent subset of an inbox, not even a duplicate file.
    folder,rows,pin,pending,blocks,total=intake._plan(lib,key,base,state,preview,cache,progress)
    if expected is not None:
        require(expected==pin,"source.stale","folder changed during review")
    require(rows and len(rows)==len(pending) and all(
        r["status"]=="ready" for r in rows),
        "first.incomplete","review all exceptions separately")
    temp=deepcopy(state)
    for doc,parts,change in pending:
        require(doc not in temp["bindings"],"library.exists",doc)
        change(temp,state,base)
        temp["bindings"][doc].update(inboxPath=parts,inbox=folder.name)
    temp.update(native=dict(intake.STARTER),locked=[],pin_names=[])
    return Prepared(temp,blocks,pin),rows,total


def prepare(lib,key,w,base,progress=None,expected=None):
    pending,rows,total=capture(lib,key,w,base,progress,expected)
    temp=pending.state
    require(not temp["issues"] and not any(r.get("issues") for r in rows) and
            any(b.get("schedules") for b in temp["bindings"].values()) and
            all(b.get("schedules") or b["ext"]==".epro2" for b in temp["bindings"].values()),
            "first.incomplete","not a complete register and design package")
    scopes=assembly.choices(pending,base)
    require(not scopes["unknown"] and len(scopes["choices"])==1,
            "schedule.ambiguous","multiple or incomplete scopes")
    choice,=scopes["choices"]
    require(choice["equipment"] and not choice["invalid"],"first.incomplete","incomplete source group")
    if progress:
        progress(total,total,"")
    records,inputs=assembly.records(lib,key,pending,temp,choice["key"])
    plan=assembly.assemble(records,inputs)
    require(not plan.rejected and set(plan.inputs)=={d for d,b in temp["bindings"].items() if b.get("schedules")},
            "first.incomplete","investigate quarantined records separately")
    from .first_designs import companions
    pending.design_inputs,pending.verified_pairs=companions(lib,key,pending,records,plan,progress,total)
    return pending,plan


def job_for(bundle,plan):
    return dict(kind="first_build",folder=bundle.folder,group=plan.group,compilation=plan.request["sha"])


def _groups(w,rev,staged):
    """Walk only the root projection. Do not issue handles into the uncommitted draft."""
    from . import views
    from .atlas.graph import Graph
    from .atlas.explore import projection as project
    from .atlas.state import Focus
    chart=views._compiled(w,rev,staged)
    graph=Graph(SimpleNamespace(rev=rev,state=staged,chart=chart,w=w,live=True,lib=None))
    part=detail=0
    while True:
        visible=project(graph,Focus("generic",page=part,slice=detail))
        for node in visible["nodes"]:
            node.update(expand="",say="")
        for link in visible["links"]:
            link["say"]=""
        visible.update(selection=None,nav=[],tools=[],choices=[],selectable=[])
        for row in visible.get("rows",()):
            row["say"]=""
        yield visible
        if visible["moreDetails"]:
            detail+=1
        elif visible["moreParts"]:
            part+=1
            detail=0
        else:
            break


def projection(w,rev,staged):
    return next(_groups(w,rev,staged))


def previews(w,rev,staged):
    """Limit pre-rendering work. Only the current group is sent to the browser."""
    from itertools import islice
    groups=list(islice(_groups(w,rev,staged),32))
    return dict(plannedTopology=groups[0],otherGroups=groups[1:],
                moreGroups=bool(groups[-1]["moreDetails"] or groups[-1]["moreParts"]))


def run(lib,key,w,job,preview,progress=None):
    require(w.actor=="workbench" and w.before_save is not None,"access.ingest","trusted writer required")
    inputs,plan=prepare(lib,key,w,job["base"],progress,job["folder"])
    require(all(job.get(k)==v for k,v in job_for(inputs,plan).items()),
            "source.stale","register plan changed")
    result=assembly.apply_plan(w,job,preview,inputs.state,plan,initial=inputs)
    if preview:
        if result["eligible"]:
            result.update(previews(w,job["base"],inputs.transient))
            def names(docs):
                return sorted("/".join(inputs.state["bindings"][d]["inboxPath"]) for d in docs)
            result["registerNames"]=names(plan.inputs)[:6]
            if inputs.design_inputs:
                result.update(designNames=names(inputs.design_inputs)[:6],designs=len(inputs.design_inputs),
                              verifiedPairs=inputs.verified_pairs,physicalApplicability="unknown")
        require(intake.witness(lib,key,progress)==inputs.folder,
                "source.stale","inventory changed during preview")
    return dict(result,attached=len(inputs.state["bindings"]))
