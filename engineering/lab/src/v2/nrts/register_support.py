"""Classify exact, scoped declarations. A richer assertion needs a complete source witness."""
from collections import defaultdict
from dataclasses import dataclass

from .kernel import packed
from .schedule import CONTEXT

IDENTITY=(*CONTEXT,"object_id","parent_id","name","quantity")
TYPE=("model","manufacturer","component_revision")
ATTRIBUTE=("property","value","unit")


@dataclass(frozen=True)
class Finding:
    status: str
    fields: dict | None
    reason: str
    differences: tuple=()


def covers(record,fields,keys):
    return all(record["fields"].get(k,"")==fields.get(k,"") for k in keys)


def classify(records):
    """Each record is a document id, snapshot index and original extracted row."""
    first=records[0][2]
    columns=set().union(*(r["fields"] for _,_,r in records))
    varying=tuple(sorted(k for k in columns if len({r["fields"].get(k,"") for _,_,r in records})>1))
    if any(r.get("invalid") for _,_,r in records):
        return Finding("invalid",None,"invalid_record",varying)
    if any(r["table"]!=first["table"] for _,_,r in records):
        return Finding("conflict",None,"different_kinds",varying)
    by_doc=defaultdict(set)
    for doc,_,row in records:
        by_doc[doc].add(packed(row["fields"]))
    if len(set().union(*by_doc.values()))==1:
        return Finding("same" if len(records)>1 else "single",first["fields"],"exact")
    if first["table"]!="equipment":
        # Connections have to specify their own two ends and direction. Parameter
        # reconciliation is handled by the operating profile, not equipment matching.
        return Finding("conflict",None,"independent_declarations",varying)
    if set(IDENTITY)&set(varying):
        return Finding("conflict",None,"identity_mismatch",varying)
    if any(len({r["fields"].get(k) for _,_,r in records if r["fields"].get(k)})>1 for k in varying):
        return Finding("conflict",None,"value_mismatch",varying)
    if len(by_doc)<2 or any(len(keys)>1 for keys in by_doc.values()):
        return Finding("conflict",None,"same_document",varying)
    if not all(first["fields"].get(k) for k in CONTEXT):
        return Finding("conflict",None,"incomplete_scope",varying)
    if set(varying)-set(TYPE+ATTRIBUTE):
        return Finding("conflict",None,"unknown_fields",varying)
    # No Cartesian product of a model number in one source, a revision in
    # another and a rating from a third. At least one literal row has it all.
    needed={k for _,_,r in records for k,v in r["fields"].items() if v}
    witnesses=[r["fields"] for _,_,r in records if all(r["fields"].get(k) for k in needed)]
    if not witnesses or (set(varying)&set(TYPE) and not witnesses[0].get("model")):
        return Finding("conflict",None,"no_complete_witness",varying)
    winner=min(witnesses,key=packed)
    return Finding("enriched" if varying else "same",winner,
                   "complete_witness" if varying else "same_values",varying)
