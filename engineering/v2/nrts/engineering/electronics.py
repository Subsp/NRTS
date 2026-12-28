"""Private local reader for the separately published Rainlily rule-check workbench."""
from __future__ import annotations
import hashlib,json,os,threading
from pathlib import Path
from .vault import demand,revision

SCOPE='rainlily-drc'
VIEW='统一规则工作台.html'
INVENTORY='suite/data/native/inventory.json'
VIEW_SHA='463c4a51237f61f770ef2716be82be3e4f3abf1d52114e1a2d25ae9eb81687cb'
LIST_SHA='9c2cc8a1f4b4ac249aed23bea63fc2cead302f342ab4951ce545758ec9c45dac'
PATHS=frozenset(('测试报告.md','表格/规则与选择器.csv','study/evidence/intent/RoutingIntent.sysml','study/interface/submission.json',
 'suite/data/roundtrip/proposed.sysml','suite/raw/logic/edges.txt','suite/raw/logic/workbench.sv','suite/raw/spice/rain.cir',
 'suite/data/physical/probes.json','suite/data/manager/attachment.json','suite/data/manager/attachment.schema.json','suite/data/manager/context.schema.json'))
def permitted(path):
    return path in PATHS or path.startswith('suite/models/') and path.endswith('.sysml') or (
        path.startswith(('suite/results/','suite/plans/')) and path.endswith('.json'))
POLICY={'X-Frame-Options':'SAMEORIGIN','Content-Security-Policy':
        "sandbox allow-scripts allow-downloads; default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data: blob:; connect-src 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'; form-action 'none'"}
# Keep the original viewer, including calculation controls, its own navigation and downloads.
# The host handles evidence links, without granting the opaque origin a session or filesystem.
SELECTOR=b"""
{
 const args=new URLSearchParams(location.hash.split('?')[1]||'');
 const index=Number(args.get('archive'));
 if(Number.isInteger(index)&&index>0&&index<=D.projects.length){
   const archive=D.projects[index-1];
   if(archive.n===index)Object.assign(sel,{pack:index,project:index,doc:archive.docs[0],row:0,page:0,mode:0,search:'',filter:''});
 }
}
"""
BRIDGE=b"""
<script>
(()=>{
  const send=body=>parent.postMessage({nrtsRules:true,...body},location.origin);
  const sync=()=>{
    const page=location.hash.slice(1).split('?')[0]||'board';
    const project=page==='native'?Number(sel.pack):page==='inventory'?Number(sel.project):
       page==='width'?12:['board','digital','analog','mixed','summary','route','inspect','review'].includes(page)?17:0;
    const row=D.projects[project-1];
    send({page,archive:project,title:row?nameOnly(row.name):'',sha:row?row.sha:''});
  };
  new MutationObserver(sync).observe(document.getElementById('doc'),{childList:true});
  addEventListener('hashchange',sync);
  addEventListener('click',e=>{
    const el=e.target.closest('a[href]');
    if(!el)return;
    const href=el.getAttribute('href');
    if(!href||href.startsWith('#')||href.startsWith('blob:'))return;
    e.preventDefault();e.stopPropagation();
    send({receipt:href});
  },true);
  sync();
})();
</script>
"""
def checked(root,file,sha):
    path=(root/file).resolve()
    demand(path.is_relative_to(root) and path.is_file(),'本机未安装此规则工作台或所选附件。')
    data=path.read_bytes()
    demand(hashlib.sha256(data).hexdigest()==sha,'电子设计工作台文件与已核对版本不符。请检查本机安装包。')
    return data
class Electronics:
    def __init__(self,desk):
        self.d=desk
        self.lock=threading.RLock()
        self.root=Path(os.getenv('NRTS_DRC_HOME') or desk.tools.parent/'electronics').resolve()
        self.assets=None
    def info(self,a,pid=None,rid=None):
        self.d.require(a,'read',SCOPE)
        try:
            with self.lock:
                if self.assets is None:
                    files=json.loads(checked(self.root,'SHA256SUMS.json',LIST_SHA))['files']
                    self.inventory=json.loads(checked(self.root,INVENTORY,files[INVENTORY]['sha256']))
                    self.assets={k:v['sha256'] for k,v in files.items() if permitted(k)}
                checked(self.root,VIEW,VIEW_SHA)
        except OSError:raise ValueError('未找到已安装的规则检查工作台，请核对本机路径。') from None
        link=self.binding(a,pid,rid) if pid and rid else dict(status='unbound')
        self.d.require(a,'read',SCOPE)
        return {'digest':VIEW_SHA,'scope':SCOPE,'count':len(self.inventory),'binding':link,
                'download':self.d.access.allowed(a,'export',SCOPE)}
    def binding(self,a,pid,rid):
        """Only match verified archive bytes. A parent snapshot is always marked reference-only."""
        self.d.require(a,'read',pid)
        known={item['sha256']:item for item in self.inventory}
        with self.d.v.db() as db:
            r=revision(db,pid,rid)
            names=[n for n in r['files'] if n.casefold().endswith('.epro2')]
            if not names:return dict(status='unbound')
            if len(names)>1:return dict(status='multiple')
            name=names[0];now=r['files'][name]['sha']
            self.d.v.get(now)
            # Never infer a match from a filename, board count, signal name or user-selected page.
            for _ in range(250):
                sha=r['files'].get(name,{}).get('sha')
                if sha in known:
                    source=known[sha]
                    if sha!=now:self.d.v.get(sha)
                    self.d.require(a,'read',pid)
                    return dict(status='exact' if sha==now else 'ancestor',file=name,sha=now,archiveSha=sha,
                                number=source['sample'],archive=source['name'],origin=r['number'])
                if not r['prev'] or sha is None:break
                r=revision(db,pid,r['prev'])
            return dict(status='different',file=name,sha=now)
    def view(self,a):
        self.d.require(a,'read',SCOPE)
        raw=checked(self.root,VIEW,VIEW_SHA)
        marker=b'render().catch('
        demand(raw.count(marker)==1,'规则页入口与已核对版本不符。')
        raw=raw.replace(marker,SELECTOR+marker)
        # Overlay the local design system only on the verified rendering, never on archived bytes.
        css=Path(__file__).with_name('web').joinpath('system.css').read_bytes()
        raw=raw.replace(b'</style>',b'\n'+css+b'</style>',1)
        if not self.d.access.allowed(a,'export',SCOPE):
            raw=raw.replace(b'</head>',b'<style>#export{display:none!important}</style></head>') if b'</head>' in raw else raw.replace(b'</style>',b'#export{display:none!important}</style>',1)
        self.d.require(a,'read',SCOPE)
        return raw.replace(b'</body>',BRIDGE+b'</body>') if b'</body>' in raw else raw+BRIDGE
    def read(self,a,path):
        self.d.require(a,'read',SCOPE)
        if self.assets is None:self.info(a)
        demand(type(path)==str and path in self.assets,'只能打开当前规则工作台关联的只读附件。')
        content=checked(self.root,path,self.assets[path])
        self.d.require(a,'read',SCOPE)
        return dict(name=path,sha=self.assets[path],bom=content.startswith(b'\xef\xbb\xbf'),text=content.decode('utf-8-sig'))

