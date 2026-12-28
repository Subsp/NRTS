"""Read-only parameter studies on the same native assertions used by the workspace.

The compact compiler graph supplies references and operand order. It is not an
evaluator. Only the pinned native verifier can produce a trial judgement.
"""
from collections import defaultdict
from decimal import Decimal
import json
import re

from . import native,notation
from .kernel import Problem,UNITS,require

ASSERT="AssertConstraintUsage"
ATTR="AttributeUsage"
OPERATORS=frozenset(("<","<=","==","!=",">=",">"))
MAX_INPUTS=8


def _sides(rows,origins,items):
    """Return operand positions only for a positive binary comparison the compiler actually bound."""
    raw={r["@id"]:r for r in rows}
    ids={v:k for k,v in origins.items()}

    def children(r):
        for name in ("ownedRelationship","ownedRelatedElement"):
            for ref in r.get(name,()):
                yield raw[ref["@id"]]

    def attributes(root):
        stack=[root]
        found=set()
        while stack:
            node=stack.pop()
            for field in ("memberElement","chainingFeature"):
                uid=ids.get((node.get(field) or {}).get("@id"))
                if uid and items[uid]["metaclass"]==ATTR:
                    found.add(uid)
            stack.extend(children(node))
        return sorted(found)

    for uid,e in items.items():
        if e["metaclass"]!=ASSERT or uid not in origins:
            continue
        root=raw[origins[uid]]
        if root.get("isNegated"):
            continue
        results=[x for x in children(root) if x["@type"]=="ResultExpressionMembership"]
        if len(results)!=1:
            continue
        expr=list(children(results[0]))
        if len(expr)!=1 or expr[0]["@type"]!="OperatorExpression" or expr[0].get("operator") not in OPERATORS:
            continue
        operands=[x for x in children(expr[0]) if x["@type"]=="ParameterMembership"]
        if len(operands)!=2:
            continue
        left,right=map(attributes,operands)
        direct={k for k in e["references"] if items[k]["metaclass"]==ATTR}
        if direct and direct==set(left+right):
            yield uid,dict(operator=expr[0]["operator"],left=left,right=right)


def _dependencies(items,root):
    # Preserve the distinction between a referenced expression and its inputs.
    visited={root}
    todo=[root]
    while todo:
        uid=todo.pop()
        for key in items[uid]["references"]:
            if key in visited:
                continue
            visited.add(key)
            if items[key]["metaclass"]==ATTR:
                todo.append(key)
        if len(visited)>256:
            return None
    return visited


def inspect(state):
    require("native" in state,"native.revision","native working copy required")
    sides={}
    def collect(folder,files,rows,items,origins):
        sides.update(_sides(rows,origins,items))
    checks=native.check_state(state,inspect_graph=collect)
    items=state["items"]
    verdicts=checks["verification"]["rules"]
    keys=defaultdict(list)
    for uid,entry in items.items():
        if entry["metaclass"]==ASSERT and not entry.get("anonymous") and not entry.get("projectionOnly"):
            keys[(entry["file"],entry["name"])].append(uid)
    verified=defaultdict(list)
    for i,row in enumerate(verdicts):
        if row["kind"]==ASSERT:
            verified[(row["file"],row["name"])].append(i)
    rows={}
    for key,indices in verified.items():
        # The verifier prints short names. Never zip these to similarly named
        # members or use the order of declarations to resolve a duplicate.
        if len(indices)!=1 or len(keys[key])!=1:
            continue
        uid=keys[key][0]
        refs=_dependencies(items,uid)
        if refs is not None:
            rows[uid]=dict(index=indices[0],refs=refs,comparison=sides.get(uid))
    return dict(hash=checks["modelHash"],verdicts=verdicts,records=rows)


def inputs(state,record):
    items=state["items"]
    refs=[uid for uid in record["refs"] if items[uid]["metaclass"]==ATTR]
    require(len(refs)<=MAX_INPUTS,"rule.large","too many input attributes")
    ordered=sorted(refs,key=lambda uid:(items[uid]["file"],items[uid]["path"]))
    output={}
    for uid in ordered:
        item=items[uid]
        try:
            d=notation.locate(state["native"],item,"attribute")
            start,end,unit=d.literal()
        except Problem as exc:
            if exc.code in {"author.declaration","author.location","author.syntax","author.literal","author.name"}:
                output[uid]=None
                continue
            raise
        value=d.text[start:end]
        if not re.fullmatch(notation.NUMBER,value) or unit not in {*UNITS,""}:
            output[uid]=None
            continue
        output[uid]=dict(unit=unit,value=value,start=start,end=end,file=item["file"],
                         line=d.text.count("\n",0,start)+1)
    return output


def calculated(state,entries):
    """Request observed scalar results, never evaluate expressions in the view or parse annotations."""
    keys={state["items"][k]["path"]:k for k,v in entries.items() if v is None}
    if not keys:
        return {}
    try:
        got=native.evaluate_snapshot(state,0,list(keys))
    except Problem as e:
        if e.code in ("native.eval","native.names"):
            return {}
        raise
    if got["truncated"]:
        return {}
    rows=got["output"].splitlines()
    result={}
    # Preserve the verifier's exact decimal and unit. Unknown formats, ambiguous
    # path delimiters, quantities with an unrecognised unit, and nonfinite
    # answers remain unavailable. Never guess a unit from an attribute name.
    pattern=r"(-?(?:0|[1-9][0-9]*)(?:[.][0-9]+)?(?:[eE][+-]?[0-9]+)?)(?: \[(\w+)\])?"
    if len(rows)!=len(keys):
        return {}
    for line,path in zip(rows,keys):
        key,sep,value=line.partition(" = ")
        if key!=path or not sep:
            return {}
        m=re.fullmatch(pattern,value)
        if m and len(m[1])<=36 and (m[2] is None or m[2] in UNITS):
            result[keys[path]]=dict(value=m[1],unit=m[2] or "")
    return result


def evaluate(state,uid,changes):
    """Accept numeric literals only. No expression, operator, path, type or evidence edits."""
    base=inspect(state)
    record=base["records"].get(uid)
    require(record,"rule.unbound","unique named assertion required")
    require(isinstance(changes,list) and 1<=len(changes)<=4,"rule.changes","one to four inputs")
    entries=inputs(state,record)
    changed={}
    edits=defaultdict(list)
    for c in changes:
        require(isinstance(c,dict) and set(c)=={"id","value","unit","before"} and
                all(isinstance(k,str) for k in c.values()),"rule.changes","closed numerical input")
        key=c["id"]
        row=entries.get(key)
        require(row is not None,"rule.input","not a literal dependency")
        require(key not in changed,"rule.duplicate","duplicate assumption")
        require(c["unit"]==row["unit"],"rule.unit","use the declared unit")
        require(c["before"]==row["value"],"rule.stale","baseline changed")
        require(re.fullmatch(notation.NUMBER,c["value"]),"rule.value","plain decimal only")
        require(Decimal(c["value"])!=Decimal(c["before"]),"rule.unchanged","no numerical change")
        edits[row["file"]].append((row["start"],row["end"],c["value"]))
        changed[key]=c["value"]

    files=dict(state["native"])
    for name,patches in edits.items():
        text=files[name]
        cursor=len(text)
        for start,end,value in sorted(patches,reverse=True):
            require(end<=cursor,"rule.overlap","overlapping declarations")
            text=text[:start]+value+text[end:]
            cursor=start
        files[name]=text
    # A direct scalar literal is also present in the projection. Predict only
    # these exact value fields. Unary minus and unit application are operators,
    # not compact literals. check_state independently rebuilds and compares the
    # entire trial index, including every endpoint and every pinned route.
    expected=dict(state["items"])
    for key,value in changed.items():
        expected[key]=dict(expected[key])
        if not entries[key]["unit"] and not value.startswith("-"):
            number=json.loads(value)
            require(Decimal(str(number))==Decimal(value),"rule.value","would lose precision")
            expected[key]["value"]=number
        else:
            expected[key].pop("value",None)
    candidate=dict(state,native=files,items=expected)
    trial=inspect(candidate)
    before,after=base["verdicts"],trial["verdicts"]
    identity=lambda r:tuple(r.get(k) for k in ("file","kind","line","name","claim"))
    require(base["records"]==trial["records"] and list(map(identity,before))==list(map(identity,after)),
            "rule.contract","trial changed the verification surface")
    i=record["index"]
    return dict(working=base,trial=trial,changes=changed,inputs=entries,
                previousValues=calculated(state,entries),trialValues=calculated(candidate,entries),
                previous=before[i]["status"],result=after[i]["status"],
                otherChanges=[j for j,(a,b) in enumerate(zip(before,after)) if
                              j!=i and a["status"]!=b["status"]])
