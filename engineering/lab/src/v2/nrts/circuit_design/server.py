"""Single-user loopback service. Only sealed examples and explicitly created jobs are exposed."""
from __future__ import annotations
import json,os,re,threading,tempfile,sys,webbrowser,http.server,secrets,hmac
from urllib.parse import unquote,urlsplit
from pathlib import Path
from .input import check,Halt,unique_json,exact
from .workflow import generate,describe_error
from .presentation import page
from .export import portable,write
from ..electronics.runtime import Runtime

def js(data):
    return json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf8')
class Projects:
    def __init__(self,package,home,rt=None):
        self.package=Path(package);self.home=Path(home)
        self.initial=json.loads((self.package/'bundle.json').read_bytes())
        self.views=dict(self.initial);self.jobs={}
        self.lock=threading.Lock();self.active=False;self.rt=rt
        self.token=secrets.token_urlsafe(30)
    def snapshot(self):
        with self.lock:return dict(self.views)
    def submit(self,payload):
        check(type(payload)is dict,'mode','本机入口仅接收键值对象。')
        options={}
        if payload.get('mode')=='online':
            exact(payload,['mode','prompt','consent'])
            check(payload['consent']is True and isinstance(payload['prompt'],str)and 1<=len(payload['prompt'])<=1800,
                  'consent','缺少授权或需求文本超出范围。')
            options=dict(mode='online',prompt=payload['prompt'],online_consent=True)
        elif payload.get('mode')=='repair':
            exact(payload,['mode','base','revision','expected','confirm'])
            check(payload['confirm'] is True and type(payload['base'])is str,'consent','请核对建议阻值后再生成。')
            base=self.snapshot().get(payload['base'])
            check(base and not base.get('host',{}).get('eligible',True)and payload['revision']==base['revision'] and
                  base.get('repairPlan') and base['repairPlan']['modelHash']==payload['expected'],
                  'stale','调阻建议已过期或未提供，请重新载入当前版本。')
            options=dict(mode='repair',base=base)
        elif payload.get('mode')=='model':
            exact(payload,['mode','model','base','revision'])
            check(type(payload['base'])is str and type(payload['model'])is str and payload['model'].strip()and
                  len(payload['model'].encode('utf8'))<=480000,'size','请选择当前有效的修订。')
            base=self.snapshot().get(payload['base'])
            check(base and payload['revision']==base['revision'],'stale','基础修订已变更，请刷新。')
            options=dict(mode='model',source=payload['model'],base=base)
        else:raise Halt('mode','只支持新需求和本地复算。')
        with self.lock:
            check(not self.active,'busy','另一项任务正在执行，请稍后提交。')
            check(len(self.jobs)<50,'capacity','单次会话任务已达上限，请保存结果后重新启动。')
            code='V'+str(len(self.jobs)+1).zfill(2)
            self.active=True;self.jobs[code]=dict(status='working',stage='任务已接收')
        th=threading.Thread(target=self.execute,args=(code,options),daemon=False)
        th.start()
        return code
    def progress(self,code):
        with self.lock:
            check(code in self.jobs,'unknown','当前服务中没有这个任务。')
            current=dict(self.jobs[code])
            if current['status']=='done':current['result']=self.views[code]
            return current
    def execute(self,code,options):
        def stage(msg):
            with self.lock:self.jobs[code]['stage']=msg
        try:
            if self.rt is None:self.rt=Runtime()
            out=self.home/code
            data=generate(dest=out,stage=stage,rt=self.rt,**options)
            write(self.home,code+'.zip',portable(out))
            with self.lock:
                self.views[code]=data;self.jobs[code]=dict(status='done')
        except Exception as err:
            msg=describe_error(err)
            with self.lock:self.jobs[code]=dict(status='error',message=msg)
            print(code,'·',msg,flush=True)
        finally:
            with self.lock:self.active=False
    def download(self,url):
        m=re.fullmatch(r'/cases/([A-Z][A-Z0-9]{1,5})(?:\.zip|/([A-Za-z0-9_一-鿿-]+\.[A-Za-z0-9]+))',unquote(url,errors='strict'))
        check(m,'file','无效的下载地址。')
        key,filename=m.groups()
        check(key in self.snapshot(),'file','项目不存在。')
        root=self.package/'cases' if key in self.initial else self.home
        f=root/key/filename if filename else root/(key+'.zip')
        check(f.is_file()and not f.is_symlink()and f.resolve().is_relative_to(root.resolve()),'file','未登记下载文件。')
        return f
class Handler(http.server.BaseHTTPRequestHandler):
    server_version='NRTS';sys_version=''
    def log_message(self,fmt,*args):pass
    def setup(self):
        super().setup();self.connection.settimeout(12)
    def finish_response(self,code,data,ctype='application/json; charset=utf-8',download=None):
        raw=data if isinstance(data,bytes)else js(data)
        self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        if download:
            from urllib.parse import quote
            self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(download))
        self.end_headers();self.wfile.write(raw)
    def dispatch(self,post=False):
        h=self.headers;s=self.server;store=s.projects
        expected='127.0.0.1:'+str(s.server_port)
        if (h.get_all('Host')!=[expected] or self.client_address[0]!='127.0.0.1' or
            h.get('Sec-Fetch-Site','none')not in ('same-origin','none') or
            ('Origin'in h and h.get_all('Origin')!=['http://'+expected])):
            return self.finish_response(403,dict(message='禁止跨来源请求。'))
        url=self.path
        if url=='/'and not post:
            return self.finish_response(200,page(store.snapshot(),store.token).encode(),'text/html; charset=utf-8')
        if url=='/favicon.ico'and not post:return self.finish_response(204,b'')
        if url.startswith('/cases/')and not post:
            f=store.download(url)
            return self.finish_response(200,f.read_bytes(),'application/octet-stream',f.name)
        if not hmac.compare_digest(h.get('X-NRTS-Key','').encode('utf8'),store.token.encode()):
            return self.finish_response(403,dict(message='本机会话已过期，请重新打开。'))
        if post and url=='/api/preview':
            if (h.get_all('Origin')!=['http://'+expected] or h.get_content_type()!='application/json'
                or h.get('Transfer-Encoding') or len(h.get_all('Content-Length',[]))!=1):
                return self.finish_response(403,dict(message='本机请求缺少来源信息。'))
            n=int(h['Content-Length'])
            if not 0<n<=512*1024:return self.finish_response(413,dict(message='数据过大。'))
            req=unique_json(self.rfile.read(n))
            return self.finish_response(202,dict(id=store.submit(req)))
        m=re.fullmatch('/api/job/(V[0-9]{2})',url)
        if m and not post:return self.finish_response(200,store.progress(m[1]))
        return self.finish_response(404,dict(message='本机入口不存在。'))
    def guarded(self,post):
        try:self.dispatch(post)
        except (ConnectionError,TimeoutError):pass
        except (Halt,ValueError,TypeError,UnicodeError,OverflowError)as e:
            self.finish_response(400,dict(message=describe_error(e)))
        except Exception:self.finish_response(500,dict(message='本地请求未完成。'))
    def do_GET(self):self.guarded(False)
    def do_POST(self):self.guarded(True)

def create_server(package,home,port=0):
    s=http.server.ThreadingHTTPServer(('127.0.0.1',port),Handler)
    s.projects=Projects(package,home)
    return s
def serve(package,port=0,auto_open=True):
    with tempfile.TemporaryDirectory(prefix='nrts-session-')as folder:
        with create_server(package,folder,port)as s:
            url='http://127.0.0.1:'+str(s.server_port)+'/'
            print(url,flush=True)
            print('会话关闭前请导出新项目。按 Ctrl+C 退出，原件始终只读。',flush=True)
            if auto_open:webbrowser.open(url)
            try:s.serve_forever()
            except KeyboardInterrupt:pass
            finally:
                if s.projects.active:
                    print('正在完成本机检查，等待独立编辑器退出。',flush=True)
                    import time
                    while s.projects.active:time.sleep(.2)
