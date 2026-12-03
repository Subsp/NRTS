"""Read-only document tools over MCP stdio. Sources are selected by opaque catalog ID."""
import base64
import io
import json
import sys
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

# Text and native design reading remain available without the optional image stack.
def pdf_document(data):
    try:
        from pypdfium2 import PdfDocument
    except ImportError as error:
        raise ValueError("缺少文档渲染依赖，请运行发行目录的 环境检查.ps1") from error
    return PdfDocument(data)

from easyeda import EXTENSIONS as EASYEDA, design_lines
import slides


TEXT = {".txt", ".md", ".csv", ".tsv", ".svg", ".dxf", ".net", ".kicad_sch",
        ".c", ".h", ".cpp", ".hpp", ".cs", ".py", ".rs", ".js", ".ts",
        ".json", ".jsonl", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".xml", ".log"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
SUPPORTED = TEXT | IMAGES | EASYEDA | {".pdf", ".pptx"}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def text(value):
    return {"type": "text", "text": json.dumps(value, ensure_ascii=False)}


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} 应在 {low} 至 {high} 之间")
    return value


class Source:
    def __init__(self, path):
        self.ext = path.suffix.lower()
        if self.ext not in SUPPORTED:
            raise ValueError("当前阅读器不支持此文件格式")
        limit = 64 * 1024 * 1024
        with path.open("rb") as stream:
            if path.stat().st_size > limit:
                raise ValueError("单份文献超过 64 MiB，请按图页或章节拆分后阅读。")
            self.data = stream.read(limit+1)
        if len(self.data) > limit:
            raise ValueError("读取中的文献变大，请拆分后重试。")
        self.byte_length = len(self.data)
        self.digest = sha256(self.data).hexdigest()
        self.pdf = pdf_document(self.data) if self.ext == ".pdf" else None
        self.slide_pages = slides.pages(self.data) if self.ext == ".pptx" else None
        if self.ext in TEXT:
            encoding = "utf-16" if self.data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            if encoding == "utf-8-sig" and b"\x00" in self.data[:256]:
                raise ValueError("文本含空字符，请以带字节顺序标记的 UTF-16 或 UTF-8 重新保存。")
            try:
                content = self.data.decode(encoding)
            except UnicodeDecodeError as error:
                raise ValueError("无法识别文本编码，请转换为 UTF-8 或带字节顺序标记的 UTF-16。") from error
            self.lines = content.splitlines()
            self.data = None
        elif self.ext in EASYEDA:
            self.lines = list(design_lines(self.data))
            self.data = None
        self.unit = "行" if self.ext in TEXT | EASYEDA else "页"
        if self.unit == "行":
            self.count = len(self.lines)
        elif self.slide_pages is not None:
            self.count = len(self.slide_pages)
        else:
            self.count = len(self.pdf) if self.pdf is not None else 1

    def page_text(self, n):
        if self.slide_pages is not None:
            return self.slide_pages[n-1]
        page = self.pdf[n-1]
        try:
            txt = page.get_textpage()
            try:
                return txt.get_text_bounded()
            finally:
                txt.close()
        finally:
            page.close()

    def image(self, n, region):
        if self.slide_pages is not None and self.pdf is None:
            document = pdf_document(slides.render(self.data))
            if len(document) != self.count:
                document.close()
                raise ValueError("渲染页数与演示文稿不一致，无法核对图面页码")
            self.pdf = document
        if self.pdf is not None:
            page = self.pdf[n-1]
            try:
                # Crop in page coordinates before rendering so fine schematic labels stay legible.
                w, h = page.get_size()
                l, t, r, b = region
                crop = (w*l/1000, h*(1000-b)/1000, w*(1000-r)/1000, h*t/1000)
                scale = min(8, 1800/max(w*(r-l)/1000, h*(b-t)/1000))
                bitmap = page.render(scale=scale, crop=crop)
                try:
                    return bitmap.to_pil().convert("RGB")
                finally:
                    bitmap.close()
            finally:
                page.close()
        if self.ext not in IMAGES:
            raise ValueError("此文献没有图页")
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(self.data)) as raw:
            im = ImageOps.exif_transpose(raw)
            w, h = im.size
            bounds = tuple(round(v*s/1000) for v,s in zip(region,(w,h,w,h)))
            img = im.crop(bounds).convert("RGB")
            img.thumbnail((1800,1800))
            return img


class Reader:
    def __init__(self, catalog, output):
        self.sources = {d["id"]:d for d in catalog["documents"]}
        self.output = Path(output)
        self.cache = {}
        self.board_progress = catalog.get("boardProgress", False)
        self.read_docs = set()

    def call(self, name, args):
        key = args["doc"]
        if key not in self.sources:
            raise ValueError("未知文献标识")
        if key not in self.cache:
            path = self.sources[key]["path"]
            if not path:
                raise ValueError("原件缺失")
            while self.cache and (len(self.cache) >= 3 or sum(s.byte_length for s in self.cache.values()) + Path(path).stat().st_size > 64*1024*1024):
                old = self.cache.pop(next(iter(self.cache)))
                if old.pdf is not None:
                    old.pdf.close()
            loaded = Source(Path(path))
            expected = self.sources[key].get("digest")
            if expected and loaded.digest != expected:
                if loaded.pdf is not None:
                    loaded.pdf.close()
                raise ValueError("选定的资料修订内容已改变，无法继续读取。请重新核对资料清单。")
            if self.sources[key].get("documentRevisionId") and not expected:
                if loaded.pdf is not None:
                    loaded.pdf.close()
                raise ValueError("资料修订缺少文件指纹，请重新读取资料清单。")
            self.cache[key] = loaded
        src = self.cache[key]
        event = {"tool":name, "doc":key, "sha256":src.digest, "unit":src.unit, "count":src.count}
        blocks = []
        if name == "inspect_document":
            event.update(count=src.count)
        elif name == "find_in_document":
            query = args["query"].strip().casefold()
            if not query:
                raise ValueError("请输入检索词")
            start = integer(args.get("start",1),1,src.count,"起点")
            if src.ext in IMAGES:
                raise ValueError("请用 view_page 查看图片")
            hits = []
            for i in range(start,src.count+1):
                line = src.lines[i-1] if src.unit=="行" else src.page_text(i)
                pos = line.casefold().find(query)
                if pos>=0:
                    hits.append({"position":i,"preview":line[max(0,pos-45):pos+100]})
                    if len(hits)==12:
                        break
            event.update(query=args["query"], start=start, end=i, hits=hits)
        elif name == "read_text":
            start = integer(args["start"],1,src.count,"起点")
            if src.ext in IMAGES:
                raise ValueError("请用 view_page 查看图片")
            if src.unit=="行":
                end = integer(args.get("end",start),start,min(start+119,src.count),"终点")
                body = "\n".join(src.lines[start-1:end])
            else:
                end = integer(args.get("end",start),start,start,"单页")
                body = src.page_text(start)
            offset = integer(args.get("offset",0),0,len(body),"字符偏移")
            fragment = body[offset:offset+16000]
            # Store the true first line even when continuing a long window.
            first = start+body[:offset].count("\n") if src.unit=="行" else start
            last = first+fragment.count("\n") if src.unit=="行" else end
            event.update(start=first,end=last,requestedStart=start,requestedEnd=end,text=fragment,offset=offset,
                         nextOffset=offset+len(fragment) if offset+len(fragment)<len(body) else None)
        elif name == "view_page":
            page = integer(args["page"],1,src.count,"页码")
            region = args.get("region",[0,0,1000,1000])
            if len(region)!=4 or any(type(x) is not int or not 0<=x<=1000 for x in region) or region[2]<=region[0] or region[3]<=region[1]:
                raise ValueError("裁切区域须按 [左, 上, 右, 下] 填写 0–1000 的整数，且右边界大于左边界、下边界大于上边界。")
            img = src.image(page,region)
            out = io.BytesIO()
            img.save(out,format="PNG")
            blocks.append({"type":"image","mimeType":"image/png","data":base64.b64encode(out.getvalue()).decode("ascii")})
            event.update(start=page,end=page,region=region)
        else:
            raise ValueError("未知读取工具")
        if name in ("read_text","view_page") or name=="inspect_document" and src.count==0:
            event["read_id"] = uuid4().hex[:16]
        with (self.output/"阅读记录.jsonl").open("a",encoding="utf-8") as stream:
            stream.write(json.dumps(event,ensure_ascii=False)+"\n")
        if self.board_progress and "read_id" in event and key not in self.read_docs:
            board_event(self.output, "read", key)
            self.read_docs.add(key)
        return [text(event),*blocks]


def board_event(directory, task, value=None):
    # The desktop tails this small journal instead of repeatedly decoding full evidence pages.
    with (directory/"建立进度.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"task":task, "value":value}, ensure_ascii=False)+"\n")


def tool(name, desc, fields, required):
    return {"name":name,"description":desc,"inputSchema":{"type":"object","properties":fields,
            "required":required,"additionalProperties":False},"annotations":{"readOnlyHint":True}}


doc_arg = {"doc":{"type":"string","description":"清单中的文献标识"}}
num = {"type":"integer"}
TOOLS = [
    tool("inspect_document","查看文献总行数或总页数。",doc_arg,["doc"]),
    tool("find_in_document","按你选择的关键词查找文本。位置用于导航，引用前请读原文。",
         {**doc_arg,"query":{"type":"string"},"start":num},["doc","query"]),
    tool("read_text","页码和行号都从 1 开始。每次读取一页，或读取 start 到 end 指定的最多 120 行。长文本可将返回的 nextOffset 作为下一次的 offset，沿用原 start/end 继续读取。返回 read_id。",
         {**doc_arg,"start":num,"end":num,"offset":num},["doc","start"]),
    tool("view_page","查看整页图像或局部，返回图片和 read_id。region 按 [左, 上, 右, 下] 指定区域，每个值都是 0–1000 的整数，表示相对整页尺寸的位置。独立图片文件的 page 填 1。",
         {**doc_arg,"page":num,"region":{"type":"array","items":num,"minItems":4,"maxItems":4}},["doc","page"])
]


def serve(manifest):
    reader = Reader(read_json(manifest),Path(manifest).parent)
    for line in sys.stdin.buffer:
        request = json.loads(line)
        if "id" not in request:
            continue
        method = request["method"]
        result = {}
        response = {"jsonrpc":"2.0","id":request["id"]}
        if method=="initialize":
            result = {"protocolVersion":"2025-06-18","capabilities":{"tools":{}},
                      "serverInfo":{"name":"layerdesk-reader","version":"1.0"}}
        elif method=="tools/list":
            result = {"tools":TOOLS}
        elif method=="tools/call":
            params = request.get("params",{})
            try:
                result = {"content":reader.call(params["name"],params.get("arguments",{}))}
            except Exception as error:
                with (reader.output/"阅读记录.jsonl").open("a",encoding="utf-8") as stream:
                    stream.write(json.dumps({"tool":params.get("name"),"doc":params.get("arguments",{}).get("doc"),"error":str(error)},ensure_ascii=False)+"\n")
                result = {"content":[text(str(error))],"isError":True}
        elif method in ("resources/list","resources/templates/list"):
            result = {"resources" if method=="resources/list" else "resourceTemplates":[]}
        elif method!="ping":
            response["error"] = {"code":-32601,"message":"Method not found"}
        if "error" not in response:
            response["result"] = result
        sys.stdout.buffer.write((json.dumps(response,ensure_ascii=False)+"\n").encode("utf-8"))
        sys.stdout.buffer.flush()


if __name__=="__main__":
    serve(sys.argv[1])
