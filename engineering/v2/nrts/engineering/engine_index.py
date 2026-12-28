"""Index projected exclusively from OpenSysML API elements and their source coordinates."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
from pathlib import Path

from .engine_edit import Slot, locate
from .engine_io import Document, ConversionError, elements


KINDS = {
    'Package':'package','LibraryPackage':'package','PartUsage':'part','PartDefinition':'part_def',
    'AttributeUsage':'attribute','AttributeDefinition':'attribute_def','PortUsage':'port',
    'PortDefinition':'port_def','ConnectionUsage':'connection','ConnectionDefinition':'connection_def',
    'FlowUsage':'flow','InterfaceUsage':'interface','BindingConnectorAsUsage':'binding',
    'ActionUsage':'action','StateUsage':'state','RequirementUsage':'requirement',
    'RequirementDefinition':'requirement_def','VerificationCaseUsage':'verification',
    'AnalysisCaseUsage':'analysis','Dependency':'dependency','Feature':'feature'
}
CONNECTIONS = {
    'ConnectionUsage','FlowUsage','InterfaceUsage','AllocationUsage','SuccessionAsUsage',
    'TransitionUsage','BindingConnectorAsUsage','Dependency','Connector','BindingConnector',
    'Succession','Flow','ItemFlow','SuccessionFlowUsage','Message'
}
# Each dependency runs from the referenced declaration to the consuming declaration.
REFERENCES = {
    'FeatureReferenceExpression':('referent','','expression'),
    'FeatureChainExpression':('targetFeature','','expression'),
    'InvocationExpression':('function','','expression'),
    'FeatureTyping':('type','typedFeature','typing'),
    'ConjugatedPortTyping':('type','typedFeature','typing'),
    'Specialization':('general','specific','specialization'),
    'Subclassification':('general','specific','specialization'),
    'Subsetting':('subsettedFeature','subsettingFeature','subsetting'),
    'Redefinition':('redefinedFeature','redefiningFeature','redefinition'),
    'ReferenceSubsetting':('referencedFeature','referencingFeature','reference'),
}


def ids(value) -> tuple[str,...]:
    if isinstance(value,dict):
        return (value['@id'],) if value.get('@id') else ()
    if isinstance(value,list):
        return tuple(v['@id'] for v in value if isinstance(v,dict) and v.get('@id'))
    return ()


def identity(value) -> str:
    keys=ids(value)
    return keys[0] if keys else ''


@dataclass(slots=True)
class Row:
    id: str
    meta: str
    parent: str
    name: str
    qualified: str
    file: str
    coords: tuple[int,int,int,int]
    value: str
    types: tuple[str,...]
    chain: tuple[str,...]
    op: str
    value_text: str
    source: tuple[str,...]
    target: tuple[str,...]

    @classmethod
    def read(cls,r):
        meta=r['@type']
        file=(r.get('sysx:sourceDocument') or '').replace('\\','/').removeprefix('./')
        coords=tuple(int(r.get('sysx:source'+k) or 0) for k in ('Line','Column','EndLine','EndColumn'))
        source=target=()
        if meta in CONNECTIONS:
            source=ids(r.get('sourceFeature') or r.get('client') or r.get('source'))
            target=ids(r.get('targetFeature') or r.get('supplier') or r.get('target'))
        elif meta in REFERENCES:
            ref,user,_=REFERENCES[meta]
            source=ids(r.get(ref))
            target=ids(r.get(user)) if user else ()
        text=''
        if meta in ('LiteralInteger','LiteralRational','LiteralReal','OperatorExpression'):
            text=r.get('sysx:sourceText') or ''
        return cls(r['@id'],meta,
            identity(r.get('owner') or r.get('owningRelatedElement') or r.get('owningNamespace')),
            r.get('declaredName') or r.get('name') or r.get('declaredShortName') or '',
            r.get('qualifiedName') or '',file,coords,identity(r.get('value')),ids(r.get('type')),
            ids(r.get('chainingFeature')),r.get('operator') or '',text,source,target)


class Projection:
    def __init__(self, path: Path, docs: dict[str, Document]):
        self.docs=docs
        self.rows: dict[str,Row]={}
        self.symbols: dict[str,str]={}
        self.locations: dict[str,str]={}
        self.operations=[]
        self.notes=[]
        self.types={}
        for data in elements(path):
            row=Row.read(data)
            if row.id in self.rows:
                raise ConversionError('原生交换图有重复的元素标识')
            self.rows[row.id]=row
            if row.qualified:
                self.types[row.id]=row.qualified
            if row.file and row.file not in docs:
                raise ConversionError('原生来源路径超出所给工程，已拒绝建立索引')
        refs=path.with_name('references.json')
        if refs.is_file() and refs.stat().st_size:
            for r in elements(refs):
                if r.get('qualifiedName'):
                    self.types.setdefault(r['@id'],r['qualifiedName'])
        self._declarations()

    def _ancestors(self, uid):
        seen=set()
        while uid and uid not in seen and uid in self.rows:
            seen.add(uid)
            row=self.rows[uid]
            yield row
            uid=row.parent

    def _document(self, row: Row) -> str:
        if len(self.docs)==1:
            return next(iter(self.docs))
        return next((a.file for a in self._ancestors(row.id) if a.file),'')

    def _named(self, uid: str) -> str:
        return next((self.symbols[a.id] for a in self._ancestors(uid) if a.id in self.symbols),'')

    def _declarations(self):
        candidates=[]
        missing=0
        for row in self.rows.values():
            if not row.coords[0] or not (row.qualified or row.meta in CONNECTIONS):
                continue
            path=self._document(row)
            if not path:
                missing+=1
                continue
            if row.coords[0]>len(self.docs[path].starts):
                raise ConversionError('原生交换图的位置与所给文件不符')
            candidates.append(row)
            self.locations[row.id]=path
        self.counts=Counter(row.qualified for row in candidates if row.qualified)
        self.ambiguous=sorted(q for q,n in self.counts.items() if n>1)
        if missing:
            self.notes.append(f'有 {missing} 个声明缺少可核对的来源文件，未开放编辑')
        if self.ambiguous:
            self.notes.append(f'{len(self.ambiguous)} 个限定名有多处声明，仅提供本版定位')
        unique=set()
        for row in candidates:
            name=row.qualified
            if not name or self.counts[name]>1:
                suffix=hashlib.sha256((self.locations[row.id]+'\0'+row.id).encode()).hexdigest()[:20]
                name=(name or row.meta)+'#'+suffix
            if name in unique:
                raise ConversionError('声明身份不唯一，禁止自动合并')
            self.symbols[row.id]=name
            unique.add(name)
        self.operations=sorted(candidates,key=lambda r:(self.locations[r.id],r.coords,r.id))

    def _end(self, uid: str) -> tuple[str,...]:
        if uid in self.symbols:
            return (self.symbols[uid],)
        r=self.rows.get(uid)
        if not r:
            return ()
        return tuple(self.symbols[k] for k in r.chain if k in self.symbols)

    def build(self):
        objects=[]
        parameters=[]
        packages=[]
        slots: dict[str,Slot]={}
        links=[]
        unresolved=[]
        for row in self.operations:
            key=self.symbols[row.id]
            owner=self._named(row.parent)
            kind=KINDS.get(row.meta,row.meta)
            name=row.name or (key.rsplit('::',1)[-1] if row.qualified else row.meta)
            path=self.locations[row.id]
            data={'key':key,'name':name,'kind':kind,'file':path,'line':row.coords[0],
                  'owner':owner,'metaclass':row.meta,'column':row.coords[1]}
            if row.qualified and row.qualified!=key:
                data.update(ambiguous=True,qualified=row.qualified)
            objects.append(data)
            if kind=='package':
                packages.append(key)
            if row.meta in ('AttributeUsage','Feature') and row.value in self.rows:
                v=self.rows[row.value]
                value_type=next((self.types[t] for t in row.types if t in self.types),'')
                slot=locate(self.docs[path],row.coords,v.meta,v.op,v.value_text,value_type)
                if slot is not None:
                    unambiguous=bool(row.qualified and self.counts[row.qualified]==1)
                    if unambiguous:
                        slots[key]=slot
                    parameters.append(dict(data,editable=unambiguous,value=slot.value,
                                           unit=slot.unit,type=value_type))
            if row.meta in CONNECTIONS and (row.source or row.target):
                for src in row.source or ('',):
                    for dst in row.target or ('',):
                        left,right=self._end(src),self._end(dst)
                        if not left or not right:
                            unresolved.append(dict(data,source=left[-1] if left else '',
                                                   target=right[-1] if right else '',
                                                   reason='原生端点未定位到本工程的具名声明'))
                            continue
                        links.append(dict(data,source=left[-1],target=right[-1],
                                          sourcePath=list(left),targetPath=list(right),
                                          directed=row.meta in ('FlowUsage','Flow','ItemFlow','SuccessionFlowUsage','SuccessionAsUsage','Succession')))
        if unresolved:
            self.notes.append(f'{len(unresolved)} 条关系未定位到两端的本工程声明，未推断其连接')
        dependencies=set()
        for row in self.rows.values():
            if row.meta not in REFERENCES or not row.source:
                continue
            basis=REFERENCES[row.meta][2]
            consumer=self._named(row.target[0] if row.target else row.parent)
            if not consumer:
                continue
            for ident in row.source:
                endpoints=self._end(ident)
                if not endpoints:
                    continue
                source=endpoints[-1]
                if source and source!=consumer:
                    dependencies.add((source,consumer,basis))
        data={'objects':objects,'parameters':parameters,'packages':packages,'links':links,
              'ambiguous':self.ambiguous,'dependencies':[
                  {'source':a,'target':b,'basis':c} for a,b,c in sorted(dependencies)],
              'unresolved':unresolved,'index_notes':self.notes}
        evidence={'elements':len(self.rows),'declarations':len(objects),
                  'unresolved_links':len(unresolved),'indexed_files':len(set(self.locations.values())),
                  'relationships':len(links),'dependencies':len(dependencies)}
        return data, slots, evidence

