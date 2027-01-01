"""Local OpenSysML editor protocol. Each transaction has an isolated workspace of versioned model files."""
from __future__ import annotations
import contextlib,json,os,subprocess,threading,time
from pathlib import Path
from tempfile import TemporaryDirectory
from .engine_io import documents
from . import __version__

class ModelServiceError(ValueError):
    pass

class LanguageService:
    def __init__(self,runtime:Path,scratch:Path,files:dict[str,bytes],timeout=80):
        self.exe=runtime/'sysml-lsp.exe'
        self.root=scratch
        self.raw=files
        self.timeout=timeout
        self.seq=0
        self.timeout_hit=False
    def __enter__(self):
        if not self.exe.is_file():raise ModelServiceError('缺少 OpenSysML 图形服务。请检查配套运行目录。')
        self.root.mkdir(exist_ok=True,parents=True)
        self.directory=TemporaryDirectory(dir=self.root,prefix='diagram-',ignore_cleanup_errors=True)
        self.loc=Path(self.directory.name).resolve()
        self.process=None
        self.timer=None
        try:
            models,_=documents(self.raw)
            self.uris={}
            self.texts={}
            for item in models.values():
                name=item.name
                fp=self.loc/name
                fp.parent.mkdir(exist_ok=True,parents=True)
                self.uris[name]=fp.as_uri()
                self.texts[name]=item.utf8.decode('utf-8')
                fp.write_bytes(item.utf8)
            env={k:v for k,v in os.environ.items() if k.upper() in ['WINDIR','SYSTEMROOT','PATH','PATHEXT','SYSTEMDRIVE','COMSPEC','LANG','LC_ALL','NUMBER_OF_PROCESSORS']}
            env.update({k:str(self.loc) for k in ('TMP','TEMP','TMPDIR','LOCALAPPDATA','HOME','USERPROFILE','APPDATA','XDG_CACHE_HOME')})
            env.update(GOMEMLIMIT='1100MiB',GOMAXPROCS='4')
            self.process=subprocess.Popen([str(self.exe),'-stdio','-no-record-cache'],cwd=self.loc,env=env,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            self.diagnostics={}
            self.arm_timeout()
            args=dict(processId=None,clientInfo={'name':'NRTS Engineering','version':__version__},rootUri=self.loc.as_uri(),
                      capabilities={'general':{'positionEncodings':['utf-16']},'workspace':{'workspaceFolders':True}},
                      workspaceFolders=[dict(uri=self.loc.as_uri(),name='NRTS')])
            self.init=self.ask('initialize',args)
            self.send(dict(method='initialized',params={}))
            for name,uri in self.uris.items():
                self.send(dict(method='textDocument/didOpen',params={'textDocument':dict(uri=uri,languageId='sysml' if name.lower().endswith('.sysml') else 'kerml',version=1,text=self.texts[name])}))
            return self
        except BaseException:
            self.close()
            raise
    def arm_timeout(self):
        def expire():
            self.timeout_hit=True
            if self.process and self.process.poll() is None:
                with contextlib.suppress(OSError):self.process.kill()
        self.timer=threading.Timer(self.timeout,expire)
        self.timer.daemon=True
        self.timer.start()
    def send(self,obj):
        data=json.dumps(dict(jsonrpc='2.0',**obj),ensure_ascii=False,separators=(',',':')).encode('utf-8')
        try:
            self.process.stdin.write(b'Content-Length: '+str(len(data)).encode('ascii')+b'\r\n\r\n'+data)
            self.process.stdin.flush()
        except (BrokenPipeError,OSError):
            raise ModelServiceError('模型服务连接中断，请重试。') from None
    def ask(self,method,params):
        self.seq+=1
        self.send(dict(id=self.seq,method=method,params=params))
        stream=self.process.stdout
        while True:
            headers={}
            while True:
                line=stream.readline(2000)
                if not line:
                    raise ModelServiceError('解析图形超时，请缩小范围。' if self.timeout_hit else '语言服务未能完成此操作。')
                if line in (b'\r\n',b'\n'):break
                k,_,v=line.partition(b':')
                headers[k.lower()]=v.strip()
            length=int(headers.get(b'content-length',0))
            if not 0<length<=105*1024**2:raise ModelServiceError('返回的图形数据过大或无效，请缩小范围。')
            body=stream.read(length)
            if len(body)!=length:raise ModelServiceError('语言服务在返回图形过程中中断。')
            obj=json.loads(body)
            if obj.get('method')=='textDocument/publishDiagnostics':
                params=obj['params']
                self.diagnostics[params['uri']]=params.get('diagnostics') or []
            if 'method' in obj:
                if 'id' in obj:
                    answer=[None for _ in obj.get('params',{}).get('items',[])] if obj['method']=='workspace/configuration' else None
                    self.send(dict(id=obj['id'],result=answer))
                continue
            if obj.get('id')!=self.seq:continue
            if 'error' in obj:raise ModelServiceError(str(obj['error'].get('message','图形操作未完成。')).replace(str(self.loc),'工程')[:460])
            return obj.get('result')
    def request(self,file,method,**params):
        if file not in self.uris:raise ModelServiceError('这一版工程没有选中的模型。')
        return self.ask('opensysml/'+method,dict(textDocument={'uri':self.uris[file]},**params))
    def close(self):
        if self.timer:self.timer.cancel()
        if self.process:
            with contextlib.suppress(OSError):self.process.stdin.close()
            if self.process.poll() is None:
                with contextlib.suppress(OSError):self.process.terminate()
                try:self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.process.kill();self.process.wait(timeout=3)
            self.process.stdout.close()
        self.directory.cleanup()
    def __exit__(self,*exc):self.close()

