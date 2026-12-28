"""Optional engineering-management consumer. Pinned native runtimes; never post a model or merge."""
from __future__ import annotations
from collections import Counter
from pathlib import Path
import os
import re
import subprocess as sp
import tempfile
import time
from ..kernel import require, digest
from ..native import compile_model,materialize
from .evidence import decode,fingerprint,by_unique

OPEN_HASH="328092b6b0c201159ad891c40f899fca5b9ac679804ece1546eaa7cb71b21d04"
CURRENT_HASH="2cd1fa1e31e9b1c14fd6fd9916a6d90be3a7cc7a2996ac51b6051ca0909ea114"
HIDDEN=getattr(sp,'CREATE_NO_WINDOW',0)


def identify(path,expected):
    p=Path(path).resolve(strict=True)
    require(p.is_file() and digest(p.read_bytes())==expected,'eda.runtime','unqualified runtime')
    return p


def library():
    base=Path(os.environ["NRTS_LIB"]).resolve(strict=True)
    files={x.relative_to(base).as_posix():digest(x.read_bytes())for x in base.rglob('*')
           if x.is_file() and x.suffix.lower()in {'.sysml','.kerml'}}
    require(bool(files),'eda.library','empty library')
    return dict(count=len(files),sha256=fingerprint(files))


def match_graph(rows,evidence,models):
    """Check the *ordered ownership chains* on both sides; printed names alone are insufficient."""
    idx=by_unique(rows,'@id')
    expected=by_unique(evidence["projection"],'path')
    seen=set()
    bindings=[]
    transitions=[]
    def resolve(v):
        return idx[v['@id']]
    for item in rows:
        kind=item['@type']
        if kind=='TransitionUsage':
            src=resolve(item['source'])
            dst=resolve(item['target'])
            n=item['sysx:sourceLine']
            text=models["Procedure.sysml"].splitlines()[n-1].strip()
            require(src['@type']==dst['@type']=='StateUsage' and src['owner']==dst['owner']==item['owner']
                and text.startswith(f"transition '{item['declaredName']}' first '{src['declaredName']}' accept ")
                and text.endswith(f" then '{dst['declaredName']}';"),'eda.transition','inconsistent transition')
            transitions.append(dict(line=n,name=item['declaredName'],start=src['declaredName'],end=dst['declaredName'],
                                    runtimeId=item['@id']))
        if kind not in ('FlowUsage','ConnectionUsage'):
            continue
        path=item['sysx:mappingQualifiedName']
        require(path in expected and path not in seen,'eda.extra_link','runtime output')
        spec=expected[path]
        seen.add(path)
        ends=[item['sourceFeature'],*item['targetFeature']]
        require(item['relatedFeature']==ends and len(ends)==len(item['connectorEnd'])==2 and kind==spec['kind']
            and item['@id']==item['elementId'],'eda.runtime_endpoints',spec['key'])
        paths=[]
        for end in ends:
            chain=[resolve(r)for r in resolve(end)['chainingFeature']]
            require(len(chain)>=2 and chain[0]['owner']==item['owner'] and chain[-1]['@type']=='PortUsage' and
                all(x['@type']=='PartUsage' and y['owner']['@id']==x['@id'] for x,y in zip(chain,chain[1:])),
                'eda.runtime_owner',spec['key'])
            paths.append([x['declaredName']for x in chain])
        n=item["sysx:sourceLine"]
        require(paths==spec['ends'] and "'"+item['declaredName']+"'" in models[spec['file']].splitlines()[n-1],
                'eda.runtime_mismatch',spec['key'])
        bindings.append(dict(native=spec['key'],runtimeId=item['@id'],path=path,kind=kind,
            source=spec['file'],line=n,endpoints=paths,endpointHash=fingerprint(paths)))
    require(seen==set(expected) and seen and
            len(transitions)==len(re.findall(r'(?m)^\s*transition ',models['Procedure.sysml']))>0,
            'eda.coverage','incomplete OpenSysML graph')
    return dict(records=len(rows),counts=dict(Counter(b['kind']for b in bindings)),edges=len(seen),
           transitions=transitions,bindings=sorted(bindings,key=lambda x:x['path']),
           sourceModelHash=evidence['modelSummary']['hash'],idScope="local-conversion-at-source-hash",
           projectId=None,branchId=None,commitId=None)


class Runtime:
    def __init__(self,path=None):
        self.exe=identify(path or os.environ['NRTS_OPENSYSML'],OPEN_HASH)
        self.current=identify(os.environ['NRTS_SYSML'],CURRENT_HASH)
        self.identity=dict(current=dict(name="sysmlv2",version="0.13.1",sha256=CURRENT_HASH,library=library()),
                       receiver=dict(name="OpenSysML",version="0.14.1",sha256=OPEN_HASH,recordCache=False))
    def run(self,root,opts,names):
        env={**os.environ,"OPENSYSML_RECORD_CACHE":"0","OPENSYSML_LIBRARY_ROOTS":""}
        return sp.run([str(self.exe),'-no-record-cache','-strict',*opts,*sorted(names)],cwd=root,
            env=env,stdin=sp.DEVNULL,capture_output=True,creationflags=HIDDEN,timeout=150)
    def validate(self,root,files):
        out=self.run(root,['-json','-validate'],files)
        obj=decode(out.stdout)
        require(out.returncode==obj["exit"]==0 and obj['status']=='holds' and not obj.get('diagnostics'),
                'eda.receiver_validate','OpenSysML rejected model')
        return obj
    def mapping(self,basis,evidence):
        require(fingerprint(basis.model)==evidence['modelSummary']['hash'],'eda.stale','model')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            materialize(root,basis.model)
            self.validate(root,basis.model)
            r=self.run(root,['-convert','api-json','-o','graph.json'],basis.model)
            require(r.returncode==0,'eda.convert','OpenSysML conversion failed')
            data=(root/'graph.json').read_bytes()
            out=match_graph(decode(data),evidence,basis.model)
            out.update(experimental=True,conversionHash=digest(data),receiver=self.identity['receiver'])
            return out
    def evaluate(self,name,text,rules,baseline=None,*,strict=True):
        start=time.monotonic()
        files={**(baseline or {}),name+'.sysml':text}
        items,s=compile_model(files)
        left=by_unique(s['verification']['rules'],'name')
        require(set(left)==set(rules) and all(v['file']==name+'.sysml' for v in left.values()),
                'eda.unexpected_rules','unbound check')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            materialize(root,files)
            valid=self.validate(root,files)
            flags=[v for k in rules for v in ('-constraint',name+'::'+k)]
            r=self.run(root,['-json',*flags],files)
            result=decode(r.stdout)
            require(r.returncode in (0,1) and result.get("exit")==r.returncode and result.get('checks') and
                    not result.get('diagnostics'),'eda.incomplete','OpenSysML rule run')
            right=by_unique(result['checks'],'subject')
            require(set(right)=={name+'::'+k for k in rules},'eda.coverage','OpenSysML set')
            rows=[]
            for k,rule in rules.items():
                source=left[k]
                check=right[name+'::'+k]
                verdict=source['status']
                truth=rule["ok"]
                agree=(verdict==('satisfied' if truth else 'violated')
                       and check['status']==('holds'if truth else 'fails'))
                rows.append(dict(id=k,**rule,toolkit=verdict,receiver=check['status'],agreed=agree,
                                 line=source['line'],engine=check.get("plan",{}).get('engine')))
            if strict:
                require(all(x['agreed'] for x in rows) and result['exit']==int(not all(r['ok']for r in rows)),
                        'eda.engine_conflict',[x["id"]for x in rows if not x["agreed"]])
            return dict(file=name+'.sysml',hash=digest(text.encode()),inputs={k:digest(v.encode())for k,v in files.items()},
                modelHash=s['modelHash'],rules=rows,passed=sum(1 for r in rows if r['ok'] and r['agreed']),
                verified=len(rows),agreed=sum(int(r['agreed'])for r in rows),itemCount=len(items),
                engines=self.identity,strictLoad=valid['status'],seconds=round(time.monotonic()-start,3),
                outputs=dict(current=s['verification'],receiver=result))
