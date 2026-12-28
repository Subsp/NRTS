"""Bind explicit engineering schedules to their original document rows.

Document text and row ordinals stay intact. A body paragraph, a Markdown code
example or a cell in an adjacent grid can never supply a missing heading.
"""
from collections import defaultdict
import re

from . import schedule
from .kernel import Problem, require

OPTIONAL={
    "equipment":{"model","manufacturer","component_revision","quantity","property","value","unit"},
    "connection":{"item","circuit","from_role","to_role",*schedule.END_LABELS},
    "parameter":{"object_id","terminal","connection_id","property","value","unit"},
}

MAX_ROWS=4096
MAX_WIDTH=96
MAX_CHARS=3500
FENCE=re.compile(r"^ {0,3}((?:\x60{3,})|(?:~{3,}))")
ALIGN=re.compile(r":?-{3,}:?")
NON_DATA=re.compile(r"示例|举例|无效|废弃|作废|仅供参考|反例|样例|模板|草稿|sample|example|deprecated|obsolete|draft",re.I)


def _parts(text):
    s=text.strip()
    if s.startswith("|"):
        s=s[1:]
    if s.endswith("|"):
        s=s[:-1]
    return [cell.strip() for cell in s.split("|")]


def markdown(rows):
    """Read literal pipe tables with explicit delimiter rows, outside code and HTML."""
    i=0
    fence=None
    html=False
    code_block=None
    sections={}
    while i<len(rows):
        text=rows[i]["text"]
        n=i
        i+=1
        if fence:
            if (len(text)-len(text.lstrip(" "))<=3 and len(text.strip())>=len(fence)
                    and set(text.strip())=={fence[0]}):
                fence=None
            continue
        if html:
            if "-->" in text:
                html=False
            continue
        if code_block:
            if "</"+code_block+">" in text.casefold():
                code_block=None
            continue
        if tag:=re.match(r"^ {0,3}<(pre|code|script|style|textarea|details|template|div)\b",text,re.I):
            name=tag[1].casefold()
            if "</"+name+">" not in text.casefold():
                code_block=name
            continue
        if "<!--" in text:
            html="-->" not in text.split("<!--",1)[1]
            continue
        if m:=FENCE.match(text):
            fence=m[1]
            continue
        if text.startswith(("    ","\t")) or text.lstrip().startswith(">"):
            continue
        if heading:=re.match(r"^ {0,3}(#{1,6})\s+(.+)",text):
            level=len(heading[1])
            sections={k:v for k,v in sections.items() if k<level}
            sections[level]=heading[2]
            continue
        if i>=len(rows) or "|" not in text or text.count("|")>128:
            continue
        separator=rows[i]["text"]
        if "|" not in separator or separator.startswith(("    ","\t")):
            continue
        align=_parts(separator)
        if len(align)<2 or not all(ALIGN.fullmatch(s) for s in align):
            continue
        i+=1
        indices=[n]
        layout=False
        head=_parts(text)
        if len(align)!=len(head):
            layout=True
        while i<len(rows):
            line=rows[i]["text"]
            if "|" not in line or line.lstrip().startswith((">","#","<!--")) or FENCE.match(line):
                break
            if line.startswith(("    ","\t")) or line.count("|")>128 or len(_parts(line))!=len(head):
                layout=True
            indices.append(i)
            i+=1
        excluded=any(NON_DATA.search(s) for s in sections.values())
        prior=n-1
        while prior>=0 and not rows[prior]["text"].strip():
            prior-=1
        if prior>=0 and NON_DATA.search(rows[prior]["text"]):
            excluded=True
        # Do not reinterpret escapes, markup or rich cells as exact cell values.
        rich=any(re.search(r"[\x60\\<>]|!\[|\]\(|~~",rows[k]["text"]) for k in indices)
        yield indices,("layout" if layout else "markup" if rich else "illustrative" if excluded else None)


def word(rows):
    groups=defaultdict(list)
    last=""
    excluded=set()
    for i,row in enumerate(rows):
        loc=row["locator"]
        if "table" not in loc:
            last=row["text"]
            continue
        group=(loc["member"],loc["block"],loc["table"])
        if group not in groups and NON_DATA.search(last):
            excluded.add(group)
        groups[group].append(i)
    for key,indices in groups.items():
        yield indices,("illustrative" if key in excluded else
                       "header_missing" if rows[indices[0]]["locator"]["row"]!=1 else None)


def candidates(rows,ext):
    if ext==".docx":
        yield from word(rows)
    elif ext==".md":
        yield from markdown(rows)


def cells(row,ext):
    if ext==".md":
        return _parts(row["text"])
    return row["text"].split("\t")


def attach(rows,issues,ext):
    """Enrich data rows atomically per document, while retaining ordinary readable text."""
    if len(rows)>MAX_ROWS:
        # The production assembler cannot review a larger source in one pass.
        # Record the reason only if a likely register is encountered.
        overflow=True
    else:
        overflow=False
    partial=any(kind.startswith("source.") for kind,_,_ in issues)
    pending={}
    blocked=[]
    invalid=[]
    for indices,why in candidates(rows,ext):
        first=indices[0]
        head=rows[first]
        header=cells(head,ext)
        mapped=[schedule.ALIASES.get(s.strip().casefold().replace(" ","_")) for s in header]
        known=set(mapped)
        if not ({"object_id","parent_id"}<=known or {"from_id","to_id"}<=known
                or ({"property","value","unit"}<=known and ("object_id" in known or "connection_id" in known))):
            continue
        if why=="illustrative":
            # A marked example is searchable as text, not a source of design records.
            issues.append(("source.register_example",[],dict(head["locator"])))
            continue
        if partial:
            why="partial_document"
        elif overflow or len(header)>MAX_WIDTH:
            why="size"
        elif len(indices)<2:
            why="no_records"
        elif None in known:
            why="unmapped_column"
        elif any(len(rows[n]["text"])>MAX_CHARS for n in indices):
            why="long_row"
        if why:
            blocked.append(("source.register_unresolved",[],dict(head["locator"],reason=why)))
            continue
        label="table_"+str(first+1)
        try:
            parsed=schedule.extract(label,[cells(rows[n],ext) for n in indices])
        except Problem as error:
            blocked.append(("source.register_unresolved",[],dict(head["locator"],reason=error.code)))
            continue
        if not parsed or not parsed[0]:
            blocked.append(("source.register_unresolved",[],dict(head["locator"],reason="no_schema_or_rows")))
            continue
        entries,_=parsed
        kind=entries[0]["table"]
        allowed=set(schedule.CONTEXT)|schedule.REQUIRED.get(kind,set())|OPTIONAL[kind]
        if known-allowed:
            blocked.append(("source.register_unresolved",[],dict(head["locator"],reason="mixed_columns")))
            continue
        for entry in entries:
            n=indices[entry["locator"]["row"]-1]
            raw=rows[n]
            # This is a direct source instance, not a new flattened copy of the table.
            record=dict(entry,text=raw["text"],locator=raw["locator"],headingIndex=first)
            require(n not in pending,"schedule.snapshot","overlapping grids")
            if record.get("invalid"):
                invalid.append(("schedule."+record["invalid"],[],raw["locator"]))
            pending[n]=record
    if blocked:
        issues.extend(blocked)
        return
    issues.extend(invalid)
    for n,record in pending.items():
        rows[n]=record


def replay(data,ext,doc):
    """Use the same readers at intake, proposed model creation and approval."""
    if ext in (".xlsx",".csv"):
        from .sources import load_bom
        return load_bom(data,ext,doc,snapshot=True)[3]
    if ext==".docx":
        from .documents import word
        return word(data)[3]
    if ext==".md":
        from .sources import load_text
        return load_text(data,ext,snapshot=True)[3]
    raise Problem("schedule.snapshot","unsupported register format")
