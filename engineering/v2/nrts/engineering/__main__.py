"""python -m nrts.engineering [--data directory] [--no-browser]"""
from __future__ import annotations
import argparse,contextlib,http.client,json,os,re,shutil,sys,tempfile,threading,webbrowser,subprocess
from pathlib import Path
from .runtime import java_executable,verify_runtime,RepoError
from .desk import Desk
from .host import Host
from . import __version__
HOME=Path(__file__).resolve().parents[3]
class InstanceBusy(RuntimeError):pass

def current_url(folder,entry):
    """Reopen only the running instance of the selected local project library."""
    try:
        state=json.loads((folder/'.engineering-window.json').read_text('utf8'))
        number=state['port'];mark=state['mark']
        if not isinstance(number,int) or not 1024<=number<=65535 or not re.fullmatch('[a-f0-9]{32}',mark):return None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',number,timeout=2)) as client:
            client.request('GET','/window')
            answer=client.getresponse()
            if answer.status!=200 or answer.read(80)!=mark.encode():return None
        return 'http://127.0.0.1:'+str(number)+'/'+('#entry='+entry if entry!='projects' else '')
    except (OSError,ValueError,TypeError,KeyError,http.client.HTTPException):
        return None

@contextlib.contextmanager
def window_hint(server,folder):
    hint=folder/'.engineering-window.json'
    hint.write_text(json.dumps({'port':server.server_port,'mark':server.window_key}),encoding='utf-8')
    try:yield
    finally:
        with contextlib.suppress(OSError):hint.unlink()

def configure(runtime,folder):
    temp=folder/'temp';temp.mkdir(exist_ok=True,parents=True)
    for k in ('TEMP','TMP'):os.environ[k]=str(temp)
    tempfile.tempdir=str(temp)
    os.environ['SYSMLV2_CACHE_DIR']=str(folder/'compiler-cache')
    os.environ['NRTS_SYSML']=str(runtime/'nrts'/'sysmlv2.exe')
    os.environ['NRTS_STORAGE']=str(folder)
    lib=runtime/'nrts'/'library'
    if not lib.is_dir() and os.getenv('NRTS_LIB'):lib=Path(os.environ['NRTS_LIB'])
    os.environ['NRTS_LIB']=str(lib)
    if not shutil.which('git'):
        choices=[Path('C:/Program Files/Git/cmd'),Path('C:/Program Files/Git/bin'),
            Path.home()/'.cache'/'codex-runtimes'/'codex-primary-runtime'/'dependencies'/'native'/'git'/'cmd']
        for path in choices:
            if (path/'git.exe').is_file():
                os.environ['PATH']=str(path)+os.pathsep+os.environ.get('PATH','')
                break
    if not shutil.which('git'):raise RuntimeError('需要本机 Git 程序，请安装 Git for Windows。')

@contextlib.contextmanager
def exclusive(root):
    root.mkdir(exist_ok=True,parents=True)
    with (root/'.instance').open('a+b') as f:
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e:raise InstanceBusy('此工程库已在运行。请返回已打开的页面，或先关闭原服务。') from e
        try:yield
        finally:
            if os.name=='nt':
                f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

def main(argv=None):
    parser=argparse.ArgumentParser(description='NRTS · 工程管理')
    parser.add_argument('--data',type=Path,default=Path(os.getenv('NRTS_PROJECTS',str(HOME/'data'))))
    parser.add_argument('--runtime',type=Path,default=Path(os.getenv('NRTS_RUNTIME',str(HOME/'runtime'))))
    parser.add_argument('--check',action='store_true',help='检查本机组件，不启动服务')
    parser.add_argument('--port',default=0,type=int)
    parser.add_argument('--no-flexo',action='store_true',help='仅启动本机版本功能，共享任务保留待同步')
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--entry',choices=['projects','topology','board','electronics'],default='projects',help='登录后打开的工作区')
    parser.add_argument('--oidc-config',type=Path)
    opts=parser.parse_args(argv)
    root=opts.data.resolve();tools=opts.runtime.resolve()
    os.environ.setdefault('NRTS_STUDIO_HOME',str(HOME))
    if not (tools/'sysml.exe').is_file():raise RuntimeError('请先运行 setup.cmd 安装并核对运行组件。')
    configure(tools,root)
    if opts.check:
        count=verify_runtime(tools)
        print('NRTS 工程管理',__version__,'·',count,'项运行文件核对一致')
        for args in (['git','--version'],[str(tools/'sysml.exe'),'-version'],[str(tools/'sysml-lsp.exe'),'-version'],[os.environ['NRTS_SYSML'],'--version']):
            p=subprocess.run(args,capture_output=True,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if p.returncode:raise RuntimeError('程序启动检查失败。'+Path(args[0]).name)
            print((p.stdout or p.stderr).decode('utf-8','replace').splitlines()[0])
        if not opts.no_flexo:print('Java',java_executable())
        print('系统标准库',os.environ['NRTS_LIB'] if Path(os.environ['NRTS_LIB']).is_dir() else '未配置，原工作台的独立复验不可用')
        return
    provider=None
    if opts.oidc_config:
        from .access_oidc import OIDCProvider
        provider=OIDCProvider(**json.loads(opts.oidc_config.read_text('utf-8-sig')))
    with contextlib.ExitStack() as stack:
        try:stack.enter_context(exclusive(root))
        except InstanceBusy:
            url=current_url(root,opts.entry)
            if opts.no_browser or not url:raise
            print('沿用此工程库当前已运行的工作台。',flush=True)
            webbrowser.open(url)
            return
        print('正在核对运行组件，加载本机工程库…',flush=True)
        app=Desk(root,tools,flexo=not opts.no_flexo,oidc=provider)
        try:
            with Host(app,opts.port) as server,window_hint(server,root):
                print('工作台已就绪。浏览器关闭后可用 Ctrl+C 退出，也可从账号菜单关闭服务。')
                url=server.url(opts.entry)
                print(url,flush=True)
                if not opts.no_browser:threading.Thread(target=webbrowser.open,args=(url,),daemon=True).start()
                try:server.serve_forever(.25)
                except KeyboardInterrupt:pass
        finally:
            app.close()
            print('工作台已关闭，本机版本和待同步记录已保留。')
if __name__=='__main__':
    try:main()
    except (RuntimeError,ValueError,OSError,RepoError) as e:
        print('启动未完成。',str(e),file=sys.stderr)
        raise SystemExit(1)

