"""Non-executing, local structural probes. No external references are followed."""
from collections import Counter
from pathlib import PurePosixPath
import re
from xml.etree import ElementTree

from .kernel import require
from .sources import decode_text


GROUPS={
    "mechanicalExchange": {".stp",".step"},
    "mechanicalNative": {".sldasm",".sldprt",".ipt",".iam",".catpart",".catproduct",".fcstd"},
    "mesh": {".stl",".obj",".3mf"},
    "optical": {".zmx",".zos",".seq"},
    "cFamily": {".c",".cc",".cpp",".cxx",".h",".hh",".hpp"},
    "build": {".uvprojx",".uvproj",".cmake"},
    "code": {".py",".rs",".s",".vhd",".vhdl",".sv",".v",".ino",".go",".java",".cs"},
}
BY_EXT={ext:group for group,extensions in GROUPS.items() for ext in extensions}
READABLE={"mechanicalExchange","cFamily","build"}


def category(path):
    p=PurePosixPath(path)
    return "build" if p.name.lower()=="cmakelists.txt" else BY_EXT.get(p.suffix.lower())


def counts(rows):
    return dict(Counter(c for r in rows if r["status"] not in ("linked","excluded","depth","missing","unreadable")
                        and (c:=category(r["path"]))))


def exchange(text):
    # Strip quoted strings and comments before recognizing complete records.
    require(text.lstrip().startswith("ISO-10303-21;") and text.rstrip().endswith("END-ISO-10303-21;"),
            "structure.format","Part 21 envelope")
    clean=re.sub(r"'(?:[^']|'')*'|/\*.*?\*/"," ",text,flags=re.S)
    require(clean.isascii() and "'" not in clean and "/*" not in clean and "\x00" not in clean,
            "structure.format","invalid exchange syntax")
    kinds={}
    links=[]
    for record in clean.split(";"):
        match=re.fullmatch(r"\s*#(\d+)\s*=\s*(\w+)\s*\((.*)\)\s*",record,re.S)
        if not match:
            continue
        uid,kind,params=match.groups()
        require(uid not in kinds,"structure.duplicate","duplicate record")
        kinds[uid]=kind
        if kind=="NEXT_ASSEMBLY_USAGE_OCCURRENCE":
            links.append(re.findall(r"#(\d+)",params))
    edges=[(a,b) for refs in links if len(refs)==2 for a,b in [refs]
           if kinds.get(a)==kinds.get(b)=="PRODUCT_DEFINITION"]
    return dict(products=sum(k=="PRODUCT" for k in kinds.values()),
                occurrenceRecords=len(links),unresolved=len(links)-len(edges),
                # File-local references only. Repeated uses are distinct occurrences.
                parentChildExamples=edges[:12],resolvedOccurrences=len(edges))


def inspect(path,data):
    category_name=category(path)
    require(category_name in READABLE,"structure.unsupported","no reader")
    if category_name=="mechanicalExchange":
        # Preserve bytes 1:1. Discard strings and comments before checking the
        # ASCII structural tokens. Never decode a vendor label by guessing.
        return exchange(data.decode("latin-1"))
    text,_=decode_text(data)
    require("\x00" not in text,"structure.format","binary")
    if category_name=="cFamily":
        return dict(includeLines=len(re.findall(r'^[ \t]*#[ \t]*include[ \t]*[<"]',text,re.M)))
    if path.lower().endswith((".uvprojx",".uvproj")):
        require("<!DOCTYPE" not in text and "<!ENTITY" not in text,"structure.format","declarations")
        try:
            root=ElementTree.fromstring(text)
        except ElementTree.ParseError as exc:
            raise ValueError("invalid build configuration") from exc
        require(root.tag=="Project","structure.format","project")
        targets=root.findall("Targets/Target")
        return dict(targetDeclarations=len(targets),
                    fileReferences=sum(len(t.findall("Groups/Group/Files/File")) for t in targets))
    return dict(targetLines=len(re.findall(r"^[ \t]*add_(?:executable|library|custom_target)[ \t]*\(",text,re.I|re.M)))
