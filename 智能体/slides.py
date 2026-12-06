"""Page-addressable PowerPoint originals. The text and rendering use the same byte snapshot."""
import io
import os
import time
import json
from pathlib import Path
import posixpath
import subprocess
import sys
import tempfile
from project_output import output_path, scratch_directory
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from diagnostics import DiagnosticError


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
        if sum(item.file_size for item in package.infolist()) > 256*1024*1024:
            raise ValueError("解压后超过 256 MiB，请拆分演示文稿后重试")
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


def validate_render_package(data):
    # Standard macro-free presentations can be opened without modifying the security
    # policy of an Office application that may belong to another user window.
    with ZipFile(io.BytesIO(data)) as package:
        names = package.namelist()
        if len(set(names)) != len(names) or sum(p.file_size for p in package.infolist()) > 256*1024*1024:
            raise ValueError("演示文稿含重名成员或展开体积超过限制")
        types = ET.fromstring(package.read("[Content_Types].xml"))
        mime = {e.get("PartName"): e.get("ContentType", "") for e in types}
        standard = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
        if mime.get("/ppt/presentation.xml") != standard or any(
            "macroenabled" in e.get("ContentType","").lower() or "vbaproject" in e.get("ContentType","").lower()
            for e in types
        ) or any(name.lower().endswith("/vbaproject.bin") for name in names):
            raise ValueError("图面渲染需要无宏的 .pptx 原件，仍可按页阅读正文")


def render(data, timeout=150):
    exe = Path(__file__).resolve().parent.parent / "NRTS.exe"
    requested_marker = os.environ.get("NRTS_SLIDE_CANCEL")
    external_marker = output_path(requested_marker) if requested_marker else None
    with tempfile.TemporaryDirectory(prefix="nrts-slides-",dir=scratch_directory()) as tmp:
        src, dest = Path(tmp)/"source.pptx", Path(tmp)/"pages.pdf"
        src.write_bytes(data)
        marker = external_marker or (Path(tmp)/"cancel")
        env = dict(os.environ, NRTS_SLIDE_CANCEL=str(marker))
        with subprocess.Popen([str(exe), "--render-presentation", str(src), str(dest)], env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                              creationflags=subprocess.CREATE_NO_WINDOW) as worker:
            deadline = time.monotonic() + timeout
            stopping = None
            timed_out = False
            while True:
                try:
                    _, errors = worker.communicate(timeout=.25)
                    break
                except subprocess.TimeoutExpired:
                    now = time.monotonic()
                    if stopping is None and (marker.exists() or now >= deadline):
                        stopping = now
                        timed_out = not marker.exists()
                        output_path(marker).touch()
                    if stopping is not None and now - stopping >= 10:
                        worker.kill()
            if timed_out:
                raise DiagnosticError("slides.timeout","PowerPoint 未在限定时间内完成图页渲染。仍可按页读取幻灯片正文。")
            if stopping is not None or marker.exists():
                raise DiagnosticError("slides.cancelled","PowerPoint 图页渲染已取消。仍可按页读取幻灯片正文。")
            if worker.returncode or not dest.is_file():
                raise ValueError("PowerPoint 未能生成图页。仍可按页读取幻灯片正文。" +
                                 errors.decode("utf-8", errors="replace").strip())
        return dest.read_bytes()


if __name__ == "__main__":
    try:
        original = sys.stdin.buffer.read()
        if sys.argv[1] == "text":
            sys.stdout.buffer.write(json.dumps(pages(original), ensure_ascii=False).encode("utf-8"))
        elif sys.argv[1] == "validate":
            validate_render_package(original)
        elif sys.argv[1] == "render":
            sys.stdout.buffer.write(render(original))
        else:
            raise ValueError("未知的演示文稿读取方式")
    except Exception as exc:
        sys.stderr.buffer.write(str(exc).encode("utf-8"))
        sys.exit(1)
