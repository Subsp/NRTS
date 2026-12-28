"""Loopback only. No model call on connect. Explicit submit gets a disposable, bounded tool ledger."""
from __future__ import annotations
import hmac
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import threading
import time
import webbrowser
from .bundle import bundle_study
from ..kernel import Problem,require,digest,packed
from .agent import ReviewProject,TrialProject,ask
from .evidence import Basis,decode,fingerprint
from .study import CANDIDATE,Study,write
from .handoff import Packet,Receiver,export,pins,tree
from .snapshot import load,read
from .presentation import payload,render,drawing

JOBS={
 'RoutingIntent':'正在用两种建模工具核对拟改走线的留量与位移',
 'Source':'正在导入原件的离线副本','RepourWrite':'正在重算接地覆铜','Repour':'正在重开覆铜副本',
 'Route':'正在复查局部走线方案','Candidate':'正在校验新归档','CandidateReopen':'正在独立重开',
 'FreshRebuild':'正在重新导入并覆铜','FreshReopen':'正在核对保存后回读','OpenSysML':'正在核对模型归属和端点',
 'ReviewSource':'正在检查原始模型','ReviewRepour':'正在核对覆铜后的模型','ReviewRoute':'正在核对走线后的模型',
 'ReviewCandidate':'正在核对副本模型','InterlockStudy':'正在核对历史互锁','InputStudy':'正在核对输入试算'
}
ERRORS={'agent.executable':'未找到本机 Codex 程序。','agent.timeout':'本轮调用超时，未形成核实结论。',
    'agent.cancelled':'本轮已停止。','agent.provider':'模型未完成响应，请检查本机登录、模型权限和网络。',
    'agent.receipts':'模型调用与宿主记录不一致。','agent.citation':'引用的回执未获本机核实。',
    'source.stale':'原件或模型已换版，请先更新基线。','eda.artifacts':'本机证据包发生变化，拒绝沿用旧结论。',
    'eda.stale_submission':'输入修订与本机记录不符。','eda.runtime':'建模工具版本不同，无法沿用当前结果。',
    'eda.not_qualified':'当前工程不在已验证的试改范围。','eda.busy':'当前已有试验在运行，请等待结束。',
    'eda.invalid_job':'本轮工作已结束或过期。','eda.request':'无效的请求。','eda.input':'不支持这个输入。',
    'eda.launch':'当前运行环境缺少工具或证据。','eda.engine_conflict':'两种工具判定不一致，已保留冲突。',
    'eda.command':'编辑器没有返回有效的成功回执，请核对本机编辑器状态。本轮没有通过结论。',
    'eda.management_revision':'工程版本、构型、工况或输入快照与本次交接不一致。',
    'eda.management_coverage':'工程管理端所列连接不完整或不唯一。',
    'eda.management_endpoints':'连接端点或次序发生变化，不能挂接。'}


def explain(exc):
    if isinstance(exc,subprocess.TimeoutExpired) or (isinstance(exc,Problem)and
               exc.code=='eda.command' and 'REQUEST_TIMEOUT'in str(exc.details)):
        return '本机工具调用超时，未取得有效回执。本轮没有通过结论，原试验未被覆盖。'
    if isinstance(exc,Problem):
        return ERRORS.get(exc.code,'本机校验拒绝本次操作。')
    return '未能完成本机复核。请检查工具、输入和试验目录。'


class Bench:
    def __init__(self,package,scratch,provider=None):
        self.package=Path(package).resolve(strict=True)
        self.record=self.package/'study'
        self.basis=Basis.read()
        self.expected=read(self.record/'interface'/'pins.json')
        self.receiver=Receiver()
        self.receiver.inspect(self.record,self.basis,self.expected)
        self.packet=Packet.model_validate(read(self.record/'interface'/'submission.json'))
        self.data=load(self.record/'evidence')
        self.extra=read(self.package/'panel.json')
        self.scratch=Path(scratch).resolve(strict=True)
        self.provider=provider
        self.ledger=None
        self.jobs={}
        self.active=None
        self.lock=threading.Lock()
        self.history=[]
        self.hashes={k:digest((self.package/k).read_bytes()) for k in
           ('panel.json','study/interface/submission.json','study/interface/pins.json','study/interface/schema.json')}
        require(self.extra['crosswalk']==self.data['mapping'] and self.extra['schema']==read(self.record/'interface'/'schema.json'),
                'eda.artifacts','UI mismatch')
        self.verify()
    def verify(self):
        self.basis.recheck()
        require(self.hashes=={k:digest((self.package/k).read_bytes())for k in self.hashes}
          and tree(self.record/'evidence')==self.packet.VerificationRun.artifacts,'eda.artifacts','file drift')
    def page(self,key,nonce):
        return render(payload(self.record/'evidence',self.extra,self.packet),key=key,nonce=nonce).encode('utf8')

    def begin(self,mode,question):
        require(mode in ('review','trial') and type(question)is str and 0<len(question.strip())<=1500
            and all(c in '\n\r\t\u3000'or c.isprintable()for c in question),'eda.request','question')
        with self.lock:
            require(not self.active,'eda.busy','already running')
            uid=secrets.token_hex(10)
            self.active=uid
            self.jobs[uid]={'state':'running','progress':'正在复核原件与隔离试验依据…','stop':threading.Event()}
            if len(self.jobs)>60:
                self.jobs.pop(next(iter(self.jobs)))
            self.worker=threading.Thread(target=self.run,args=(uid,mode,question.strip()),name='circuit-study')
            self.worker.start()
        return dict(state="running",id=uid)

    def run(self,uid,mode,question):
        entry=self.jobs[uid]
        def progress(tag):
            require(not entry['stop'].is_set(),'agent.cancelled','stop')
            entry['progress']=JOBS.get(tag,'正在核对工程数据')
        def record(ledger):
            self.ledger=ledger
            entry['progress']='智能体正在选择工具并核对证据…'
        try:
            self.verify()
            study=None
            if mode=='trial':
                study=Study(self.scratch/uid,self.basis,self.data['source'],progress=progress)
                project=TrialProject(study)
            else:
                project=ReviewProject(self.data,self.verify)
            answer=ask(project,question,history=() if study else tuple(self.history[-3:]),stop=entry['stop'],
                       feedback=record,provider=self.provider)
            self.verify()
            if study:
                if study.stage=='Saved':
                    progress_text='本次试验已完成，交接仍待人工评审。'
                    same=study.delta['candidate']==self.packet.ChangeSet.candidate
                    answer['trial']=progress_text+('归档与当前展示副本逐字节一致。' if same else
                        '本轮归档不同，原视图仍为上一次试验，请下载本轮证据。')
                    if not same:
                        answer['display']=None
                    evidence=study.out
                    write(evidence/'agent.json',dict(answer,question=question))
                    packet=export(study.root,self.basis)
                    Receiver().inspect(study.root,self.basis,pins(packet))
                    target=study.root/'review.zip'
                    bundle_study(study.root,target)
                    entry['downloads']={'board':evidence/CANDIDATE,'evidence':target}
                    answer['downloads']=uid
                else:
                    answer['display']=None
                    answer['trial']='本轮已停在试验中间阶段，未形成可交接的已复核副本。'
            else:
                self.history.append(dict(request=question,answer=answer["answer"]["message"]))
            entry.update(result=answer,state='complete')
        except Exception as exc:
            entry.update(message=explain(exc),state='failed')
        finally:
            with self.lock:
                self.active=None
                self.ledger=None
    def dispatch(self,cmd):
        require(isinstance(cmd,dict),'eda.request','object')
        op=cmd.get('op')
        if op=='start':
            require(set(cmd)=={'op','mode','question'},'eda.request','shape')
            return self.begin(cmd['mode'],cmd['question'])
        require(op in ('status','cancel') and set(cmd)=={'op','id'} and type(cmd['id']) is str,
                'eda.request','shape')
        job=self.jobs.get(cmd['id'])
        require(job is not None,'eda.invalid_job','job')
        if op=='cancel' and job['state']=='running':
            job['stop'].set()
        out={k:v for k,v in job.items() if k in ('state','progress','message','result')}
        if out['state']=='running'and self.ledger:
            ok=sum(1 for r in self.ledger.events if r['ok'])
            out['progress']+=f'　已收到 {ok} 份回执'
        if out['state']=='complete':
            self.verify()
        return out
    def close(self):
        if self.active:
            self.jobs[self.active]['stop'].set()
        if hasattr(self,'worker'):
            self.worker.join()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass
    def send_bytes(self,status,media,data,*,download=None):
        self.send_response(status)
        self.send_header('Content-Type',media)
        self.send_header('Cache-Control','no-store, max-age=0')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy',
            "default-src 'none'; script-src 'nonce-"+self.server.nonce+"'; style-src 'unsafe-inline'; "
            "img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if download:
            self.send_header('Content-Disposition','attachment; filename="'+download+'"')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def respond(self,code,obj):
        self.send_bytes(code,'application/json; charset=utf-8',packed(obj).encode('utf8'))
    def trusted(self):
        return self.headers.get('Host')==self.server.authority and ipaddress.ip_address(self.client_address[0]).is_loopback
    def do_GET(self):
        if not self.trusted():
            return self.respond(403,dict(error='请求来源不符。'))
        if self.path==self.server.route:
            return self.send_bytes(200,'text/html; charset=utf-8',self.server.html)
        match=re.fullmatch(re.escape(self.server.route)+r'download/([a-f0-9]{20})/(board|evidence)',self.path)
        if match:
            job=self.server.bench.jobs.get(match[1],{})
            p=job.get("downloads",{}).get(match[2])
            if job.get('state')=='complete'and p and p.is_file() and p.resolve().is_relative_to(self.server.bench.scratch):
                return self.send_bytes(200,'application/zip',p.read_bytes(),download=p.name)
        return self.respond(404,dict(error='未找到页面。'))
    def do_POST(self):
        if not(self.trusted() and self.path==self.server.route+'command' and
           self.headers.get('Origin')=='http://'+self.server.authority and
           hmac.compare_digest(self.headers.get('X-Nrts-Session','').encode(),self.server.key.encode()) and
           self.headers.get_content_type()=='application/json' and not self.headers.get('Transfer-Encoding')):
            return self.respond(403,dict(error='请求来源不符。'))
        try:
            size=int(self.headers.get('Content-Length','-1'))
            require(0<size<=12000,'eda.request','length')
            request=decode(self.rfile.read(size))
            response=self.server.bench.dispatch(request)
        except Exception as e:
            return self.respond(400,dict(error=explain(e)))
        self.respond(200,response)


def spawn_http(bench):
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    server.authority='127.0.0.1:'+str(server.server_port)
    server.route='/'+secrets.token_hex(16)+'/'
    server.key=secrets.token_urlsafe(32)
    server.nonce=secrets.token_urlsafe(26)
    server.bench=bench
    server.html=bench.page(server.key,server.nonce)
    server.url='http://'+server.authority+server.route
    return server


def serve(package,scratch,*,open_browser=False):
    bench=Bench(package,scratch)
    with spawn_http(bench)as server:
        print('已启动四工位控制板工作台。原件只读，提交问题后才会调用在线模型。')
        print('关闭此窗口将停止本机服务。请先下载要保留的本轮证据。')
        print(server.url,flush=True)
        if open_browser:
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            bench.close()
