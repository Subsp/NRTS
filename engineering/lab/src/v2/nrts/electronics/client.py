"""JLCEDA local bridge. Never point an editor at a source archive. No active-user session lookup."""
from __future__ import annotations
import base64
import contextlib
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
from ..kernel import require

SCRIPT = Path(__file__).with_name('native_check.js')
import os
EXE = Path(os.environ.get("NRTS_EDITOR", "C:/Program Files/lceda-pro/lceda-pro.exe"))
def sha(data):
    return hashlib.sha256(data).hexdigest()


def profile(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))["profile"]


def disk(root):
    return {p.relative_to(root).as_posix():sha(p.read_bytes())
            for p in sorted(root.rglob('*')) if p.is_file() and p.suffix in ('.eprj3','.epcb2','.ecfg','.esch2','.evar')}


class Client:
    def __init__(self, root, exe=EXE):
        self.root=Path(root).resolve(strict=True)
        self.exe=Path(exe).resolve(strict=True)
        self.history=[]
        self.version=self.run('--help',raw=True).strip().splitlines()[0]
        require(self.version.startswith('JLCEDA Pro 4.1.105.'),'eda.client_version',self.version)

    def run(self,*args,raw=False,timeout=180):
        r=sp.run([str(self.exe),*args],stdin=sp.DEVNULL,capture_output=True,
                 creationflags=getattr(sp,'CREATE_NO_WINDOW',0),timeout=timeout)
        out=r.stdout.decode("utf-8-sig").strip()
        if raw and r.returncode==0:
            return out
        try:
            envelope=json.loads(out)
        except ValueError:
            raise ValueError("no editor receipt") from None
        ok=r.returncode==0 and envelope.get("ok") is True
        self.history.append(dict(op=args[0],ok=ok,ms=envelope.get('durationMs'),sha256=sha(r.stdout)))
        require(ok,"eda.command",str(envelope.get('error'))[:440])
        return envelope["value"]

    @contextlib.contextmanager
    def session(self,path=None):
        args=['open','--headless']
        if path:
            path=path.resolve(strict=True)
            require(path.is_relative_to(self.root) and path.suffix=='.eprj3','eda.path','outside temporary project')
            args+=['--path',path.as_posix()]
        opened=self.run(*args)
        sid=opened['sessionId']
        require(opened.get('headless') is True and re.fullmatch('[a-zA-Z0-9-]+',sid),'eda.session','not a hidden test session')
        try:
            require((not path and not opened.get('path')) or (path and Path(opened['path']).resolve()==path),'eda.session','path mismatch')
            yield sid
        finally:
            closed=self.run('session','close','--session',sid,'--destroy')
            require(closed.get('sessionId')==sid and closed.get('status')=='closed','eda.close','no close receipt')

    def import_archive(self, data, name):
        require(re.fullmatch('[a-zA-Z0-9_-]+',name) and len(data)<40*1024**2,'eda.input','invalid name or size')
        dest=self.root/name
        dest.mkdir()
        with self.session() as sid:
            script=dest/"offline-import.js"
            # The archive is encoded as bytes, never executed as JavaScript.
            program="""const bytes=Uint8Array.from(atob('BASE64STRING'),c=>c.charCodeAt(0));
const file=new File([bytes],'Study.epro2',{type:'application/zip'});
const result=await eda.sys_FileManager.importProjectByProjectFile(file,'JLCEDA Pro',{},
  {operation:'Offline Client Local Path',folderPath:FOLDER,fileFormat:'eprj3'});
if(!result||!result.uuid) throw Error('No local project');
return {uid:result.uuid};"""
            script.write_text(program.replace('FOLDER',json.dumps(dest.as_posix())).replace(
                'BASE64STRING',base64.b64encode(data).decode('ascii')),encoding="utf-8")
            try:
                self.run('invoke','--session',sid,'--code-file',script.as_posix(),'--timeout','140000')
            finally:
                script.unlink(missing_ok=True)
        path,=dest.rglob("*.eprj3")
        require(path.resolve().is_relative_to(dest),'eda.path','unexpected import directory')
        return path

    def inspect(self,path,*,repour=False,netlists=True,sync=False,probe=()):
        path=path.resolve(strict=True)
        require(path.is_relative_to(self.root),'eda.path','outside study directory')
        target=profile(path)
        require(len(probe)<=12 and all(re.fullmatch('[0-9a-f]{16,32}',k)for k in probe),'eda.probe','line identifiers')
        spec=dict(path=path.as_posix(),pcbs=sorted(target['pcbs']),pages=sorted(target['sheets']),probeLines=list(probe),
                  repour=repour,netlists=netlists,sync=sync,schematics=sorted(target['schematics']))
        require(not sync or (repour and len(spec['schematics'])==1 and len(spec["pcbs"])==1
                and (self.root/"sync-study").resolve() in path.parents), "eda.scope","sync is allowed only in a fresh isolated sync-study")
        before=disk(path.parent)
        cursor=len(self.history)
        with self.session(path) as sid:
            result=self.run('invoke','--session',sid,'--code-file',SCRIPT.resolve().as_posix(),
                            '--args',json.dumps(spec,ensure_ascii=False,separators=(',',':')),'--timeout','160000')
        return dict(result,client=self.version,commands=self.history[cursor:],source=before,
                    readback=disk(path.parent),scriptHash=sha(SCRIPT.read_bytes()))
