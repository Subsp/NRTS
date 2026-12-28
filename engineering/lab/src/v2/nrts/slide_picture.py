"""Reopen one original raster embedded in a verified slide. No remote references.

No page rendering, optical recognition, or semantic decisions. The host
can show the original file, which may include areas cropped on the slide.
"""
from io import BytesIO
import re
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from . import documents,refresh
from .kernel import Problem, digest, packed, require

PPT="{http://schemas.openxmlformats.org/presentationml/2006/main}"
DRAW="{http://schemas.openxmlformats.org/drawingml/2006/main}"
REL="{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL_KIND="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
LIMIT=4*1024**2
PIXELS=18_000_000


def xml(archive,member):
    require(archive.getinfo(member).file_size<=8*1024**2,"slides.size","metadata")
    raw=archive.read(member).decode("utf-8-sig")
    require("<!DOCTYPE" not in raw and "\x00" not in raw,"slides.xml","metadata")
    return ElementTree.fromstring(raw)


def raster(data,extension):
    from PIL import Image
    expected="PNG" if extension==".png" else "JPEG"
    try:
        with Image.open(BytesIO(data),formats=[expected]) as im:
            require(im.format==expected and im.width*im.height<=PIXELS and max(im.size)<=14000,
                    "picture.size","unsupported dimensions")
            require(not getattr(im,"is_animated",False),"picture.format","still images only")
            size=im.size
            im.verify()
        with Image.open(BytesIO(data),formats=[expected]) as im:
            im.load()
    except (ValueError,SyntaxError,OSError,Image.DecompressionBombError,OverflowError) as e:
        raise Problem("picture.format","invalid picture") from e
    return expected,size


class Opened:
    def __init__(self,data):
        # Reuse the same validated relationship order, bounds and hidden flag
        # as project intake. The caller never supplies a package path.
        self.locations=[loc for code,_,loc in documents.slides(data)[2] if code=="source.image_unread"]
        self.raw=data
        self.sha=digest(data)

    def read(self,loc,index):
        require(type(index) is int and index>=0,"picture.range","picture index")
        require(loc in self.locations and packed(loc) in {packed(r) for r in self.locations},
                "issue.snapshot","page no longer matches")
        member=loc["member"]
        with ZipFile(BytesIO(self.raw)) as archive:
            slide=xml(archive,member)
            pics=list(slide.iter(PPT+"pic"))
            require(index<len(pics),"picture.range","picture index")
            pic=pics[index]
            images=pic.findall(PPT+"blipFill/"+DRAW+"blip")
            require(len(images)==1,"picture.embed","no unique embedded file")
            blip=images[0]
            ref=blip.get(REL+"embed")
            require(ref and blip.get(REL+"link") is None,"picture.embed","embedded pictures only")
            refs=xml(archive,"ppt/slides/_rels/"+member.rsplit("/",1)[1]+".rels")
            match=[n for n in refs if n.get("Id")==ref]
            require(len(match)==1 and match[0].tag.split("}")[-1]=="Relationship"
                    and match[0].get("Type")==REL_KIND
                    and match[0].get("TargetMode","Internal")=="Internal",
                    "picture.relationship","ambiguous or external reference")
            target=match[0].get("Target","")
            media=re.fullmatch(r"(?:\.\./|/ppt/)media/([a-zA-Z0-9 _.-]+(\.(?:png|jpe?g)))",target,re.I|re.ASCII)
            require(media,"picture.format","only embedded PNG or JPEG")
            asset="ppt/media/"+media[1]
            entry=archive.getinfo(asset)
            require(0<entry.file_size<=LIMIT,"picture.size","large embedded picture")
            raw=archive.read(entry)
            fmt,(width,height)=raster(raw,media[2].lower())
            proof=dict(snapshot=self.sha,member=member,page=loc["page"],hidden=loc["hidden"],
                       index=index,count=len(pics),relation=ref,asset=asset,sha=digest(raw),size=len(raw),
                       format=fmt,width=width,height=height)
            return proof,raw


def reopen(lib,key,state,uid,index):
    item=state["issues"].get(uid)
    require(item and item["kind"]=="source.image_unread" and item.get("id")==uid,"issue.unsupported","image issue")
    require(digest(packed({k:v for k,v in item.items() if k!="id"}).encode())[:24]==uid,
            "issue.snapshot","incorrect issue digest")
    doc=item["source"]
    require(state["bindings"].get(doc,{}).get("ext")==".pptx","issue.unsupported","slide picture only")
    sha,raw=refresh.read(lib,key,state,doc)
    try:
        proof,raster_bytes=Opened(raw).read(item["detail"],index)
    except (ElementTree.ParseError,BadZipFile,KeyError,ValueError,OSError,RuntimeError) as exc:
        raise Problem("picture.source","invalid slide or media") from exc
    require(proof["snapshot"]==sha,"source.stale","document")
    return dict(proof,doc=doc),raster_bytes
