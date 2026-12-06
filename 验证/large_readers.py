"""VAL-03 large-format boundary tests. All documents and helpers are synthetic and temporary."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"智能体"))
from reader import Source


def deck(path, count, repeat=65536, compression=ZIP_STORED):
    with ZipFile(ROOT/"验证/fixtures/office-slide.pptx") as source, ZipFile(path,"w",compression=compression) as target:
        pack=ET.fromstring(source.read("[Content_Types].xml"))
        pres=ET.fromstring(source.read("ppt/presentation.xml"))
        rels=ET.fromstring(source.read("ppt/_rels/presentation.xml.rels"))
        ids=pres.find("./{*}sldIdLst")
        ref=next(item for item in rels if item.get("Type","").endswith("/slide"))
        relation_type=ref.attrib["Type"]
        rels.remove(ref)
        slide=ET.fromstring(source.read("ppt/slides/slide1.xml"))
        paragraph=slide.find(".//{*}t")
        old_id=ids[0]
        relation_id=next(key for key in old_id.attrib if key.endswith("}id"))
        ids.remove(old_id)
        skip={"[Content_Types].xml","ppt/presentation.xml","ppt/_rels/presentation.xml.rels","ppt/slides/slide1.xml","ppt/slides/_rels/slide1.xml.rels"}
        for item in source.infolist():
            if item.filename not in skip:
                target.writestr(item,source.read(item))
        for n in range(1,count+1):
            rid="rIdLarge"+str(n)
            ET.SubElement(ids,old_id.tag,{relation_id:rid,"id":str(255+n)})
            ET.SubElement(rels,ref.tag,{"Id":rid,"Type":relation_type,"Target":f"slides/slide{n}.xml"})
            if n!=1:
                ET.SubElement(pack,pack[0].tag.rsplit("}",1)[0]+"}Override",{"PartName":f"/ppt/slides/slide{n}.xml",
                    "ContentType":"application/vnd.openxmlformats-officedocument.presentationml.slide+xml"})
            paragraph.text=f"PAGE {n} "+("x"*repeat)
            target.writestr(f"ppt/slides/slide{n}.xml",ET.tostring(slide,encoding="utf-8"))
            target.writestr(f"ppt/slides/_rels/slide{n}.xml.rels",source.read("ppt/slides/_rels/slide1.xml.rels"))
        for name,xml in [("[Content_Types].xml",pack),("ppt/presentation.xml",pres),("ppt/_rels/presentation.xml.rels",rels)]:
            target.writestr(name,ET.tostring(xml,encoding="utf-8"))


def paper(path):
    from reportlab.pdfgen.canvas import Canvas
    pdf=Canvas(str(path),pagesize=(14400,7200),pageCompression=1)
    for i in range(48):
        pdf.drawString(7200,3600,f"BIG PAGE {i+1}")
        pdf.line(10,10,14390,7190)
        pdf.showPage()
    pdf.save()


def memory():
    class Info(ctypes.Structure):
        _fields_=[("size",ctypes.c_uint32),("faults",ctypes.c_uint32)]+[(k,ctypes.c_size_t) for k in
                  ("peak","working","pagedPeak","paged","nonpagedPeak","nonpaged","page","pagePeak","private")]
    info=Info();info.size=ctypes.sizeof(info)
    read=ctypes.windll.psapi.GetProcessMemoryInfo
    read.argtypes=[ctypes.c_void_p,ctypes.POINTER(Info),ctypes.c_uint32]
    if not read(ctypes.c_void_p(-1),ctypes.byref(info),info.size):raise ctypes.WinError()
    return {"peakWorkingSetBytes":info.peak,"privateBytes":info.private}


def worker(file, marker=None):
    start=time.perf_counter()
    src=Source(file)
    if file.suffix==".pdf":
        assert src.count==48 and "BIG PAGE 48" in src.page_text(48)
        with src.image(48,(0,0,1000,1000)) as full,src.image(48,(480,480,520,520)) as region:
            assert full.size==(1800,900) and max(region.size)<=1801
    else:
        assert src.count==384 and src.page_text(384).startswith("PAGE 384 ")
    if marker:
        marker.write_text(str(os.getpid()),encoding="ascii")
        # Keep reading actual content until the desktop cancellation token stops this owned process.
        for i in range(10000):
            if file.suffix==".pdf":
                with src.image(i%48+1,(0,0,1000,1000)):pass
            else:
                Source(file).page_text(384)
        raise AssertionError("cancellation never arrived")
    return dict(seconds=round(time.perf_counter()-start,3),pages=src.count,**memory())


def run(log):
    with tempfile.TemporaryDirectory(prefix="nrts-capacity-") as folder:
        work=Path(folder)
        pdf=work/"large.pdf";ppt=work/"large.pptx";paper(pdf);deck(ppt,384)
        # 4 slides x 65 MiB per logical XML body; each individual member is streamed by ZipFile.
        # Use real referenced slides, built in 1 MiB chunks to keep fixture generation bounded.
        oversized=work/"expanded.pptx";deck(oversized,4,repeat=1,compression=ZIP_DEFLATED)
        copied=work/"compressed.pptx"
        with ZipFile(oversized) as src, ZipFile(copied,"w",ZIP_DEFLATED) as dst:
            for name in src.namelist():
                contents=src.read(name)
                if name.startswith("ppt/slides/slide") and name.endswith(".xml"):
                    needle=b"PAGE ";pos=contents.index(needle)
                    with dst.open(name,"w") as stream:
                        stream.write(contents[:pos])
                        for _ in range(65):stream.write(b"x"*1048576)
                        stream.write(contents[pos:])
                else:dst.writestr(name,contents)
        try:Source(copied)
        except ValueError as error:assert "256 MiB" in str(error)
        else:raise AssertionError("oversized expanded XML accepted")
        stored=work/"size.pptx"
        deck(stored,1024)
        assert stored.stat().st_size>64*1048576
        try:Source(stored)
        except ValueError as error:assert "64 MiB" in str(error)
        else:raise AssertionError("oversized file accepted")
        read=subprocess.check_output
        def measure(file):
            return json.loads(read([sys.executable,"-B",__file__,"--worker",str(file)],encoding="utf-8",timeout=45))
        with ThreadPoolExecutor(max_workers=3) as pool:
            metrics={f.name:list(pool.map(measure,[f]*3)) for f in [pdf,ppt]}
        # The same application Job Object and cancel callback used for real reading.
        cc=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        exe=work/"LargeReaderProbe.exe"
        subprocess.run([cc,"/nologo","/nowarn:0649","/codepage:65001","/platform:x64","/main:LargeReaderProbe",
                        "/target:exe","/out:"+str(exe),"/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll",
                        "/reference:System.Web.Extensions.dll","/reference:System.IO.Compression.dll","/reference:System.Runtime.Serialization.dll","/reference:Microsoft.CSharp.dll", *sorted((ROOT/"源码").glob("*.cs")),
                        ROOT/"验证/LargeReaderProbe.cs"],check=True)
        shutil.copyfile(ROOT/"pdfium.dll",work/"pdfium.dll")
        cancellation=json.loads(read([exe,sys.executable,__file__,pdf,ppt,str(work)],encoding="utf-8-sig",timeout=40))
        with ZipFile(copied) as archive:
            expanded=sum(e.file_size for e in archive.infolist())
        report={"pdfMediaBoxPoints":[14400,7200],"fileBytes":{"pdf":pdf.stat().st_size,"pptx":ppt.stat().st_size},
                "workers":metrics,"refusedStoredPptxBytes":stored.stat().st_size,
                "refusedExpandedPptxBytes":expanded,"compressedBytes":copied.stat().st_size,"desktop":cancellation}
        text=json.dumps(report,ensure_ascii=False,indent=2);print(text)
        if log:log.write_text(text,encoding="utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker",type=Path);parser.add_argument("--marker",type=Path);parser.add_argument("--log",type=Path)
    args=parser.parse_args()
    if args.worker:print(json.dumps(worker(args.worker,args.marker)))
    else:run(args.log)
