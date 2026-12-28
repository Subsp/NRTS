"""Read literal records. No remote references, macro execution or object inference."""
from io import BytesIO
import json
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from .kernel import require
from .sources import MAX, guard_archive


def json_document(data):
    # Keep the original lines. Ambiguous keys cannot silently change an object's identity.
    def unique(pairs):
        result = {}
        for name, val in pairs:
            require(name not in result, "source.duplicate_key", str(name)[:60])
            result[name] = val
        return result

    raw = data.decode("utf-8-sig")
    parsed = json.loads(raw, object_pairs_hook=unique, parse_constant=lambda x: require(False, "source.number", x))
    require(isinstance(parsed, (dict, list)), "source.structure", "expected an object or array")
    json.dumps(parsed, ensure_ascii=False, allow_nan=False).encode("utf8")
    rows = [dict(locator=dict(line=i), text=text) for i, text in enumerate(raw.split("\n"), 1)]
    return {}, {}, [], rows


def slides(data):
    # The presentation relationship list, not the archive or slide filename order, defines page numbers.
    guard_archive(data, MAX * 5)
    issues, rows = [], []
    ppt = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    drawing = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    with ZipFile(BytesIO(data)) as archive:
        require(len(archive.namelist()) == len(set(archive.namelist())), "slides.archive", "duplicate members")

        def xml(member):
            require(archive.getinfo(member).file_size <= 8 * 1024**2, "slides.size", member)
            raw = archive.read(member).decode("utf-8-sig")
            require("<!DOCTYPE" not in raw and "\x00" not in raw, "slides.xml", member)
            return ElementTree.fromstring(raw)

        order = xml("ppt/presentation.xml").findall(f"{ppt}sldIdLst/{ppt}sldId")
        require(0 < len(order) <= 1000, "slides.count", len(order))
        refs = {}
        for node in xml("ppt/_rels/presentation.xml.rels"):
            key = node.get("Id")
            require(key and key not in refs, "slides.relationship", key)
            refs[key] = node
        seen = set()
        for page, entry in enumerate(order, 1):
            ref = refs.get(entry.get(rel + "id"))
            require(ref is not None and ref.get("TargetMode", "Internal") == "Internal"
                    and ref.get("Type", "").endswith("/slide"), "slides.relationship", page)
            path = ref.get("Target", "")
            require(re.fullmatch(r"(?:/ppt/)?slides/slide[0-9]+\.xml", path), "slides.member", page)
            member = path[1:] if path.startswith("/") else "ppt/" + path
            require(member not in seen, "slides.duplicate", page)
            seen.add(member)
            slide = xml(member)
            require(slide.tag == ppt + "sld", "slides.member", page)
            locator = dict(member=member, page=page, hidden=slide.get("show") in ("0", "false"))
            count = len(rows)
            records={}
            for i, para in enumerate(slide.iter(drawing + "p"), 1):
                text = "".join((n.text or "") if n.tag == drawing + "t" else "\n"
                               for n in para.iter() if n.tag in (drawing + "t", drawing + "br"))
                if text.strip():
                    rows.append(dict(locator=dict(locator, paragraph=i), text=text))
                    records[para]=rows[-1]
            from .grid_source import describe_slides
            describe_slides(slide,locator,records,issues)
            if len(rows) == count:
                issues.append(("source.no_text", [], locator))
            if any(True for _ in slide.iter(ppt + "pic")):
                issues.append(("source.image_unread", [], locator))
    return {}, {}, issues, rows


def word(data):
    """Read the main story of a Word file. Paragraphs and grid rows have no inferred page number."""
    guard_archive(data,MAX*4)
    rows,issues=[],[]
    w="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    member="word/document.xml"
    with ZipFile(BytesIO(data)) as archive:
        names=archive.namelist()
        require(len(names)==len(set(names)) and member in names and not any(
            name.lower().endswith(("vbaproject.bin","vbadata.xml")) for name in names),
            "word.archive","expected a single macro-free main document")

        def xml(name):
            require(name in names and archive.getinfo(name).file_size<=12*1024**2,"word.member",name)
            raw=archive.read(name).decode("utf-8-sig")
            require("<!DOCTYPE" not in raw and "<!ENTITY" not in raw and "\x00" not in raw,"word.xml",name)
            return ElementTree.fromstring(raw)

        links=[n for n in xml("_rels/.rels") if n.get("Type","").endswith("/officeDocument")]
        require(len(links)==1 and links[0].get("TargetMode","Internal")=="Internal" and
                links[0].get("Target") in (member,"/"+member),"word.root","ambiguous main story")
        types=[n.get("ContentType") for n in xml("[Content_Types].xml") if n.get("PartName")=="/"+member]
        require(types==["application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"],
                "word.type","not a Word document")
        root=xml(member)
        body=root.find(w+"body")
        require(root.tag==w+"document" and body is not None and len(root.findall(w+"body"))==1,
                "word.structure","one document body")
        for entry in names:
            if re.fullmatch(r"word/(?:header\d+|footer\d+|footnotes|endnotes|comments)\.xml",entry):
                issues.append(("source.story_unread",[],dict(member=entry)))
        if "word/_rels/document.xml.rels" in names:
            for link in xml("word/_rels/document.xml.rels"):
                if link.get("TargetMode")=="External":
                    issues.append(("source.link_unread",[],dict(member=member,reference=link.get("Id","")[:64])))
        if "word/styles.xml" in names and any(e.tag==w+"vanish" for e in xml("word/styles.xml").iter()):
            issues.append(("source.style_unread",[],dict(member="word/styles.xml")))

    def note(code,loc):
        issues.append(("source."+code,[],loc))

    tracked={w+t for t in ("del","ins","moveFrom","moveTo","delText","rPrChange","pPrChange","cellIns","cellDel")}
    media={w+t for t in ("drawing","object","pict","txbxContent")}
    unsupported={w+t for t in ("altChunk","fldSimple","instrText","fldChar","vanish","webHidden","sdt",
                                "footnoteReference","endnoteReference","sym","subDoc","lastRenderedPageBreak")}
    def paragraph(p,loc):
        # A field, tracked replacement or object can split a quantity. Never join text across the gap.
        tags={e.tag for e in p.iter()}
        if tags & tracked:
            note("revision_unresolved",loc)
            return None
        if tags & media:
            note("image_unread",loc)
            return None
        if tags & unsupported or any(not e.tag.startswith(w) for e in p.iter()):
            note("inline_unread",loc)
            return None
        parts=[]
        for e in p.iter():
            if e.tag==w+"t":
                parts.append(e.text or "")
            elif e.tag==w+"tab":
                parts.append("\t")
            elif e.tag in (w+"br",w+"cr"):
                parts.append("\n")
            elif e.tag==w+"noBreakHyphen":
                parts.append("‑")
            elif e.tag==w+"softHyphen":
                parts.append("\u00ad")
        return "".join(parts)

    section=1
    para_index=table_index=0
    grid={w+t for t in ("gridSpan","hMerge","vMerge","gridBefore","gridAfter","tblPrChange","cellMerge")}
    for block,node in enumerate(body,1):
        loc=dict(member=member,section=section,block=block)
        if node.tag==w+"p":
            para_index+=1
            loc["paragraph"]=para_index
            text=paragraph(node,loc)
            if text and text.strip():
                rows.append(dict(locator=loc,text=text))
            if (node.find(f"{w}pPr/{w}sectPr") is not None or
                any(e.tag==w+"br" and e.get(w+"type")=="page" for e in node.iter())):
                section+=1
        elif node.tag==w+"tbl":
            table_index+=1
            loc["table"]=table_index
            if any(n is not node and n.tag==w+"tbl" or n.tag in grid for n in node.iter()):
                note("table_layout",loc)
                continue
            if any(n.tag in tracked for n in node.iter()):
                note("revision_unresolved",loc)
                continue
            if any(n.tag not in (w+"tr",w+"tblPr",w+"tblGrid") for n in node):
                note("table_layout",loc)
                continue
            width=None
            first=len(rows)
            lines=node.findall(w+"tr")
            for line,tr in enumerate(lines,1):
                where=dict(loc,row=line)
                cells=tr.findall(w+"tc")
                if width is None:
                    width=len(cells)
                if not cells or width!=len(cells) or width>128 or any(
                        n.tag not in (w+"tc",w+"trPr",w+"tblPrEx") for n in tr):
                    note("table_layout",where)
                    continue
                fields=[]
                for col,cell in enumerate(cells,1):
                    paras=cell.findall(w+"p")
                    if len(paras)!=1 or any(n.tag not in (w+"tcPr",w+"p") for n in cell):
                        note("table_layout",dict(where,column=col))
                        break
                    value=paragraph(paras[0],dict(where,column=col))
                    if value is None:
                        break
                    if any(s in value for s in ("\t","\r","\n")):
                        note("table_layout",dict(where,column=col))
                        break
                    fields.append(value)
                else:
                    if any(v.strip() for v in fields):
                        rows.append(dict(locator=dict(where,columns=len(fields)),text="\t".join(fields)))
            if first<len(rows):
                rows[first]["grid"]=dict(rows=len(lines),columns=rows[first]["locator"]["columns"])
        elif node.tag!=w+"sectPr":
            note("revision_unresolved" if node.tag in tracked else "inline_unread",loc)
        require(len(issues)+len(rows)<=50000,"word.size","document records")
    if not rows:
        note("no_text",dict(member=member))
    from .registers import attach
    attach(rows,issues,".docx")
    return {},{},issues,rows


def require_word_scope(state,doc):
    """A partial document can be searched but cannot justify a complete machine or rating."""
    if state["bindings"][doc]["ext"]==".docx":
        missing={i["kind"] for i in state["issues"].values() if i["source"]==doc and
                 i["kind"].startswith("source.") and i["kind"] not in ("source.changed","source.subject_changed")}
        require(not missing,"word.partial",sorted(missing))
