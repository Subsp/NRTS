"""Independent strict validation and constraint receipts over an unchanged directory tree.

The legacy projection has a single-directory assumption. The tool sees every real
relative path. Only its diagnostic stream is aliased for the existing line/summary
validator. A successful review also requires the independent object graph.
"""
from __future__ import annotations
import json,re,tempfile
from pathlib import Path
from types import SimpleNamespace
from .. import native
from .vault import demand,safe_set,fingerprint

def _locations(folder,files,result):
    mapping={folder/name:(f'check-{i}.sysml',name) for i,name in enumerate(sorted(files))}
    aliases={k:files[name] for k,name in mapping.values()}
    reverse={k:name for k,name in mapping.values()}
    lines=result.stdout.strip().splitlines()
    demand(lines,'原生核对未返回统计。')
    translated=[]
    for text in lines[:-1]:
        hit=re.fullmatch(r'(\s*)(.+?):(\d+):(\d+)(\s+.+)',text)
        demand(hit,'原生检查结果缺少文件位置。')
        indent,path,row,column,note=hit.groups()
        original=Path(path)
        demand(original in mapping and original.is_absolute(),'原生检查报告了范围外的文件。')
        alias=mapping[original][0]
        translated.append(f'{indent}{folder / alias}:{row}:{column}{note}')
    response=SimpleNamespace(stdout='\n'.join(translated+[lines[-1]]),stderr=result.stderr,returncode=result.returncode)
    verdict=native.verdicts(response,folder,aliases)
    def restore(rule):
        rule['file']=reverse[rule['file']]
        for sub in rule.get('details',[]):restore(sub)
    for rule in verdict['rules']:restore(rule)
    return verdict

def check(view,projection):
    safe_set(view)
    files={k:v.decode('utf-8-sig') for k,v in view.items()}
    demand(all(v.strip() and '\0' not in v for v in files.values()),'模型包含空文件或无效字符。')
    with tempfile.TemporaryDirectory(prefix='tree-') as td:
        folder=Path(td).resolve()
        for name,data in view.items():
            target=folder/name
            demand(target.resolve().is_relative_to(folder),'模型目录无效。')
            target.parent.mkdir(exist_ok=True,parents=True)
            target.write_bytes(data)
        check=native.run(folder,files,'check','--strict','--format','json')
        data=json.loads(check.stdout)
        demand(check.returncode==0 and not data['findings'] and not data['summary']['errors'],'独立严格检查未通过。')
        evidence=_locations(folder,files,native.run(folder,files,'verify'))
        projected=None
        if not (evidence['violated'] or evidence['undecided']):
            from ..kernel import Problem
            try:
                result=native.run(folder,files,'convert','--to','compact-json')
                demand(result.returncode==0,'不能转换原生对象。')
                rows=json.loads(result.stdout)
                items,_=native.projection(rows,sorted(files))
                native._applicability(folder,files,rows,evidence)
                projected=len(items)
            except (Problem,ValueError,TypeError,KeyError,AttributeError):
                projected=None
        demand(all((folder/n).read_bytes()==v for n,v in view.items()),'模型在核对期间发生变化。')
        failed=[{k:x.get(k) for k in ('file','line','column','status','name','kind')} for x in evidence['rules'] if x['status']!='satisfied']
        total=sum(evidence[k] for k in ('satisfied','violated','undecided'))
        return dict(status='hold' if failed else ('pass' if projected is not None else 'partial'),pathCheck=True,strict=True,checkedFiles=len(view),
            reason='已保留目录完成独立严格检查、约束核算和对象投影。' if projected is not None else '已保留目录完成独立严格检查和约束核算。未完成旧版对象投影与完整实例求值。',identityProjection=projection,items=projected,
            errors=data['summary']['errors'],warnings=data['summary'].get('warnings',0),rules=total,kind=evidence['status'],
            satisfied=evidence['satisfied'],violated=evidence['violated'],undecided=evidence['undecided'],digest=fingerprint(files),
            invalid=failed[:40],receiptDigest=fingerprint([{k:t.get(k) for k in ('file','line','column','status','name')} for t in evidence['rules']]))

