"""Replayable user additions to the native model recovered from formal project records.

The generated file is never treated as an arbitrary editable unit. Provenance lives
with the local revision. Its single native text includes compiled user additions.
"""
from dataclasses import dataclass
from copy import deepcopy

from . import native,project_model as model
from .kernel import digest,packed,require


FIELD="formalAdditions"
FILE=model.FILE


def active(state):
    return FIELD in state or (FILE in state.get("native",{}) and any(
        link.get("origin")=="project" for b in state["bindings"].values() for link in b["links"]))


def manual(state):
    return set(state.get(FIELD,{}).get("manual",()))


def sources(state):
    from .intake import identity
    result={}
    for doc,b in state["bindings"].items():
        path=tuple(b.get("inboxPath") or ())
        if not path or any(x.startswith(".") for x in path[:-1]):
            continue
        if path[-1]=="对象.json" or path==("关系.json",):
            require(b.get("snapshot") and doc==identity(path) and path not in result,
                    "project.snapshot","project records")
            result[path]=doc
    require(("对象.json",) in result,"project.incomplete","no project root")
    return result


def stored(w,state):
    """Reproduce the exact input rows without trusting a compiler origin or a label."""
    objects,relations={},None
    for path,doc in sources(state).items():
        rows=list(w.source_rows(state["sources"][doc]))
        require(all(r["locator"]=={"line":i} for i,r in enumerate(rows,1)),
                "project.snapshot","formal line")
        raw="\n".join(r["text"] for r in rows)
        require(state["bindings"][doc]["sha256"] in (digest(raw.encode()),digest(raw.encode("utf-8-sig"))),
                "project.snapshot","formal bytes")
        record=(doc,*model.records(raw))
        if path==("关系.json",):
            relations=record
        else:
            objects[path[:-1]]=record
    return model.prepare(objects,relations)


def regenerated(state,source):
    text,citations,info=source
    docs={doc for doc,*_ in citations}
    expected=dict(items=state["items"],native={FILE:text},bindings={doc:dict(links=[]) for doc in docs})
    model.bind(expected,(dict(info,fileHash=digest(text.encode())),citations))
    return {doc:b["links"] for doc,b in expected["bindings"].items()}


def attest(state,source):
    """The original subjects and every field citation must still reproduce exactly."""
    expected=regenerated(state,source)
    observed={doc:[v for v in b["links"] if v.get("origin")=="project"]
              for doc,b in state["bindings"].items() if any(l.get("origin")=="project" for l in b["links"])}
    require(observed==expected,
            "project.stale","changed formal citations")
    return dict(source[2],fieldCitations=sum(map(len,observed.values())))


def inputs(state):
    return {doc:state["bindings"][doc]["sha256"] for doc in sources(state).values()}


def verify_files(lib,key,w,state):
    source=model.prepare(*model._inputs(lib,key,w,state))
    facts=attest(state,source)
    history=state.get(FIELD)
    if history:
        require(history["inputs"]==inputs(state) and history["basis"]==digest(source[0].encode()) and
                history["result"]==digest(state["native"][FILE].encode()),"project.stale","changed formal baseline")
    else:
        require(source[0]==state["native"][FILE],"project.stale","model different")
    return facts


def for_file(items):
    return {k:v for k,v in items.items() if v["file"]==FILE}


def replay(state,text,batches):
    """Only host-checked typed edits. Protect the generated index after *each* command."""
    from .authoring import Composer
    require(type(batches) is list and len(batches)<=32 and
            all(type(batch) is list and 1<=len(batch)<=12 for batch in batches) and
            sum(map(len,batches))<=96,"project.extension_size","history bounds")
    files=dict(state["native"])
    files[FILE]=text
    items,_=native.compile_model(files)
    protected=for_file(items)
    for batch in batches:
        composer=Composer(dict(items=items,native=files,bindings={},locked=state.get("locked",[])),[FILE])
        for cmd in batch:
            composer.step(cmd)
            require(all(composer.items.get(uid)==value for uid,value in protected.items()),
                    "project.protected","generated declarations")
        items,files=composer.items,composer.files
    if not batches:
        return files,items,None
    record=dict(inputs=inputs(state),basis=digest(text.encode()),result=digest(files[FILE].encode()),
                batches=deepcopy(batches),manual=sorted(for_file(items).keys()-protected.keys()))
    return files,items,record


def validate(w,state):
    text,claims,info=stored(w,state)
    facts=attest(state,(text,claims,info))
    record=state.get(FIELD)
    if FIELD in state:
        require(isinstance(record,dict) and record.get("batches"),"project.stale","missing edit records")
        files,items,reviewed=replay(state,text,record["batches"])
        require(state["native"]==files and items==state["items"] and record==reviewed,
                "project.stale","edit replay mismatch")
    else:
        require(state["native"][FILE]==text,"project.stale","unrecorded edit")
    return facts


@dataclass(frozen=True)
class Extension:
    before: str
    after: str
    prior: str
    history: dict|None
    originals: dict

    @property
    def request(self):
        return dict(formalAdditions=digest(packed([self.before,self.after,self.prior,self.history,self.originals]).encode()))

    def stage(self,state,files):
        require(self.before==digest(state["native"][FILE].encode()) and self.after==digest(files[FILE].encode())
                and self.prior==digest(packed(state.get(FIELD)).encode()),"project.stale","addition changed")
        # As for a generated assembly, stage only the exact claims scheduled for
        # full rebinding. An unrelated witness stays under normal dependency review.
        for doc,original in self.originals.items():
            require(state["bindings"][doc]["links"]==original,"project.stale","binding order or contents")
            state["bindings"][doc]["links"]=[l for l in original if l.get("origin")!="project"]
        if self.history:
            state[FIELD]=self.history
        else:
            state.pop(FIELD,None)

    def finish(self,w,state):
        # Re-decode the committed input rows and bind on the FINAL compiler index.
        # An altered subject, owner, endpoint, quote, position or status rejects the
        # whole transaction. Nothing submitted by the model supplies these fields.
        actual=regenerated(state,stored(w,state))
        require(actual.keys()==self.originals.keys(),"project.stale","formal binding set")
        for doc,original in self.originals.items():
            retained=state["bindings"][doc]["links"]
            require(retained==[l for l in original if l.get("origin")!="project"] and
                    actual[doc]==[l for l in original if l.get("origin")=="project"],
                    "project.stale","generated claims changed")
            rows=iter(actual[doc])
            state["bindings"][doc]["links"]=[next(rows) if l.get("origin")=="project" else l for l in original]
        return sum(map(len,actual.values()))


def extend(w,state,files,items,names,commands,undo):
    if FILE not in names or not active(state):
        return
    require(names==[FILE] and FILE in files,"project.protected","one recovered model at a time")
    text,claims,info=stored(w,state)
    attest(state,(text,claims,info))
    history=state.get(FIELD,{})
    require(FIELD not in state or history and history.get("batches"),"project.stale","no formal history")
    batches=history.get("batches",[])
    if batches:
        current,existing,record=replay(state,text,batches)
        require(current==state["native"] and existing==state["items"] and record==history,
                "project.stale","current model replay")
    else:
        require(text==state["native"][FILE],"project.stale","different formal model")
    if undo:
        require(batches,"author.undo","no formal addition")
        revised=batches[:-1]
    else:
        revised=[*batches,commands]
    result,index,record=replay(state,text,revised)
    require(result==files and index==items,"project.stale","addition replay")
    return Extension(digest(state["native"][FILE].encode()),digest(files[FILE].encode()),
                     digest(packed(state.get(FIELD)).encode()),record,
                     {doc:deepcopy(b["links"]) for doc,b in state["bindings"].items()
                      if any(l.get("origin")=="project" for l in b["links"])})
