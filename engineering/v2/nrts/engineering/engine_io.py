"""Byte-preserving model input and confined OpenSysML command execution.

OpenSysML 0.14.1 remains an external upstream executable.  No upstream source,
vocabulary, parser or generated library is copied here.
"""
from __future__ import annotations

import codecs
import hashlib
import json
import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import BoundedSemaphore


def sha_file(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@dataclass(frozen=True, slots=True)
class Document:
    name: str
    original: str
    codec: str
    bom: bytes
    utf8: bytes
    starts: tuple[int, ...]

    def offset(self, line: int, column: int) -> int:
        # The 0.14.1 mapping uses one-based UTF-8 byte columns, end exclusive.
        if line < 1 or column < 1 or line > len(self.starts):
            raise ValueError('模型位置越界')
        pos = self.starts[line - 1] + column - 1
        end = self.starts[line] if line < len(self.starts) else len(self.utf8)
        if pos > end:
            raise ValueError('模型列号越界')
        return pos

    def encode(self, utf8: bytes) -> bytes:
        return self.bom + utf8.decode('utf-8').encode(self.codec)


def normalize(name: str) -> str:
    if type(name) is not str or not name:
        raise ValueError('模型文件名必须是非空相对路径')
    name = name.replace('\\', '/')
    for part in name.split('/'):
        if (not part or part in ('.', '..') or part.endswith((' ', '.'))
                or re.search(r'[\x00-\x1f:*?"<>|\ud800-\udfff]', part)
                or re.fullmatch(r'(?i)(?:con|conin\$|conout\$|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]) *(?:\..*)?', part)):
            raise ValueError('模型路径不安全或含不支持的文件名')
    if not name.lower().endswith(('.sysml', '.kerml')):
        raise ValueError('工程服务只接受 .sysml 或 .kerml 模型')
    return name


def documents(files: dict[str, bytes]) -> tuple[dict[str, Document], str]:
    if not isinstance(files, dict) or not files:
        raise ValueError('模型文件组不能为空')
    names, result, seen = {}, {}, set()
    for original, data in files.items():
        name = normalize(original)
        if type(data) is not bytes:
            raise ValueError('文件内容必须为原始字节')
        if name.casefold() in seen:
            raise ValueError('重复文件名，含大小写或路径分隔符冲突')
        names[name] = original
        seen.add(name.casefold())
    digest = hashlib.sha256()
    for name, original in sorted(names.items()):
        pieces = name.split('/')
        if any('/'.join(pieces[:i]).casefold() in seen for i in range(1, len(pieces))):
            raise ValueError('工程内路径同时用作目录和文件')
        data = files[original]
        codec, mark = 'utf-8', b''
        for bom, encoding in ((codecs.BOM_UTF8, 'utf-8'), (codecs.BOM_UTF32_LE, 'utf-32-le'),
                              (codecs.BOM_UTF32_BE, 'utf-32-be'), (codecs.BOM_UTF16_LE, 'utf-16-le'),
                              (codecs.BOM_UTF16_BE, 'utf-16-be')):
            if data.startswith(bom):
                codec, mark = encoding, bom
                break
        try:
            text = data[len(mark):].decode(codec)
        except UnicodeError as exc:
            raise ValueError(f'{name} 的编码无法无损读取，请使用 UTF-8 或带字节序标记的 Unicode') from exc
        if '\0' in text:
            raise ValueError(f'{name} 含空字符或字节序标记缺失')
        raw = text.encode('utf-8')
        starts = (0, *(m.end() for m in re.finditer(b'\n', raw)))
        result[name] = Document(name, original, codec, mark, raw, starts)
        digest.update(name.encode('utf-8') + b'\0' + hashlib.sha256(data).digest())
    return result, digest.hexdigest()


def clean_message(message: object, root: Path) -> str:
    text = ' '.join(str(message).split())
    for path in (str(root), root.as_posix()):
        text = re.sub(re.escape(path) + r'[\\/]*', '', text, flags=re.IGNORECASE)
    return text[:450]


class ConversionError(ValueError):
    """Validation and graph exchange have different capabilities."""


_SERIAL=BoundedSemaphore(1)
_MIB=1024**2
_GO_SOFT_LIMIT='2560MiB'
def _large_local(run,args):
    if run.env.get('GOMEMLIMIT')!='1152MiB':
        return False
    if args[:3]==['-no-record-cache','-strict','-convert'] and args[3:4] in (['api-json'],['ttl']):
        return sum(len(d.utf8) for d in run.docs.values())>=512*1024
    if args[:3]==['-no-record-cache','-sync-diff','repository.ttl'] and args[-1:] == ['local.ttl']:
        try:return (run.folder/'local.ttl').stat().st_size>=64*_MIB
        except OSError:return False
    return False
def _room():
    if os.name!='nt':return False
    try:
        import ctypes as c
        # MEMORYSTATUSEX, first two 32-bit fields followed by seven 64-bit totals.
        class State(c.Structure):
            _fields_=[('length',c.c_uint32),('load',c.c_uint32)]+[(key,c.c_uint64) for key in
                ('physical','free','commit','headroom','total_virtual','free_virtual','reserved')]
        state=State()
        state.length=c.sizeof(state)
        if not c.windll.kernel32.GlobalMemoryStatusEx(c.byref(state)):return False
        return (state.physical>=12*1024*_MIB and state.free>=5120*_MIB and state.headroom>=6300*_MIB)
    except (OSError,AttributeError,ImportError,ValueError):
        return False
@contextmanager
def _environment(run,args):
    # Never retain extra model data. Only one local command may request the larger
    # target at once. Other requests keep their legacy runtime configuration.
    if not _large_local(run,args) or not _SERIAL.acquire(blocking=False):
        yield run.env
        return
    try:
        if _room():yield {**run.env,'GOMEMLIMIT':_GO_SOFT_LIMIT}
        else:yield run.env
    finally:_SERIAL.release()

class Run:
    def __init__(self, exe, folder, docs):
        self.exe = exe
        self.folder = folder
        self.docs = docs
        self.env = {k: v for k, v in os.environ.items()
                    if k.upper() in {'SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','LANG'}}
        # Standard library and engine live in the binary. Never inherit account
        # data, external model roots, server URLs, user library or solver hooks.
        self.env.update(TMP=str(folder), TEMP=str(folder), TMPDIR=str(folder),
                        HOME=str(folder), USERPROFILE=str(folder),
                        OPENSYSML_RECORD_CACHE='0', GOMEMLIMIT='1152MiB', GOMAXPROCS='2')
        self.inputs = ['./' + k for k in docs]
        if len(subprocess.list2cmdline(self.inputs).encode('utf-16-le')) > 56000:
            self.inputs = ['.']

    def execute(self, args, timeout=180):
        try:
            with _environment(self,args) as env:
                return subprocess.run([str(self.exe), *args], cwd=self.folder, env=env,
                                      input=b'', stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                                      timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f'OpenSysML 超过 {timeout} 秒，已终止本次命令') from exc
        except OSError as exc:
            raise ValueError('OpenSysML 无法启动，请检查程序和工作目录权限') from exc

    def version(self):
        p = self.execute(['-version'], timeout=15)
        text = (p.stdout + p.stderr).decode('utf-8', 'replace')
        if p.returncode or not re.search(r'(?m)^sysml v0\.14\.1\s*$', text):
            raise ValueError('本适配器需要 OpenSysML 0.14.1 的 sysml 程序')
        commit = re.search(r'Commit:\s*([0-9a-f]{7,64})\b', text)
        return {'version':'0.14.1', 'commit':commit[1] if commit else '',
                'binary_sha256':sha_file(self.exe)}

    def validate(self):
        p = self.execute(['-no-record-cache', '-strict', '-validate', '-json', *self.inputs])
        try:
            payload = json.loads(p.stdout)
        except (ValueError, UnicodeError) as exc:
            raise ValueError('OpenSysML 未返回可核验的诊断报告') from exc
        if (not isinstance(payload, dict) or 'status' not in payload or
                payload.get('exit') != p.returncode or 'diagnostics' not in payload):
            raise ValueError('OpenSysML 诊断报告结构或退出状态异常')
        diagnostics, details = [], []
        for finding in payload['diagnostics'] or []:
            file = str(finding.get('file') or '').replace('\\','/').removeprefix('./')
            if file not in self.docs:
                file = ''
            row = {'file':file,'line':int(finding.get('line') or 0),'column':int(finding.get('column') or 0),
                   'severity':str(finding.get('severity') or 'unknown'),'code':str(finding.get('code') or ''),
                   'message':clean_message(finding.get('message',''), self.folder)}
            details.append(row)
            diagnostics.append(f"{row['file']}:{row['line']}:{row['column']} "
                               f"{row['severity']}[{row['code']}] {row['message']}")
        errors = sum(r['severity']=='error' for r in details)
        if not errors:
            for err in payload.get('errors') or ():
                diagnostics.append(clean_message(err, self.folder))
                errors += 1
        ok = p.returncode==0 and payload.get('status')=='holds' and not errors
        if not ok and not diagnostics:
            diagnostics.append('OpenSysML 未通过校验，退出码 ' + str(p.returncode))
        evidence = {'validation':'-strict -validate -json','validation_exit':p.returncode,
                    'status':payload['status'],'report_sha256':hashlib.sha256(p.stdout).hexdigest(),
                    'errors':errors,'warnings':sum(r['severity']=='warning' for r in details)}
        return ok, diagnostics, details, evidence

    def convert(self, kind: str) -> Path:
        extra = ['-library-references', 'references.json'] if kind=='api-json' else []
        dest = self.folder / ('model.api.json' if kind=='api-json' else 'model.ttl')
        proc = self.execute(['-no-record-cache','-strict','-convert',kind,*extra,'-o',dest.name,*self.inputs])
        if proc.returncode or not dest.is_file() or dest.stat().st_size == 0:
            errors = [s for s in proc.stderr.decode('utf-8','replace').splitlines()
                      if s and not s.lower().startswith('note:')]
            info = clean_message(errors[-1], self.folder) if errors else f'退出码 {proc.returncode}'
            raise ConversionError(f'OpenSysML 无法完整转换 {kind} 模型，{info}')
        return dest


@contextmanager
def staged(exe: Path, scratch: Path, docs: dict[str, Document]):
    try:
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='sysml-',dir=scratch) as tmp:
            root = Path(tmp)
            for name, unit in docs.items():
                dest = root/name
                if not dest.resolve().is_relative_to(root):
                    raise ValueError('模型路径越界')
                dest.parent.mkdir(parents=True,exist_ok=True)
                with dest.open('xb') as stream:
                    stream.write(unit.utf8)
            yield Run(exe, root, docs)
    except OSError as exc:
        raise ValueError('无法创建、读取或清理此轮隔离模型工作区') from exc


def elements(path: Path):
    """Stream a large array without retaining upstream sourceText and derived lists."""
    decoder = json.JSONDecoder()
    with path.open(encoding='utf-8') as fp:
        chunk = ''
        pos, eof = 0, False
        def fill():
            nonlocal chunk, pos, eof
            block = fp.read(512 * 1024)
            eof = not block
            chunk = chunk[pos:] + block
            pos = 0
        def nonspace():
            nonlocal pos
            while True:
                while pos<len(chunk) and chunk[pos].isspace():
                    pos+=1
                if pos<len(chunk) or eof:
                    return chunk[pos:pos+1]
                fill()
        if nonspace()!='[':
            raise ConversionError('模型图缺少元素数组')
        pos += 1
        first = True
        while nonspace()!=']':
            if not first:
                if nonspace()!=',':
                    raise ConversionError('模型图元素分隔符缺失')
                pos += 1
                nonspace()
            first=False
            while True:
                try:
                    value,pos = decoder.raw_decode(chunk,pos)
                    break
                except json.JSONDecodeError as exc:
                    if eof:
                        raise ConversionError('模型图被截断') from exc
                    fill()
            if not isinstance(value,dict) or not value.get('@id') or not value.get('@type'):
                raise ConversionError('模型图元素缺少身份或元类')
            yield value
        pos += 1
        if nonspace():
            raise ConversionError('模型图数组后存在未解析内容')

