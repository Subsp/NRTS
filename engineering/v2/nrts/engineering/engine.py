"""NRTS adapter for the original OpenSysML 0.14.1 executable.

Parsing, diagnostics, names, ownership, types, references and graph exchange
come from the upstream engine. This module performs no remote calls. The RDF
mapping is experimental in 0.14.1 and Turtle can carry original source text:
authorize it as source, not as a public rendering.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json
import re
from threading import BoundedSemaphore, RLock
import zlib

from .engine_edit import apply_edits
from .engine_impacts import trace
from .engine_index import Projection
from .engine_io import ConversionError, documents, sha_file, staged


# These limits apply to in-memory graph copies only. The engine still returns
# valid larger exports, but never retains them. Each engine owns its own cache:
# a recheck must re-export its graphs independently of an earlier preview.
_GRAPH_ENTRY_LIMIT = 24 * 1024**2
_GRAPH_BUDGET = 48 * 1024**2
_GRAPH_MAX_INPUT = 128 * 1024**2
_GRAPH_MAX_ENTRIES = 5
_GRAPH_CODECS = BoundedSemaphore(2)


@dataclass(frozen=True, slots=True)
class _PackedGraph:
    source: str
    size: int
    checksum: bytes
    payload: bytes

    def __len__(self) -> int:
        return len(self.payload)

    def restore(self, source: str) -> bytes | None:
        if (source != self.source or not _GRAPH_ENTRY_LIMIT < self.size <= _GRAPH_MAX_INPUT
                or len(self.payload) > _GRAPH_ENTRY_LIMIT):
            return None
        with _GRAPH_CODECS:
            try:
                stream = zlib.decompressobj()
                data = stream.decompress(self.payload, self.size + 1)
                if (not stream.eof or stream.unused_data or stream.unconsumed_tail
                        or len(data) != self.size or sha256(data).digest() != self.checksum):
                    return None
                return data
            except (zlib.error, MemoryError):
                return None


def _cache_entry(source: str, data: bytes) -> bytes | _PackedGraph | None:
    # The small, immutable path stays zero-copy: no compression or extra hash.
    if len(data) <= _GRAPH_ENTRY_LIMIT:
        return data
    if len(data) > _GRAPH_MAX_INPUT:
        return None
    with _GRAPH_CODECS:
        try:
            payload = zlib.compress(data, 1)
            if len(payload) <= _GRAPH_ENTRY_LIMIT:
                return _PackedGraph(source, len(data), sha256(data).digest(), payload)
        except (zlib.error, MemoryError):
            pass
    return None


class Engine:
    """Host-local read, preview and graph export. Never persists project edits."""
    label='OpenSysML 0.14.1'

    def __init__(self, exe: Path, scratch: Path):
        try:
            self.exe=Path(exe).resolve()
            self.scratch=Path(scratch).resolve()
        except (TypeError,OSError,RuntimeError) as exc:
            raise ValueError('引擎或临时目录路径无效') from exc
        self._guard=RLock()
        self._stamp=None
        self._version=None
        self._cache=OrderedDict()
        self._graphs=OrderedDict()

    def _ensure(self):
        try:
            stat=self.exe.stat()
        except OSError as exc:
            raise ValueError('未找到 OpenSysML 0.14.1 的 sysml 程序') from exc
        stamp=(stat.st_ino,stat.st_size,stat.st_mtime_ns)
        if stamp!=self._stamp:
            self._cache.clear()
            self._graphs.clear()
            with staged(self.exe,self.scratch,{}) as run:
                self._version=run.version()
            self._stamp=stamp

    def _compile(self, docs, digest):
        self._ensure()
        cached=self._cache.get(digest)
        if cached is not None:
            self._cache.move_to_end(digest)
            return cached
        with staged(self.exe,self.scratch,docs) as run:
            valid,diagnostics,records,evidence=run.validate()
            evidence.update(self._version)
            evidence.update(files=len(docs),source_sha256=digest,
                            upstream='Open-MBEE/OpenSysML',upstream_license='Apache-2.0',
                            mapping='OpenSysML api-json (experimental)',graph_contains_source=True)
            index={'engine':self.label,'digest':digest,'valid':valid,'indexed':False,
                   'diagnostics':diagnostics,'diagnostic_records':records,'evidence':evidence,
                   'packages':[],'objects':[],'links':[],'parameters':[],'dependencies':[],
                   'ambiguous':[],'unresolved':[],'index_notes':[]}
            slots={}
            if valid:
                try:
                    path=run.convert('api-json')
                    projected,slots,summary=Projection(path,docs).build()
                    evidence.update(summary,api_sha256=sha_file(path),api_bytes=path.stat().st_size)
                    index.update(projected,indexed=True)
                except ConversionError as exc:
                    index['index_notes'].append(str(exc))
                    diagnostics.append(str(exc))
                except (KeyError,TypeError,UnicodeError,json.JSONDecodeError) as exc:
                    raise ValueError('原生元素交换格式异常，拒绝使用不完整索引') from exc
        # Cache only interpreted metadata and byte ranges, never input documents
        # or the upstream element array. The caller always receives its own copy.
        if not valid or index['indexed']:
            self._cache[digest]=(index,slots)
            while len(self._cache)>4:
                self._cache.popitem(last=False)
        return index,slots

    def inspect(self, files:dict[str,bytes]) -> dict:
        """Validate all files in ONE workspace, then resolve the experimental element graph."""
        docs,digest=documents(files)
        with self._guard:
            index,_=self._compile(docs,digest)
            return deepcopy(index)

    def edit(self, files:dict[str,bytes], changes:dict[str,str],
             expected:dict[str,str]|None=None) -> dict[str,bytes]:
        """Return a checked copy. Stale, ambiguous and non-literal requests fail atomically."""
        docs,digest=documents(files)
        with self._guard:
            before,slots=self._compile(docs,digest)
            if not before['valid'] or not before['indexed']:
                raise ValueError('当前模型未通过校验或索引不完整，不能修改')
            candidate=apply_edits(docs,slots,changes,expected)
            new_docs,new_digest=documents(candidate)
            after,new_slots=self._compile(new_docs,new_digest)
            if not after['valid'] or not after['indexed']:
                detail=after['diagnostics'][0] if after['diagnostics'] else '无可用索引'
                raise ValueError('修改后未通过 OpenSysML 复核，'+detail)
            for key,new in changes.items():
                old=slots[key]
                slot=new_slots.get(key)
                if not slot or (slot.value,slot.unit,slot.type_name,slot.file)!=(new,old.unit,old.type_name,old.file):
                    raise ValueError('修改后参数身份、单位、类型或字面量无法核对')
            return candidate

    def impacts(self, index:dict, keys:list[str]) -> list[dict]:
        """Explain direct edits, declared dependency candidates and navigation context."""
        return trace(index,keys)

    def graph(self, files:dict[str,bytes]) -> bytes:
        """Return actual upstream Turtle, or fail without concatenating partial graphs."""
        docs,digest=documents(files)
        with self._guard:
            self._ensure()
            if digest in self._graphs:
                entry = self._graphs[digest]
                result = entry if isinstance(entry, bytes) else entry.restore(digest)
                if result is not None:
                    self._graphs.move_to_end(digest)
                    return result
                # A partial or inconsistent cache entry cannot authorize any
                # decision. Discard it and re-run the actual upstream export.
                del self._graphs[digest]
            with staged(self.exe,self.scratch,docs) as run:
                if digest in self._cache:
                    valid=self._cache[digest][0]['valid']
                else:
                    valid=run.validate()[0]
                if not valid:
                    raise ValueError('模型未通过 OpenSysML 校验，拒绝导出图')
                path=run.convert('ttl')
                data=path.read_bytes()
                if b'@prefix sysml:' not in data or b'@prefix elmt:' not in data:
                    raise ValueError('OpenSysML 未返回受支持的 Turtle 模型图')
                if len(docs)>1:
                    # This mapper attaches sourceDocument to top-level statements.
                    # No file is silently dropped or independently concatenated.
                    tokens=re.findall(rb'(?m)^[ \t]*sysx:sourceDocument[ \t]+("(?:\\.|[^"\\\r\n])*")',data)
                    try:
                        names={json.loads(t).replace('\\','/').removeprefix('./') for t in tokens}
                    except (ValueError,UnicodeError) as exc:
                        raise ValueError('多文件模型图的来源记录无法核对') from exc
                    if names!=set(docs):
                        raise ValueError('多文件模型图缺少完整的来源文档标识，已拒绝部分导出')
                entry = _cache_entry(digest, data)
                if entry is not None:
                    self._graphs[digest]=entry
                    while len(self._graphs)>_GRAPH_MAX_ENTRIES or sum(map(len,self._graphs.values()))>_GRAPH_BUDGET:
                        self._graphs.popitem(last=False)
                return data

    def sync_diff(self, files, against, origin=None, *, confirmed=False):
        from .upstream import diff
        current=self.graph(against)
        graph=current if files==against else self.graph(files)
        base=current if origin is None or origin==against else graph if origin==files else self.graph(origin)
        return diff(self,graph,current,base,confirmed=confirmed)

