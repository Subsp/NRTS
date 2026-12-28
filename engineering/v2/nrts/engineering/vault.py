"""Authoritative local records and Git materialization. No working tree and no git remotes."""
from __future__ import annotations
import contextlib,datetime as dt,hashlib,json,os,re,secrets,sqlite3,threading,time,unicodedata,uuid,zlib
from pathlib import Path,PurePosixPath
from types import SimpleNamespace
from ..versions import LocalRepository
from ..kernel import packed,digest,Problem

def guid():return str(uuid.uuid4())
def stamp():return dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds')
def fingerprint(value):return digest(packed(value).encode())
def demand(test,msg):
    if not test:raise ValueError(msg)
def title(s,maxlen=80):
    demand(isinstance(s,str),'请输入名称或说明。')
    s=unicodedata.normalize('NFC',s.strip())
    demand(0<len(s)<=maxlen and not re.search(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]',s),'名称或说明为空、过长或含有控制字符。')
    return s
def safe_name(name):
    s=title(name,226)
    demand(s==name and not re.search(r'[\\:*?"<>|]',s),'文件路径包含无效字符。')
    parts=s.split('/')
    demand(len(parts)<=14 and all(p and p==p.strip() and not p.startswith(('.', '-', '@')) and not p.endswith(('.',' ')) and
         not re.fullmatch(r'(?i:con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])',p.split('.')[0]) and len(p)<=120 for p in parts),'仅允许普通相对路径和文件名。')
    return s
def is_model(k):return k.lower().endswith(('.sysml','.kerml'))
def models(raw):return {k:v for k,v in raw.items() if is_model(k)}
def safe_set(files,need_model=True):
    demand(type(files)==dict and 0<len(files)<=250,'每批需要 1 至 250 份文件。')
    seen=set()
    for name,val in files.items():
        safe_name(name)
        key=name.casefold()
        demand(key not in seen,'文件名冲突。')
        seen.add(key)
        demand(type(val)==bytes and len(val)<=96*1024**2,'单份文件不能大于 96 MiB。')
        if is_model(name):
            demand(val and b'\0' not in val,'模型为空或不是 UTF-8 文本。')
            try:val.decode('utf-8-sig')
            except UnicodeError:raise ValueError('系统模型必须使用 UTF-8 编码。')
    demand(not any('/'.join(k.split('/')[:i]) in seen for k in seen for i in range(1,len(k.split('/')))),'文件和目录不能同名。')
    demand(sum(map(len,files.values()))<=128*1024**2,'工程内容超过 128 MiB。请按子系统分别导入。')
    if need_model:demand(any(is_model(k) for k in files),'请选择至少一份系统模型。')
def manifest(raw):return {k:{'sha':digest(b),'bytes':len(b),'model':is_model(k)} for k,b in sorted(raw.items())}
def one(db,sql,*args):
    row=db.execute(sql,args).fetchone()
    return dict(row) if row else None
def rows(db,sql,*args):return [dict(r) for r in db.execute(sql,args)]
def decode(row,*fields):
    if row:
        for k in fields:
            if k in row:row[k]=json.loads(row[k])
    return row
def project(db,pid):
    r=one(db,'SELECT * FROM projects WHERE id=?',pid)
    demand(r,'找不到工程。')
    return decode(r,'constraints')
def branch(db,pid,bid):
    r=one(db,'SELECT * FROM branches WHERE id=? AND project=?',bid,pid)
    demand(r,'找不到指定分支。')
    return r
def revision(db,pid,rid):
    r=one(db,'SELECT * FROM revisions WHERE id=? AND project=?',rid,pid)
    demand(r,'版本与工程不匹配。')
    return decode(r,'files','summary','delta','meta')
def _parents(db,pid):
    return {r[0]:r[1:] for r in db.execute('SELECT id,prev,other FROM revisions WHERE project=?',(pid,))}
def _ancestors(parents,rid):
    result=set();stack=[rid]
    while stack:
        x=stack.pop()
        if x and x in parents and x not in result:
            result.add(x);stack.extend(parents[x])
    return result
def ancestry(db,pid,rid):
    return _ancestors(_parents(db,pid),rid)
def common(db,pid,a,b):
    parents=_parents(db,pid)
    both=_ancestors(parents,a)&_ancestors(parents,b)
    demand(both,'没有共同基线。')
    # Criss-cross histories may have several incomparable best ancestors.
    # Picking the largest display number silently biases conflict resolution.
    bases=both-{parent for child in both for parent in parents[child]}
    demand(len(bases)==1,'交叉合稿产生多个共同起点，无法安全自动选定基线。请从当前目标版本新建方案，逐项迁移需要的改动。')
    return next(iter(bases))
def audit(db,pid,who,action,detail,*,bid='',rid=''):
    now=stamp()
    row=one(db,'SELECT seal FROM events WHERE project=? ORDER BY seq DESC LIMIT 1',pid)
    prev=row['seal'] if row else ''
    v=[pid,who,action,bid,rid,now,packed(detail),prev]
    db.execute('INSERT INTO events(project,actor,action,branch,rev,stamp,detail,prior,seal) VALUES(?,?,?,?,?,?,?,?,?)',(*v,fingerprint(v)))
def schedule(db,pid,action,obj):
    db.execute('INSERT INTO jobs(project,action,object,stamp) VALUES(?,?,?,?)',(pid,action,obj,stamp()))
def fresh(db,pid,bid,head):
    b=branch(db,pid,bid)
    demand(b['head']==head,'版本已更新，请刷新后重新比较。旧内容没有覆盖他人的工作。')
    demand(b['state']=='open','该分支已经合入或封存，请从需要的版本新建分支。')
    return b

DDL="""
CREATE TABLE IF NOT EXISTS projects(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, owner TEXT NOT NULL, main TEXT NOT NULL,
 created TEXT NOT NULL, constraints TEXT NOT NULL, shared INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS branches(
 id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),name TEXT NOT NULL,
 fork TEXT NOT NULL,head TEXT NOT NULL,owner TEXT NOT NULL,created TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'open',
 UNIQUE(project,name));
CREATE TABLE IF NOT EXISTS revisions(
 id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),branch TEXT NOT NULL REFERENCES branches(id),
 number INTEGER NOT NULL,prev TEXT NOT NULL,other TEXT NOT NULL,action TEXT NOT NULL,comment TEXT NOT NULL,
 actor TEXT NOT NULL,stamp TEXT NOT NULL,git TEXT NOT NULL,files TEXT NOT NULL,summary TEXT NOT NULL,
 delta TEXT NOT NULL,meta TEXT NOT NULL,idx TEXT NOT NULL,UNIQUE(project,number));
CREATE TABLE IF NOT EXISTS tags(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),
 name TEXT NOT NULL,rev TEXT NOT NULL REFERENCES revisions(id),actor TEXT NOT NULL,stamp TEXT NOT NULL, UNIQUE(project,name));
CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),
 branch TEXT NOT NULL,src TEXT NOT NULL,dest TEXT NOT NULL,base TEXT NOT NULL,author TEXT NOT NULL,
 title TEXT NOT NULL,stamp TEXT NOT NULL,plan TEXT NOT NULL,signature TEXT NOT NULL,state TEXT NOT NULL,
 reviewer TEXT NOT NULL DEFAULT '',reason TEXT NOT NULL DEFAULT '',resolved TEXT NOT NULL DEFAULT '',result TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS pending_branch ON reviews(project,branch) WHERE state='pending';
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,project TEXT NOT NULL,
 actor TEXT NOT NULL,action TEXT NOT NULL,branch TEXT NOT NULL,rev TEXT NOT NULL,stamp TEXT NOT NULL,
 detail TEXT NOT NULL,prior TEXT NOT NULL,seal TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS eventproject ON events(project,seq);
CREATE TABLE IF NOT EXISTS jobs(seq INTEGER PRIMARY KEY AUTOINCREMENT,project TEXT NOT NULL REFERENCES projects(id),
 action TEXT NOT NULL,object TEXT NOT NULL,stamp TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'queued',tries INTEGER NOT NULL DEFAULT 0,
 message TEXT NOT NULL DEFAULT '',receipt TEXT NOT NULL DEFAULT '{}',finished TEXT NOT NULL DEFAULT '',UNIQUE(action,object));
CREATE TABLE IF NOT EXISTS repository_assets(project TEXT NOT NULL,sha TEXT NOT NULL,artifact TEXT NOT NULL,
 verified INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(project,sha));
CREATE TABLE IF NOT EXISTS local_blobs(project TEXT NOT NULL,sha TEXT NOT NULL,git TEXT NOT NULL,PRIMARY KEY(project,sha));
CREATE TABLE IF NOT EXISTS evidence(project TEXT NOT NULL,rev TEXT NOT NULL,source TEXT NOT NULL,subject TEXT NOT NULL,
 author TEXT NOT NULL,note TEXT NOT NULL,stamp TEXT NOT NULL,PRIMARY KEY(project,rev,source,subject));
"""

class History(LocalRepository):
    directory='history.git'
    ref='refs/heads/main'
    def __init__(self,base,project):
        self.pid=project
        d=base/project
        d.mkdir(parents=True,exist_ok=True)
        super().__init__(SimpleNamespace(read_only=False,roots=None,frozen=(),path=d))
    def ident(self,*args,data=None):
        x=self.git(*args,data=data).decode().strip()
        demand(re.fullmatch(r'[0-9a-f]{40,64}',x),'Git 未生成有效对象。')
        return x
    def blob(self,data):return self.ident('hash-object','-w','--stdin',data=data)
    def tree(self,t):
        content=[]
        for name,v in sorted(t.items()):
            kind,sha=('040000 tree',self.tree(v)) if isinstance(v,dict) else ('100644 blob',v)
            content.append(f'{kind} {sha}\t{name}\0'.encode())
        return self.ident('mktree','-z',data=b''.join(content))
    def make(self,db,raw,meta,parents):
        tree={'index.json':self.blob(packed(meta).encode()),'model':{}}
        for k,value in sorted(models(raw).items()):
            sha=meta['files'][k]['sha']
            cached=one(db,'SELECT git FROM local_blobs WHERE project=? AND sha=?',self.pid,sha)
            if cached:oid=cached['git']
            else:
                oid=self.blob(value)
                db.execute('INSERT INTO local_blobs VALUES(?,?,?)',(self.pid,sha,oid))
            nodes=tree['model'];parts=k.split('/')
            for part in parts[:-1]:nodes=nodes.setdefault(part,{})
            nodes[parts[-1]]=oid
        opts=[]
        for p in dict.fromkeys(x for x in parents if x):opts.extend(['-p',p])
        return self.ident('commit-tree',self.tree(tree),*opts,data=f"{meta['actor']} · {meta['comment']}\n".encode())
    def refname(self,bid,main,tag=False):
        if tag:return 'refs/tags/'+bid
        return 'refs/heads/'+('main' if bid==main else bid)
    def materialize(self,bid,main,commit,tag=False):
        name=self.refname(bid,main,tag)
        self.git('update-ref',name,commit)
        demand(self.ident('rev-parse','--verify',name)==commit,'本机 Git 引用未核对。')

class Vault:
    def __init__(self,root:Path):
        self.root=root.resolve()
        self.root.mkdir(exist_ok=True,parents=True)
        self.lock=threading.RLock()
        self._git={}
        self.ref_error=''
        with self.db() as db:
            db.executescript(DDL)
            db.execute("UPDATE jobs SET state='queued',message='重启后对账' WHERE state='running'")
        self.repair()
    @contextlib.contextmanager
    def db(self,write=False):
        with contextlib.ExitStack() as end:
            if write:end.enter_context(self.lock)
            db=sqlite3.connect(self.root/'engineering.sqlite3',timeout=45,isolation_level=None)
            end.callback(db.close)
            db.row_factory=sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA busy_timeout=45000')
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('PRAGMA synchronous=FULL')
            if write:db.execute('BEGIN IMMEDIATE')
            try:
                yield db
                if write:db.commit()
            except BaseException:
                if write:db.rollback()
                raise
    def history(self,pid):
        if pid not in self._git:
            demand(str(uuid.UUID(pid))==pid,'项目标识不合法。')
            self._git[pid]=History(self.root/'git',pid)
        return self._git[pid]
    def repair(self,only=None):
        # The database is authoritative after a crash between durable insert and ref publication.
        with self.lock,self.db() as db:
            try:
                for p in rows(db,'SELECT id, main FROM projects'):
                    if only and p['id']!=only:continue
                    pid=p['id'];hist=self.history(pid)
                    for b in rows(db,'SELECT b.id,r.git FROM branches b JOIN revisions r ON r.id=b.head WHERE b.project=?',pid):
                        hist.materialize(b['id'],p['main'],b['git'])
                    for t in rows(db,'SELECT t.id,r.git FROM tags t JOIN revisions r ON r.id=t.rev WHERE t.project=?',pid):
                        hist.materialize(t['id'],p['main'],t['git'],True)
                self.ref_error=''
            except (Problem,OSError,ValueError):
                self.ref_error='本机 Git 引用尚未核对，数据已记入工程库。请先检查本机 Git。'
    def put(self,data,category='blobs'):
        sha=digest(data)
        folder=self.root/category/sha[:2]
        folder.mkdir(exist_ok=True,parents=True)
        path=folder/sha
        if path.exists():
            demand(digest(path.read_bytes())==sha,'本地快照校验失败，已阻止覆盖。')
        else:
            tmp=folder/(sha+'.'+secrets.token_hex(7)+'.tmp')
            with tmp.open('xb') as f:
                f.write(data);f.flush();os.fsync(f.fileno())
            os.replace(tmp,path)
        return sha
    def get(self,sha,category='blobs'):
        demand(re.fullmatch('[0-9a-f]{64}',sha),'无效快照。')
        try:data=(self.root/category/sha[:2]/sha).read_bytes()
        except FileNotFoundError:raise ValueError('缺少本机文件快照，请从受信备份恢复。')
        demand(digest(data)==sha,'工程快照摘要不一致，已停止读取。')
        return data
    def raw(self,rev,only_models=False):
        return {k:self.get(v['sha']) for k,v in rev['files'].items() if not only_models or is_model(k)}
    def index(self,rev):
        return json.loads(zlib.decompress(self.get(rev['idx'],'indexes')))
    def append(self,db,proj,b,raw,index,summary,delta,action,comment,actor,meta,other=''):
        pid=proj['id'];bid=b['id'];rid=guid()
        safe_set(raw)
        prev=b['head']
        prevgit=revision(db,pid,prev)['git'] if prev else ''
        othergit=revision(db,pid,other)['git'] if other else ''
        seq=1+db.execute('SELECT COALESCE(MAX(number),0) FROM revisions WHERE project=?',(pid,)).fetchone()[0]
        files=manifest(raw)
        for v in raw.values():self.put(v)
        idx=self.put(zlib.compress(packed(index).encode(),5),'indexes')
        now=stamp()
        data=dict(project=pid,branch=bid,rev=rid,number=seq,prev=prev,other=other,action=action,
                  actor=actor,comment=comment,stamp=now,files=files,summary=summary,delta=delta,meta=meta,idx=idx)
        git=self.history(pid).make(db,raw,data,[prevgit,othergit])
        db.execute('INSERT INTO revisions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                 (rid,pid,bid,seq,prev,other,action,comment,actor,now,git,packed(files),packed(summary),packed(delta),packed(meta),idx))
        result=db.execute('UPDATE branches SET head=? WHERE id=? AND project=? AND head=?',(rid,bid,pid,prev))
        demand(result.rowcount==1,'版本已改变，请重新比较。')
        audit(db,pid,actor,action,dict(number=seq,git=git,comment=comment,files=fingerprint(files),summary=fingerprint(summary)),bid=bid,rid=rid)
        if proj['shared']:schedule(db,pid,'revision',rid)
        return revision(db,pid,rid)

