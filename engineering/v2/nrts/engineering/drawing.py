"""Version-bound adapter for the upstream OpenSysML diagram webview and language server."""
from __future__ import annotations
import json,math,secrets,threading,re
from collections import OrderedDict
from pathlib import Path
from urllib.parse import unquote,urlsplit
from .language import LanguageService
from .engine_io import documents
from .model import board_pair
from .board import inspect_board
from .vault import demand,models,revision

SUPPORTED={'#interconnection','#tree','#mixed','#table','#action','#state','#case','#sequence','#matrix'}
class Panel:
    def __init__(self,desk):
        self.d=desk
        self.cache=OrderedDict()
        self.gate=threading.RLock()
        self.limit=threading.BoundedSemaphore(2)
    def service(self,raw):
        return LanguageService(self.d.tools,self.d.root/'diagram-temp',models(raw))
    def open(self,actor,pid,rid,x):
        self.d.require(actor,'read',pid)
        with self.d.v.db() as db:
            r=revision(db,pid,rid)
        raw=self.d.v.raw(r)
        names=sorted(models(raw),key=lambda n:(not n.lower().endswith('.sysml'),n))
        name=x.get('file') or names[0]
        view=x.get('view') or '#interconnection'
        depth=x.get('depth',0)
        demand(type(name)==str and name in names and type(view)==str and len(view)<=1200,'请从当前版本选择模型和视图。')
        demand(type(depth)==int and 0<=depth<=32,'图形展开深度不正确。')
        key=(pid,rid,name,view,depth)
        with self.gate:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
        with self.limit,self.service(raw) as s:
            choices=s.request(name,'views')
            declared=[k for k in choices.get('views',[]) if k.get('supported')]
            demand(view in SUPPORTED or view in {row['name'] for row in declared},'所选视图不属于此模型。')
            args=dict(view=view)
            if depth:args['depth']=depth
            result=s.request(name,'render',**args)
            # The original graph is retained in memory without the redundant textual artifact.
            result['artifact']=''
            result['nodes']=result.get('nodes') or []
            result['edges']=result.get('edges') or []
            result['notices']=result.get('notices') or []
            for ob in result['nodes']:
                for k in ['name','type','detail']:ob.setdefault(k,'')
            for ob in result['edges']:ob.setdefault('label','')
            clean_locations(result,s)
            choices={'pseudoViews':[v for v in choices.get('pseudoViews',[]) if v in SUPPORTED],'views':declared}
            pair=board_pair(raw)
            bound=bool(pair and name==pair[1])
            # For a paired archive, join by the version's checked declaration line, never by
            # a similar-looking net or component name. Unmatched relations remain unlabelled.
            if bound and view=='#interconnection':
                wiring=inspect_board(raw[pair[0]],raw[name])
                lines={t['line']:t for t in wiring['traces']}
                demand(len(lines)==len(wiring['traces']),'检测到重复接线行号，已停止自动关联。')
                for edge in result['edges']:
                    origin=edge.get('origin') or {}
                    ln=origin.get('range',{}).get('start',{}).get('line',-1)+1
                    if origin.get('file')==name and ln in lines and edge.get('kind')=='connection':
                        edge['trace']=lines[ln]
            answer={'files':names,'file':name,'view':view,'depth':depth,'views':choices,'graph':result,
                    'bound':bound,'stamp':secrets.token_urlsafe(21),'rev':rid,'project':pid}
        self.d.require(actor,'read',pid)
        with self.gate:
            if key in self.cache:return self.cache[key]
            self.cache[key]=answer
            while len(self.cache)>16 or len(self.cache)>1 and sum(len(v['graph']['nodes'])+len(v['graph']['edges']) for v in self.cache.values())>44000:
                self.cache.popitem(last=False)
        return answer
    def preference_key(self,a,doc):
        return json.dumps([a['user'],doc['project'],doc['rev'],doc['file'],doc['view'],doc['depth'],'1.1'],ensure_ascii=False)
    def layout_state(self,db,key):
        row=db.execute('SELECT value FROM panel_layouts WHERE k=?',(key,)).fetchone()
        return json.loads(row[0]) if row else dict(nodes={},edges={},seq=0)
    def present(self,a,pid,rid,x):
        doc=self.open(a,pid,rid,x)
        with self.d.v.db(True) as db:
            db.execute('CREATE TABLE IF NOT EXISTS panel_layouts(k TEXT PRIMARY KEY,value TEXT NOT NULL)')
            view=self.layout_state(db,self.preference_key(a,doc))
        self.d.require(a,'read',pid)
        return dict(doc,placement=view)
    def arrange(self,a,pid,rid,x):
        """Personal view state only. The immutable project index and version bytes never change here."""
        self.d.require(a,'read',pid)
        doc=self.lookup(pid,rid,x);graph=doc['graph']
        key=self.preference_key(a,doc)
        nodes=x.get('nodes',[]);edges=x.get('edges',[])
        demand(type(nodes)==type(edges)==list and len(nodes)<=len(graph['nodes']) and len(edges)<=len(graph['edges']),'所选图元不属于此视图。')
        ids={t['id'] for t in graph['nodes']}
        positions={}
        links={}
        for entry in nodes:
            i=entry['id'];box=entry['layout']
            demand(i in ids and i not in positions and type(box)==dict,'所选图元不属于此视图。')
            geom={k:number(box[k]) for k in ('x','y')}
            if 'width' in box or 'height' in box:
                geom.update(width=number(box['width']),height=number(box['height']))
                demand(0<geom['width']<=100000 and 0<geom['height']<=100000,'图元尺寸超出范围。')
            positions[i]=geom
        for entry in edges:
            i=entry['index'];points=entry.get('route') or []
            demand(type(i)==int and 0<=i<len(graph['edges']) and str(i) not in links and type(points)==list and len(points)<=200,'所选连线或折点不正确。')
            links[str(i)]=[dict(x=number(pt['x']),y=number(pt['y'])) for pt in points]
        self.d.require(a,'read',pid)
        with self.d.v.db(True) as db:
            db.execute('CREATE TABLE IF NOT EXISTS panel_layouts(k TEXT PRIMARY KEY,value TEXT NOT NULL)')
            state=self.layout_state(db,key)
            demand(type(x.get('seq'))==int and x['seq']==state['seq'],'另一窗口修改了个人布局，请刷新后再操作。')
            if x.get('reset') is True:
                state.update(nodes={},edges={})
            else:
                state['nodes'].update(positions);state['edges'].update(links)
            state['seq']+=1
            value=json.dumps(state,separators=(',',':'),allow_nan=False)
            demand(len(value)<=4_000_000,'当前视图布局过大，请重置个人布局。')
            db.execute('INSERT OR REPLACE INTO panel_layouts(k,value) VALUES (?,?)',(key,value))
        return state
    def lookup(self,pid,rid,options):
        with self.gate:
            for key,doc in self.cache.items():
                if (pid,rid)==key[:2] and doc['stamp']==options.get('stamp'):
                    self.cache.move_to_end(key)
                    return doc
        raise ValueError('拓扑已换版或过期，请刷新图面后再操作。')
    def related(self,actor,pid,rid,options):
        self.d.require(actor,'read',pid)
        doc=self.lookup(pid,rid,options)
        with self.d.v.db() as db:raw=self.d.v.raw(revision(db,pid,rid))
        target=lookup_node(doc['graph'],options.get('id'),False)['fqn']
        with self.limit,self.service(raw) as s:
            result=s.request(doc['file'],'relatedElements',element=target)
            clean_locations(result,s)
        self.d.require(actor,'read',pid)
        return result
    def change(self,actor,pid,rid,raw,options):
        doc=self.lookup(pid,rid,options)
        name=doc['file']
        demand(not doc['bound'],'模型与电路原件配对，接线修改请使用板级接线预演。')
        vals=options.get('operations')
        demand(type(vals)==list and 1<=len(vals)<=400,'请选择具体图元。一次可预演 400 项图形编辑。')
        graph=doc['graph']
        ops=[];areas=set()
        for val in vals:
            op,targets=operation(graph,val,name)
            ops.append(op)
            areas.update(targets)
        # For edits that re-write arbitrary referrers across documents require full source rights.
        areas=['*'] if '*' in areas or not areas else sorted(areas)
        self.d.require(actor,'edit',pid,areas)
        current=models(raw)
        with self.limit,self.service(raw) as s:
            reply=s.request(name,'applyModelEdit',version=graph['version'],operations=ops)
            if reply.get('stale'):raise ValueError('模型发生了变化，请刷新图面。')
            if reply.get('refused'):
                refusal=reply['refused'][0]
                raise ValueError('图形服务拒绝修改。'+refusal.get('message',refusal.get('failure','请检查图元与类型。'))[:300])
            changes=reply.get('edit',{}).get('documentChanges',[])
            demand(changes and len(changes)<=len(current),'没有产生可用的源文件修改。')
            output=apply_workspace_edits(s,current,changes)
        pair=board_pair(raw)
        demand(not pair or pair[1] not in output,'不能绕过电路原件修改已配对模型。')
        if areas!=['*']:demand(set(output)=={name},'跨文件的源代码变动需整工程授权。')
        return output,areas,dict(file=name,view=doc['view'],operations=ops)
    def neighborhood(self,actor,pid,rid,index,key):
        """Return a bounded readout of the same interconnection graph used in the viewer."""
        self.d.require(actor,'export',pid)
        demand(isinstance(key,str) and 1<=len(key)<=640,'需要完整的对象限定名。')
        hits=[o for o in index['objects'] if o.get('key')==key and not o.get('ambiguous')]
        demand(len(hits)==1,'请先定位唯一对象，再查询连接。')
        doc=self.open(actor,pid,rid,{'file':hits[0]['file'],'view':'#interconnection'})
        graph=doc['graph']
        by={n['id']:n for n in graph['nodes']}
        match=[n for n in by.values() if n.get('fqn','').replace("'","")==key.replace("'","") and n.get('origin',{}).get('file')==doc['file']]
        demand(len(match)==1,'此对象没有唯一的互连图位置。')
        target=match[0]['id']
        def within(ident):
            seen=set()
            while ident in by and ident not in seen:
                if ident==target:return True
                seen.add(ident);ident=by[ident].get('parent')
            return False
        def endpoint(ident):
            n=by.get(ident,{})
            return (n.get('fqn') or n.get('name') or '')[:450]
        total=0;connections=[];used=0
        for edge in graph['edges']:
            if not any(within(edge.get(side)) for side in ('from','to')):continue
            total+=1
            origin=edge.get('origin') or {}
            entry=dict(name=(edge.get('fqn') or edge.get('label',''))[:300],kind=edge.get('kind'),
                       source=endpoint(edge['from']),target=endpoint(edge['to']),file=origin.get('file',''),
                       line=origin.get('range',{}).get('start',{}).get('line',-1)+1)
            if 'trace' in edge:entry['net']=edge['trace']['net'][:240]
            used+=len(json.dumps(entry,ensure_ascii=False).encode())
            if used<=9000 and len(connections)<24:connections.append(entry)
        self.d.require(actor,'export',pid)
        return dict(key=key,file=doc['file'],view=doc['view'],connections=connections,total=total,
                    partial=total!=len(connections),members=sum(n.get('parent')==target for n in by.values()))
def file_for_uri(service,uri):
    if not isinstance(uri,str):return None
    parsed=urlsplit(uri)
    if parsed.scheme!='file' or parsed.netloc or parsed.query or parsed.fragment:return None
    part=unquote(parsed.path)
    if re.match('^/[A-Za-z]:',part):part=part[1:]
    path=Path(part)
    if not path.is_absolute() or '..' in path.parts:return None
    return next((k for k in service.uris if path==service.loc/k),None)
def clean_locations(value,service):
    if isinstance(value,dict):
        for k in list(value):
            if k=='uri' and isinstance(value[k],str):
                name=file_for_uri(service,value[k])
                value['file']=name or ''
                value[k]='nrts:/'+name if name else 'library:/'
            else:clean_locations(value[k],service)
    elif type(value)==list:
        for item in value:clean_locations(item,service)
def apply_workspace_edits(service,raw,changes):
    docs,_=documents(raw)
    edited={}
    for record in changes:
        td=record.get('textDocument',{})
        name=file_for_uri(service,td.get('uri'))
        demand(name in raw and name not in edited and td.get('version')==1 and not record.get('kind'),'图形服务要求修改不在当前版本中的文件。')
        before=service.texts[name]
        starts=[0]+[m.end() for m in re.finditer('\n',before)]
        def offset(pos):
            ln=pos['line'];units=pos['character']
            demand(0<=ln<len(starts) and 0<=units<=2*len(before),'源文件位置超出范围。')
            line=before[starts[ln]:starts[ln+1] if ln+1<len(starts) else len(before)].rstrip('\r\n')
            b=line.encode('utf-16-le')
            demand(2*units<=len(b),'图形编辑的字符位置无效。')
            return starts[ln]+len(b[:2*units].decode('utf-16-le'))
        edits=[]
        for i,entry in enumerate(record.get('edits',[])):
            rg=entry['range']
            added=entry['newText']
            if '\r\n' in before and '\n' not in before.replace('\r\n',''):
                added=added.replace('\r\n','\n').replace('\n','\r\n')
            edits.append((offset(rg['start']),offset(rg['end']),i,added))
        end=len(before)
        pieces=[]
        for a,b,i,added in sorted(edits,reverse=True):
            demand(0<=a<=b<=end,'图形服务返回了重叠的源文件修改。')
            pieces.extend((before[b:end],added));end=a
        pieces.append(before[:end])
        value=''.join(reversed(pieces))
        edited[name]=docs[name].encode(value.encode('utf-8'))
    demand(any(edited[n]!=raw[n] for n in edited),'没有产生源文件差异。')
    return edited
def lookup_node(g,ident,editable=True):
    n=next((x for x in g['nodes'] if x['id']==ident),None)
    demand(n and n.get('fqn'),'请选择可定位的模型对象。')
    if editable:demand(n.get('declaredHere') and n.get('origin',{}).get('file'),'此对象在库或其他模型中声明，请打开定义文件修改。')
    return n
def namesegments(name):
    return re.findall(r"'(?:\\.|[^'\\])*'|[^:']+",name)
def endpoint(n,owner):
    chain=n.get('owners') or []
    path=[n['fqn'].split('::')[-1]]
    for step in chain:
        if step['fqn']==owner:return ''.join(reversed(path))
        path.extend(['.' if step['feature'] else '::',namesegments(step['fqn'])[-1]])
    raise ValueError('两个端点没有共同的声明域。')
def ident(name):
    demand(type(name)==str and 1<=len(name)<=96 and name.isidentifier(),'名称请使用字母、汉字、数字或下划线，且不能以数字开头。')
    return name
def number(a):
    demand(type(a) in (int,float) and math.isfinite(a) and abs(a)<1e7,'坐标无效。')
    return round(a,3)
def operation(g,v,name):
    demand(isinstance(v,dict),'图形操作格式错误。')
    k=v.get('kind')
    palette=g.get('palette') or {}
    def node(key='id'):
        n=lookup_node(g,v.get(key))
        demand(n['origin']['file']==name,'请在对象的定义文件中编辑。')
        return n
    def owner():
        if v.get('ownerId'):return node('ownerId')['fqn']
        o=v.get('owner')
        declared={a['fqn'] for t in g['nodes'] if t.get('declaredHere') for a in t.get('owners',[]) if a.get('fqn')}
        demand(o in declared or o=='','请选择所声明的上级对象。')
        return o
    if k=='addMember':
        o=owner()
        mk=v.get('memberKind')
        demand(mk in palette.get('members',[]),'此视图没有提供这种成员。')
        op=dict(kind=k,owner=o,memberKind=mk,name=ident(v.get('name')))
        if v.get('type'):
            typ=v['type']
            demand(type(typ)==str and len(typ)<=350 and all(p.isidentifier() for p in typ.split('::')),'类型请使用模型中可见的类型名称。')
            op['type']=typ
        return op,[o or '*']
    if k=='addConnection':
        a=node('fromId');b=node('toId')
        demand(a!=b,'请选择两个不同的端点。')
        mk=v.get('memberKind','connection')
        demand(mk in palette.get('connections',[]),'当前视图不支持这种关系。')
        reach={step['fqn'] for step in b.get('owners',[])}
        o=next((z['fqn'] for z in a.get('owners',[]) if z['fqn'] in reach),None)
        demand(o is not None,'端点之间没有共同的声明域。')
        op=dict(kind=k,owner=o,memberKind=mk,**{'from':endpoint(a,o),'to':endpoint(b,o)})
        if v.get('name'):op['name']=ident(v['name'])
        return op,[o or '*',a['fqn'],b['fqn']]
    if k=='rename':
        return dict(kind=k,target=node()['fqn'],newName=ident(v.get('name'))),['*']
    if k=='move':
        n=node();target=owner()
        demand(n['fqn']!=target and not target.startswith(n['fqn']+'::'),'不能移入自身或下级。')
        return dict(kind=k,target=n['fqn'],owner=target),['*']
    if k=='delete':
        return dict(kind=k,target=node()['fqn'],cascade=False),['*']
    raise ValueError('图形操作未支持。')
