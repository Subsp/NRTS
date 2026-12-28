"""Durable, ordered Flexo replication. A local receipt and a repository receipt are distinct facts."""
from __future__ import annotations
from pathlib import Path
from decimal import Decimal,InvalidOperation
from urllib.parse import urlsplit
import base64,contextlib,json,re,threading,time,traceback,zlib
from .runtime import RepoError
from .upstream import sync_elements, push_archive
from .vault import (Vault,one,rows,packed,project,branch,revision,manifest,models,is_model,audit,
                    digest,stamp,demand,fingerprint,safe_name,safe_set)

def check(ok,text):
    if not ok:raise RepoError(text)
def ident(ref):
    x=ref.get('@id') if isinstance(ref,dict) else ref
    check(isinstance(x,str) and bool(re.fullmatch('[a-zA-Z0-9_-]{1,72}',x)),'仓库没有返回有效标识。')
    return x
def receipt(db,action,obj):
    row=one(db,'SELECT state,receipt FROM jobs WHERE action=? AND object=?',action,obj)
    check(row and row['state']=='verified','上一步尚未完成仓库回读。')
    return json.loads(row['receipt'])
def prefix(p):
    return '/orgs/sysmlv2/repos/'+ident(p)
def meta_data(r,items):
    return dict(schema='nrts/v1',project=r['project'],revision=r['id'],branch=r['branch'],files=items,
                previous=r['prev'],source=r['other'],git=r['git'],number=r['number'],author=r['actor'],
                comment=r['comment'],stamp=r['stamp'],review=r['meta'].get('review',''),checks=fingerprint(r['summary']))
def line_for(r,meta):
    txt=base64.b64encode(zlib.compress(packed(meta).encode(),8)).decode()
    return (f'\n<urn:nrts:workspace> <urn:nrts:revision> "{r["id"]}" ; <urn:nrts:manifest> "{txt}" .\n').encode()

class Replicator:
    def __init__(self,vault,engine,stack):
        self.v=vault;self.stack=stack;self.engine=engine
        self.stop=threading.Event();self.wake=threading.Event()
        self.runner=None;self.gate=threading.Lock()
        self.processing='';self.activity=''
    def start(self):
        if self.stack is None or self.runner is not None:return
        self.runner=threading.Thread(target=self._run,daemon=True,name='FlexoSync')
        self.runner.start()
    def close(self):
        self.stop.set();self.wake.set()
        if self.runner:self.runner.join(1.5)
        if self.stack:self.stack.close()
        if self.runner:self.runner.join(5)
    def status(self):
        s=self.stack
        online=bool(s and s.running())
        canRestart=bool(s and not online and (s.issue or s.ready.is_set()) and not self.stop.is_set())
        message=(s.issue or ('共享服务意外退出' if canRestart else s.stage) if s else '仅本地模式')
        return dict(online=online,message=message,restartable=canRestart,seq=self.processing,activity=self.activity)
    def _request(self,*a,**kw):
        check(self.stack and self.stack.running(),'共享仓库未就绪，请稍后重试。')
        return self.stack.call(*a,**kw)
    def _run(self):
        while not self.stop.is_set():
            try:
                if self.stack.running() and self.next():continue
            except Exception:
                self.activity='同步队列需要检查'
            self.wake.wait(.85);self.wake.clear()
    def next(self):
        with self.gate,self.v.db(True) as db:
            job=one(db,"""SELECT * FROM jobs j WHERE j.state='queued' AND NOT EXISTS(
             SELECT 1 FROM jobs k WHERE j.project=k.project AND k.seq<j.seq AND k.state!='verified')
             ORDER BY j.seq LIMIT 1""")
            if not job:return False
            db.execute("UPDATE jobs SET state='running',tries=tries+1,message='正在与 Flexo 对账' WHERE seq=?",(job['seq'],))
        t=time.monotonic();seq=job['seq'];self.processing=seq
        try:
            data=self.work(job)
            data['elapsedMs']=round((time.monotonic()-t)*1000)
            with self.v.db(True) as db:
                db.execute("UPDATE jobs SET state='verified',receipt=?,message='仓库回读一致',finished=? WHERE seq=?",(packed(data),stamp(),seq))
                audit(db,job['project'],'Flexo','synced',dict(kind=job['action'],object=job['object'],head=data.get('head'),seq=seq),
                      rid=job['object'] if job['action']=='revision' else '')
        except Exception as err:
            msg=(str(err)[:350] if isinstance(err,(RepoError,ValueError)) else '同步中断，'+type(err).__name__+'。已保留本机记录。')
            with self.v.db(True) as db:
                db.execute("UPDATE jobs SET state=?,message=?,finished=? WHERE seq=?",('queued' if self.stop.is_set() else 'failed',msg,stamp(),seq))
                if not self.stop.is_set():audit(db,job['project'],'Flexo','sync_error',dict(seq=seq,message=msg))
        finally:self.processing='';self.activity=''
        return True
    def _query(self,url,statement):
        r=self._request('layer','POST',url+'/query',statement,kind='application/sparql-query',accept='application/sparql-results+json',timeout=175).ok().json()
        return [{k:v.get('value') for k,v in item.items()} for item in r['results']['bindings']]
    def record(self,url):
        x=self._query(url,'SELECT ?rev ?snapshot WHERE { <urn:nrts:workspace> <urn:nrts:revision> ?rev ; <urn:nrts:manifest> ?snapshot } LIMIT 2')
        if not x:return None
        check(len(x)==1,'仓库版本记录不唯一，停止覆盖。')
        data=zlib.decompressobj().decompress(base64.b64decode(x[0]['snapshot'],validate=True),2_000_000)
        obj=json.loads(data)
        check(obj.get('revision')==x[0]['rev'] and obj.get('schema')=='nrts/v1','仓库清单格式异常。')
        return obj
    def _head(self,p,b):
        return ident(self._request('api','GET','/projects/'+p+'/branches/'+b).ok().json()['head'])
    def _resolve(self,base,key,desired):
        prev=self._request('api','GET',base+'/'+key,timeout=35)
        if prev.status==404:
            post=self._request('api','POST',base,desired,timeout=130)
            if post.status//100!=2:
                prev=self._request('api','GET',base+'/'+key)
                if prev.status!=200:post.ok()
            else:prev=post
        record=prev.ok().json()
        check(ident(record)==key and record.get('name')==desired['name'],'同标识的仓库对象与待写入对象不符。')
        actual=self._request('api','GET',base+'/'+key).ok().json()
        check(ident(actual)==key and actual['name']==desired['name'],'仓库对象回读不一致。')
        return actual
    def work(self,job):
        key=job['object'];p=job['project']
        with self.v.db() as db:
            proj=project(db,p)
            if job['action']=='project':
                initial=proj['main']
            elif job['action']=='branch':
                b=branch(db,p,key);start=receipt(db,'revision',b['fork'])['head']
            elif job['action']=='tag':
                tag=one(db,'SELECT * FROM tags WHERE project=? AND id=?',p,key)
                start=receipt(db,'revision',tag['rev'])['head']
            else:
                r=revision(db,p,key)
                prior=receipt(db,'revision',r['prev'])['head'] if r['prev'] else receipt(db,'project',p)['head']
        api='/projects/'+ident(p)
        if job['action']=='project':
            self.activity='建立持久化项目'
            response=self._resolve('/projects',p,{'@id':p,'@type':'Project','name':proj['name'],'description':'NRTS '+p,'defaultBranch':{'@id':initial}})
            check(ident(response['defaultBranch'])==initial and response['description']=='NRTS '+p,'已有同标识仓库，拒绝覆盖。')
            head=self._head(p,initial)
            root=prefix(p)+'/branches/'+initial
            check(not self._query(root,'SELECT ?s WHERE { ?s ?p ?o } LIMIT 1'),'目标项目已有内容，请先对账。')
            return dict(head=head,project=p,branch=initial)
        if job['action']=='branch':
            self.activity='创建并回读独立分支'
            result=self._resolve(api+'/branches',key,{'@id':key,'@type':'Branch','name':b['name'],'head':{'@id':start}})
            check(ident(result['head'])==start,'仓库分支起点已变化，暂停合入。')
            return dict(head=start,branch=key,fork=b['fork'])
        if job['action']=='tag':
            self.activity='固定基线标签'
            result=self._resolve(api+'/tags',key,{'@id':key,'@type':'Tag','name':tag['name'],'taggedCommit':{'@id':start}})
            check(ident(result['taggedCommit'])==start,'同名标签并未指向要求的提交。')
            return dict(head=start,tag=key,rev=tag['rev'])
        return self._push(r,prior)

    def _artifact(self,p,entry):
        sha=entry['sha']
        path=prefix(p)+'/artifacts'
        with self.v.db() as db:stored=one(db,'SELECT * FROM repository_assets WHERE project=? AND sha=?',p,sha)
        if stored and stored['verified']:return stored['artifact']
        if not stored:
            raw=self.v.get(sha)
            res=self._request('layer','POST',path,raw,kind='application/octet-stream',accept='*/*',timeout=200).ok()
            ref=urlsplit(res.headers.get('location','')).path
            check(ref.startswith(path+'/'),'仓库没有返回有效附件位置。')
            key=ident(ref.split('/')[-1])
            with self.v.db(True) as db:
                db.execute('INSERT INTO repository_assets(project,sha,artifact) VALUES(?,?,?)',(p,sha,key))
        else:key=stored['artifact']
        data=self._request('layer','GET',path+'/'+key,accept='*/*',timeout=180).ok().body
        check(len(data)==entry['bytes'] and digest(data)==sha,'原件上传后回读摘要不同，停止提交。')
        with self.v.db(True) as db:
            db.execute('UPDATE repository_assets SET verified=1 WHERE project=? AND sha=? AND artifact=?',(p,sha,key))
        return key
    def _native(self,r,graph):
        """The element service drops source metadata. Keep its head separate from the exact archive."""
        p=r['project'];branch_id='model-'+ident(r['branch'])
        with self.v.db() as db:
            previous=receipt(db,'revision',r['prev']).get('native') if r['prev'] else None
            expected=previous['head'] if previous else receipt(db,'project',p)['head']
        base='/projects/'+ident(p)+'/branches'
        if not previous or previous['branch']!=branch_id:
            self._resolve(base,branch_id,{'@id':branch_id,'@type':'Branch','name':'OpenSysML '+r['branch'],'head':{'@id':expected}})
        allowed=r['meta']['upstream']['final']['deleted'] if r['meta'].get('deleteConfirmed') else ()
        return sync_elements(self.engine,self.stack,p,branch_id,ident(expected),graph,
                             lambda:self._head(p,branch_id),approved=allowed)

    def _push(self,r,prior):
        p=r['project'];b=ident(r['branch']);url=prefix(p)+'/branches/'+b
        self.activity='核对提交起点'
        before=self._head(p,b)
        already=before!=prior
        if already:
            current=self.record(url)
            check(current and current['revision']==r['id'] and current['git']==r['git'],'共享分支已有其他提交，未覆盖仓库，请先核对。')
        items={}
        for i,(name,entry) in enumerate(r['files'].items()):
            self.activity=f'上传并核验原件 {i+1}/{len(r["files"])}'
            key=self._artifact(p,entry)
            items[name]=dict(entry,artifact=key)
        meta=meta_data(r,items)
        self.activity='OpenSysML 核对元素变更并同步'
        graph=self.engine.graph(self.v.raw(r,True))
        check(graph and len(graph)<256*1024**2,'模型图超出当前服务容量，仍保留本机版本。')
        native=self._native(r,graph)
        expected=None;length=len(graph)
        if not already:
            self.activity='OpenSysML 按基准归档模型和清单'
            check(self._head(p,b)==prior,'分支已推进，未写入这批改动。')
            expected=push_archive(self.engine,self.stack,p,b,prior,graph+line_for(r,meta))
        self.activity='核对分支、提交及原件清单'
        after=self._head(p,b)
        check(after!=prior and (expected is None or expected==after),'归档提交和分支不一致。')
        check(self.record(url)==meta,'仓库分支内容与本机版本不符，需检查。')
        frozen=prefix(p)+'/locks/Commit.'+after
        check(self.record(frozen)==meta,'仓库历史提交与本机清单不一致。')
        count=self._query(frozen,'SELECT (COUNT(*) AS ?total) WHERE { ?s ?p ?o }')
        facts=int(count[0]['total'])
        check(facts>2,'仓库仅收到清单，未收到工程模型。')
        check(self._head(p,native['branch'])==native['head'] and self._head(p,b)==after,'同步期间分支发生变化。')
        return dict(head=after,previous=prior,branch=b,status=None,adopted=already,native=native,
                    archive='OpenSysML · '+('回读确认' if expected is None else '提交和回读一致'),
                    graphBytes=length,triples=facts,manifest=fingerprint(meta),artifacts=len(items),
                    verified=['branch','commit','manifest','artifacts','graph','OpenSysML'])
    def _values(self,url,r):
        params=self.v.index(r)['parameters']
        if not params:return [],''
        selected=params[:350]
        data=self._query(url,'''PREFIX s: <https://www.omg.org/spec/SysML#>
PREFIX x: <urn:opensysml:sysml:>
SELECT ?key ?line ?literal ?original WHERE {
 ?a s:qualifiedName ?key ; x:sourceLine ?line ; s:value ?expression .
 ?expression x:sourceText ?original .
 OPTIONAL { ?expression s:value ?literal . FILTER(isLiteral(?literal)) }
} LIMIT 12000''')
        buckets={}
        for item in data:
            buckets.setdefault((item['key'],item['line']),[]).append(item)
        rows=[]
        for p in selected:
            hits=buckets.get((p['key'],str(p['line'])),[])
            value=matched=None
            method=''
            if len(hits)==1:
                rec=hits[0]
                value=rec.get('literal')
                if value is not None:method='literal'
                else:
                    m=re.fullmatch(r'\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(?:\[[^\[\]]+\])?\s*',rec['original'])
                    if m:value=m.group(1);method='expression'
                if value is not None:
                    try:matched=Decimal(value)==Decimal(str(p['value']))
                    except (ValueError,InvalidOperation):matched=None
            rows.append(dict(key=p['key'],line=p['line'],local=p['value'],value=value,method=method,matched=matched))
        note='按限定名和行号配对，优先读取字面值。带单位的量可从图内表达式原文提取数值。只核对数值，不执行单位换算。'
        if len(selected)<len(params) or len(data)==12000:note+='本次只抽查部分声明。'
        return rows,note
    def readback(self,p,rid,*,retrieve=False):
        with self.v.db() as db:
            r=revision(db,p,rid);proof=receipt(db,'revision',rid)
        url=prefix(p)+'/locks/Commit.'+ident(proof['head'])
        remote=self.record(url)
        check(remote and fingerprint(remote)==proof['manifest'] and remote['revision']==rid and remote['project']==p,'历史版本校验失败。')
        check({k:{z:v[z] for z in ('sha','bytes','model')} for k,v in remote['files'].items()}==r['files'],'原件清单不匹配。')
        current=self._head(p,r['branch'])
        result=dict(commit=proof['head'],current=current,git=remote['git'],manifest=proof['manifest'],stamp=stamp(),files=len(remote['files']),triples=proof['triples'])
        if not retrieve:
            result['parameters'],result['parameterNote']=self._values(url,r)
            return result
        restored={}
        for name,entry in remote['files'].items():
            safe_name(name)
            reply=self._request('layer','GET',prefix(p)+'/artifacts/'+ident(entry['artifact']),accept='*/*',timeout=180).ok()
            check(len(reply.body)==entry['bytes'] and digest(reply.body)==entry['sha'],'历史原件内容与版本不符。')
            restored[name]=reply.body
        safe_set(restored)
        return restored

