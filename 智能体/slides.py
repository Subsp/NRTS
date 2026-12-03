"""Page-addressable PowerPoint originals. The text and rendering use the same byte snapshot."""
import io
import json
from pathlib import Path
import posixpath
import subprocess
import sys
import tempfile
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import ZipFile


def _tag(element):
    return element.tag.rsplit("}", 1)[-1]


def _paragraphs(element):
    name = _tag(element)
    if name == "AlternateContent":
        # Alternate and fallback representations often contain identical text.
        branch = next((child for child in element if _tag(child) == "Choice"), None)
        if branch is None:
            branch = next(iter(element), None)
        if branch is not None:
            yield from _paragraphs(branch)
    elif name == "p":
        yield "".join(node.text or "" if _tag(node) == "t" else "\n"
                      for node in element.iter() if _tag(node) in {"t", "br"})
    else:
        for child in element:
            yield from _paragraphs(child)


def pages(data):
    with ZipFile(io.BytesIO(data)) as package:
        presentation = ET.fromstring(package.read("ppt/presentation.xml"))
        relationships = ET.fromstring(package.read("ppt/_rels/presentation.xml.rels"))
        parts = {rel.get("Id"): unquote(rel.attrib["Target"]) for rel in relationships
                 if rel.get("Type", "").endswith("/slide") and rel.get("TargetMode") != "External"}
        result = []
        for entry in presentation.findall("./{*}sldIdLst/{*}sldId"):
            key = next((v for k, v in entry.attrib.items() if k.endswith("}id")), None)
            target = parts.get(key)
            if not target:
                raise ValueError("演示文稿页序指向缺失的图页")
            part = posixpath.normpath(target.lstrip("/") if target.startswith("/") else "ppt/" + target)
            slide = ET.fromstring(package.read(part))
            shapes = slide.find("./{*}cSld/{*}spTree")
            if shapes is None:
                raise ValueError("演示文稿缺少页内图形树")
            result.append("\n".join(s for s in _paragraphs(shapes) if s.strip()))
        if not result:
            raise ValueError("演示文稿没有图页")
        return result


def render(data):
    # Use an untitled local copy for Office. The original is never opened for editing.
    exe = Path(__file__).resolve().parent.parent / "NRTS.exe"
    with tempfile.TemporaryDirectory(prefix="nrts-slides-") as tmp:
        src, dest = Path(tmp)/"source.pptx", Path(tmp)/"pages.pdf"
        src.write_bytes(data)
        try:
            result = subprocess.run([str(exe), "--render-presentation", str(src), str(dest)],
                                    capture_output=True, timeout=150, creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("PowerPoint 图面渲染超时；仍可按页读取正文") from exc
        if result.returncode or not dest.is_file():
            raise ValueError("PowerPoint 图面渲染失败；仍可按页读取正文。" +
                             result.stderr.decode("utf-8", errors="replace").strip())
        return dest.read_bytes()


if __name__ == "__main__":
    try:
        original = sys.stdin.buffer.read()
        if sys.argv[1] == "text":
            sys.stdout.buffer.write(json.dumps(pages(original), ensure_ascii=False).encode("utf-8"))
        elif sys.argv[1] == "render":
            sys.stdout.buffer.write(render(original))
        else:
            raise ValueError("未知的演示文稿读取方式")
    except Exception as exc:
        sys.stderr.buffer.write(str(exc).encode("utf-8"))
        sys.exit(1)
