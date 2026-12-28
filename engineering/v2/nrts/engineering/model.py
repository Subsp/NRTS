"""Shared interpretation and semantic three-way composition. All candidates go back through OpenSysML."""
from __future__ import annotations
import copy,difflib,os,re,time,operator
from decimal import Decimal,InvalidOperation,localcontext
from pathlib import Path
from .. import native
from ..kernel import Problem
from .board import inspect_board,preview_board,compare_board
from .vault import title,manifest,digest,models,is_model,safe_set,demand,fingerprint
from .engine import Engine
from .upstream import merge_text
from . import named_connections

COMPARE={'<':operator.lt,'<=':operator.le,'=':operator.eq,'>=':operator.ge,'>':operator.gt}
def decimal(x):
    try:
        demand(isinstance(x,str) and re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d{1,4})?',x) and len(x)<=110,'判据需使用有限的十进制数。')
        return Decimal(x)
    except InvalidOperation:raise ValueError('判据数值无法解析。')
def param_map(index):return {p['key']:p for p in index['parameters']}
def policies(raw,index):
    demand(type(raw)==list and len(raw)<=60,'每个项目允许设置最多 60 条数值审查条件。')
    out=[];mp=param_map(index)
    for r in raw:
        demand(isinstance(r,dict),'审查条件格式错误。')
        op=r.get('op');key=r.get('key');right=r.get('other','');value=r.get('value','')
        demand(op in COMPARE and key in mp and mp[key]['editable'],'请选择可定位的数值声明。')
        if right:
            demand(right in mp and right!=key and mp[right]['unit']==mp[key]['unit'] and mp[right]['editable'],'两侧需为同单位且不同的参数。')
            value=''
        else:
            value=str(value).strip()
            decimal(value)
        out.append(dict(label=title(r.get('label') or mp[key]['name'],60),key=key,op=op,other=right,value=value,unit=mp[key]['unit']))
        if 'terms' in r:
            terms=r['terms']
            demand(type(terms)is list and len(terms)<=11,'同一算式最多合计 12 项参数。')
            seen={key,right}
            extras=[]
            for term in terms:
                demand(isinstance(term,dict) and term.get('sign') in ('+','-'),'每项计算需要选择加或减。')
                name=term.get('key')
                demand(type(name)is str and name in mp and name not in seen and mp[name]['editable']
                       and mp[name]['unit']==mp[key]['unit'],'算式中的各项应为不同的同单位数值声明。')
                seen.add(name);extras.append(dict(key=name,sign=term['sign']))
            if extras:out[-1]['terms']=extras
        shift=r.get('shift','')
        if shift!='':
            demand(right and isinstance(shift,str),'偏移量仅适用于参数对参数的比较。')
            amount=decimal(shift.strip())
            demand(-42<=amount.as_tuple().exponent<=42 and len(amount.as_tuple().digits)<=36,'偏移量超出支持的数值精度。')
            if amount:out[-1]['shift']=shift.strip()
    return out

def evaluate(rules,index):
    mp=param_map(index);rows=[]
    for r in rules:
        item=dict(r,status='unknown',left='—',right='—')
        try:
            a=mp[r['key']];b=mp[r['other']] if r['other'] else None
            if a['unit']!=r['unit'] or not a['editable'] or (b and (b['unit']!=a['unit'] or not b['editable'])):
                raise ValueError('变更后单位与规则不符。')
            left=a['value'];right=b['value'] if b else r['value']
            if r.get('terms'):
                with localcontext() as ctx:
                    ctx.prec=512
                    base=decimal(left)
                    demand(-120<=base.as_tuple().exponent<=120,'算式量级过大。')
                    parts=[dict(key=r['key'],sign='+',value=left)]
                    for term in r['terms']:
                        p=mp[term['key']]
                        demand(p['unit']==r['unit'] and p['editable'] and term['sign'] in ('+','-'),'无法核对算式。')
                        amount=decimal(p['value'])
                        demand(-120<=amount.as_tuple().exponent<=120,'算式量级过大。')
                        base=base+amount if term['sign']=='+' else base-amount
                        parts.append(dict(term,value=p['value']))
                    left=format(base,'f')
                    demand(len(left)<=110,'算式结果超出支持范围。')
                    item['parts']=parts
            if r.get('shift'):
                with localcontext() as ctx:
                    ctx.prec=300
                    x=decimal(right)
                    if not -120<=x.as_tuple().exponent<=120:raise ValueError('两者量级不适于偏移计算。')
                    item['rhsRaw']=right
                    right=format(x+decimal(r['shift']),'f')
                    if len(right)>110:raise ValueError('偏移计算精度超出支持范围。')
            result=COMPARE[r['op']](decimal(left),decimal(right))
            item.update(left=left,right=right,status='holds' if result else 'fails')
        except (KeyError,ValueError):
            item['detail']='参数无法唯一定位，或单位不一致。'
        rows.append(item)
    return rows

_IDENTITY_LINE=re.compile(
    rb'^metadata : IdentityMetadata::(?:ElementId about [^{};\r\n]+ \{ id = "[a-fA-F0-9-]+"; \}'
    rb'|ProjectRef about [^{};\r\n]+ \{ org = "sysmlv2"; projectId = "[a-fA-F0-9-]+"; \})\r?$',
    re.MULTILINE)

def second_opinion(raw):
    files=models(raw)
    if not os.getenv('NRTS_LIB') or not Path(os.environ['NRTS_LIB']).is_dir() or not Path(os.environ.get('NRTS_SYSML','')).is_file():
        return dict(status='unavailable',reason='本机未配置原工作台的语言工具和标准库。')
    if any(not k.lower().endswith('.sysml') for k in files) or len(files)>64 or sum(map(len,files.values()))>native.MAX_BYTES:
        return dict(status='unsupported',reason='独立复核支持不超过 64 份、合计不超过 16 兆字节的系统模型文件。当前格式或规模超出范围。')
    try:
        # The legacy compiler lacks IdentityMetadata. Project only the exact generated
        # single-line annotations out of its copy. The upstream engine sees the original.
        view={k:_IDENTITY_LINE.sub(b'',v) for k,v in files.items()}
        if any('/' in k for k in view):
            from .hierarchical import check
            return check(view,view!=files)
        items,c=native.compile_model({k:v.decode('utf-8-sig') for k,v in view.items()})
        verdict=c['verification']
        return dict(status='pass' if not (verdict['violated'] or verdict['undecided']) else 'hold',
                    identityProjection=view!=files,items=len(items),errors=c['errors'],warnings=c['warnings'],rules=verdict['satisfied']+verdict['violated']+verdict['undecided'],
                    satisfied=verdict['satisfied'],violated=verdict['violated'],undecided=verdict['undecided'],digest=c['modelHash'],
                    kind=verdict.get('status',''),invalid=[{'file':x.get('file',''),'line':x.get('line',0),'name':x.get('name',''),'status':x.get('status','')}
                                                    for x in verdict.get('rules',[]) if x.get('status')!='satisfied'][:15])
    except Problem as e:
        return dict(status='incompatible',reason='原工作台没有完成独立核验。'+str(e.code)[:90])
    except (KeyError,ValueError,OSError,TypeError):
        return dict(status='incompatible',reason='原工作台不能核验该模型的全部结构。')

def board_pair(raw):
    model=[k for k in raw if k.lower().split('/')[-1]=='d00.sysml']
    board=[k for k in raw if k.lower().endswith('.epro2')]
    if len(model)==1 and len(board)==1:return board[0],model[0]
    return None
def project_type(raw):
    return 'board' if board_pair(raw) else 'model'
def board_summary(raw):
    pair=board_pair(raw)
    if not pair:return None
    a,m=pair
    item=inspect_board(raw[a],raw[m])
    return {k:v for k,v in item.items() if k not in ('traces','options','unmapped')}

def checked(engine,raw):
    safe_set(raw)
    index=engine.inspect(models(raw))
    if not index['valid'] or not index['indexed']:
        details=index.get('diagnostics',[])+index.get('index_notes',[])
        raise ValueError('模型未通过 OpenSysML 解析与校验。'+' '.join(str(x) for x in details[:3])[:540])
    return index

def assessment(raw,index,policy,*,board=None,comparison=None):
    checks=evaluate(policy,index);native_result=second_opinion(raw)
    exceptions=[r['label'] for r in checks if r['status']!='holds']
    if native_result['status']=='hold':exceptions.append('原工作台的约束存在失败或未决项')
    if native_result['status'] in ('unavailable','unsupported','partial'):exceptions.append('独立核验覆盖不足，需补齐核对依据')
    if native_result['status']=='incompatible':exceptions.append('两套引擎核验结论不完整，需先排查兼容性')
    if board is not None:
        failed=[r['label'] for r in board.get('rules',[]) if r.get('status')!='holds']
        exceptions.extend(failed)
    if comparison and comparison.get('changed_connections',0):
        exceptions.append('电路副本的端点归网已变更，只能保存为待审方案，需专项电气验证')
    return dict(valid=index['valid'],indexed=index['indexed'],engine=index['engine'],modelDigest=index['digest'],
                objects=len(index['objects']),parameters=len(index['parameters']),connections=len(index['links']),
                packages=len(index['packages']),unresolved=index.get('evidence',{}).get('unresolved_links',0),
                warnings=index['evidence'].get('warnings',0),errors=index['evidence'].get('errors',0),
                files=len(raw),models=len(models(raw)),bytes=sum(map(len,raw.values())),
                checkable=not exceptions,blocks=list(dict.fromkeys(exceptions)),rules=checks,native=native_result,board=board)
def delta(before,after,oldraw,newraw,*,details=False):
    a=param_map(before);b=param_map(after)
    result=[]
    for k in sorted(a.keys()|b.keys()):
        x=a.get(k,{});y=b.get(k,{})
        if (x.get('value'),x.get('unit'),x.get('type'))!=(y.get('value'),y.get('unit'),y.get('type')):
            result.append(dict(key=k,name=(y or x)['name'],unit=(y or x).get('unit',''),before=x.get('value'),after=y.get('value'),
                               file=(y or x)['file'],line=(y or x)['line'],oldUnit=x.get('unit',''),oldType=x.get('type',''),type=y.get('type','')))
    oa={x['key'] for x in before['objects']};ob={x['key'] for x in after['objects']}
    def con(d):return {(x['key'],x['source'],x['target']) for x in d['links']}
    ca,cb=con(before),con(after)
    files=[];diff=[];truncated=False
    for f in sorted(oldraw.keys()|newraw.keys()):
        x=oldraw.get(f);y=newraw.get(f)
        if x==y:continue
        files.append(dict(name=f,before=digest(x) if x is not None else None,after=digest(y) if y is not None else None,
                          bytes=len(y or b''),role='model' if is_model(f) else 'attachment'))
        if details and is_model(f):
            lines=lambda data:(data or b'').decode('utf-8-sig').splitlines()
            for s in difflib.unified_diff(lines(x),lines(y),fromfile=f,tofile=f,lineterm='',n=2):
                if len(diff)>=160:truncated=True;break
                if len(s)>600:truncated=True
                diff.append(s[:600])
    r=dict(parameters=result,files=files,added=len(ob-oa),removed=len(oa-ob),connectionsAdded=len(cb-ca),
           connectionsRemoved=len(ca-cb),addObjects=sorted(ob-oa)[:40],removeObjects=sorted(oa-ob)[:40],
           addLinks=[list(s) for s in sorted(cb-ca)[:40]],removeLinks=[list(s) for s in sorted(ca-cb)[:40]])
    if details:r.update(lines=diff,truncated=truncated)
    return r

def impact(engine,index,diff,*,before=None):
    """Include disconnected endpoints from the pre-change graph, once per object."""
    def trace(graph,requested):
        valid={o['key'] for o in graph['objects'] if not o.get('ambiguous')}
        keys=list(dict.fromkeys(k for k in requested if k in valid))
        return (engine.impacts(graph,keys[:64]) if keys else []),len(keys)>64 or any(k not in valid for k in requested)
    # The change dialog carries only 40 rows of each kind. Recover the full
    # selection from the two indexes before limiting any traversal.
    capped=any(diff[n]>len(diff[items]) for n,items in (
        ('connectionsAdded','addLinks'),('connectionsRemoved','removeLinks'),('added','addObjects'),('removed','removeObjects')))
    if capped and before is not None:
        def identities(graph):
            objects={o['key'] for o in graph['objects']}
            links={(x['key'],x['source'],x['target']) for x in graph['links']}
            return objects,links
        prior_objects,prior_links=identities(before)
        current_objects,current_links=identities(index)
        diff=dict(diff,addLinks=sorted(current_links-prior_links),removeLinks=sorted(prior_links-current_links),
                  addObjects=sorted(current_objects-prior_objects),removeObjects=sorted(prior_objects-current_objects))
        capped=False
    now=[p['key'] for p in diff['parameters'] if p['after'] is not None]
    now.extend(x[0] for x in diff['addLinks'])
    now.extend(diff['addObjects'])
    old=[x[0] for x in diff['removeLinks']]+diff['removeObjects']
    old.extend(p['key'] for p in diff['parameters'] if p['after'] is None)
    result,limited=trace(index,now)
    if before is not None and old:
        prior,partial=trace(before,old)
        seen={x['key'] for x in result}
        lost=set(diff['removeObjects'])
        for row in prior:
            if row['key'] in seen:continue
            reason=('本次移除的声明' if row['key'] in lost else row['reason'])
            result.append(dict(row,originSide='before',reason='变更前 · '+reason))
        result.sort(key=lambda item:item['distance'])
        limited|=partial
    return dict(total=len(result),items=result[:130],candidates=sum(x.get('status')=='candidate' for x in result),
                limited=limited or capped or len(result)>130,targets=len(set(now+old)),files=[x['name'] for x in diff['files']])
def overlay(engine,base,raw,incoming,bi,ci,ii,*,only=None,choices=None):
    """Reapply verified original parameter literals on the *current* file. Never replace a divergent file silently."""
    original=engine.sync_diff(models(incoming),models(raw),models(base))
    change=delta(bi,ii,base,incoming)
    combined=[];wiring=[]
    cm=param_map(ci);bm=param_map(bi);im=param_map(ii)
    out=dict(raw);values={};expected={};collisions=[];resolved=[];used=set()
    picked=set(only) if only is not None else None
    modified={v['key'] for v in change['parameters']}
    if picked is not None:demand(picked and picked<=modified,'请选择该版本实际改变的参数。')
    if choices is None:choices={}
    demand(type(choices) is dict and all(c in ('current','incoming') for c in choices.values()),'无效冲突选项。')
    def decide(k,kind,old,ours,theirs):
        item=dict(key=k,kind=kind,before=old,current=ours,incoming=theirs)
        if k not in choices:
            collisions.append(item);return False
        item['choice']=choices[k];used.add(k);resolved.append(item)
        return choices[k]=='incoming'
    # A successful byte-for-byte replay is required before interpreting any text edit as only parameter changes.
    proof=None
    if modified and all(k in bm and k in im and bm[k]['editable'] and im[k]['editable'] for k in modified):
        try:proof=engine.edit(models(base),{k:im[k]['value'] for k in modified},{k:bm[k]['value'] for k in modified})
        except ValueError:pass
    def merge_literals(name):
        for k in sorted(modified):
            if im[k]['file']!=name or (picked is not None and k not in picked):continue
            old=bm[k];cur=cm.get(k);inc=im[k]
            demand(cur and (cur['type'],cur['unit'],cur['file'])==(old['type'],old['unit'],old['file']) and cur['editable'],
                   '目标对象已移动、删除或改型，请手动复核后重建方案。')
            if cur['value']==inc['value']:continue
            if cur['value']!=old['value'] and not decide(k,'parameter',old['value'],cur['value'],inc['value']):continue
            values[k]=inc['value'];expected[k]=cur['value']
    structural={f['name'] for f in change['files'] if f['role']=='model' and
                (proof is None or f['name'] not in proof or proof[f['name']]!=incoming.get(f['name']))}
    pair=board_pair(base)
    skip=set()
    from .register_import import INDEX,MODEL,replay_sources,replay_values
    registered=INDEX in base and (picked is not None or (raw!=base and incoming!=base and raw!=incoming))
    if registered:
        skip.update(replay_sources(base,raw,incoming))
        demand(proof is not None and proof.get(MODEL)==incoming.get(MODEL),
               '登记变动无法按单独数值回放，请在目标版本上重新修订。')
    if pair and pair==board_pair(raw)==board_pair(incoming) and any(base[n]!=incoming[n] for n in pair):
        demand(picked is None,'板级联动变更请整项恢复，不可拆开原件和投影。')
        a,m=pair
        skip.update(pair)
        if (raw[a],raw[m])==(base[a],base[m]):
            out[a]=incoming[a];out[m]=incoming[m]
        elif (raw[a],raw[m])!=(incoming[a],incoming[m]):
            op=compare_board(base[a],base[m],incoming[a],incoming[m])
            own=compare_board(base[a],base[m],raw[a],raw[m])
            changed=set(op.get('changed_records',[]));existing=set(own.get('changed_records',[]))
            demand(changed and not changed&existing,'两版线路变更存在重叠或无法安全分解，请在最新工程上重建方案。')
            from .board import replay_board
            out[a],out[m],_=replay_board(raw[a],raw[m],changed)
    for entry in change['files']:
        name=entry['name']
        if name in skip:continue
        prev,now,new=base.get(name),raw.get(name),incoming.get(name)
        if is_model(name) and proof is not None and name in proof and proof[name]==new:
            merge_literals(name)
            continue
        # Literal and wiring edits can coexist in one source file. Replaying
        # literals preserves line numbers, then complete statement replay must
        # account for every remaining byte. Never split a native board pair.
        if (structural=={name} and all(x is not None for x in (prev,now,new))
                and (prev!=now or picked is not None) and (not modified or proof is not None)):
            wires=named_connections.proof(name,(proof or {}).get(name,prev),new,bi,ii)
            if wires:
                merge_literals(name)
                if picked is not None:continue
                replay=named_connections.compose(name,now,ci,ii,wires,choices)
                collisions.extend(replay['conflicts'])
                resolved.extend(replay['resolved'])
                used.update(x['key'] for x in replay['resolved'])
                if not replay['conflicts']:
                    out[name]=replay['files']
                    wiring.append((replay['summary'],replay['expected']))
                continue
        if picked is not None:
            demand(not any((i.get('file')==name and i.get('key') in picked) for i in change['parameters']),'该修改还包含结构或原文变动，不支持拆分。')
        elif now!=new:
            if prev!=now:
                if is_model(name) and all(x is not None for x in (prev,now,new)):
                    merged=merge_text(engine,prev,now,new)
                    if merged is not None:
                        out[name]=merged
                        combined.append(name)
                        continue
                if not decide(name,'file',entry['before'],digest(now) if now is not None else None,entry['after']):continue
            if new is None:out.pop(name,None)
            else:out[name]=new
    demand(not (set(choices)-used),'冲突选择已过期，请重新检查候选。')
    if not collisions and values:
        edited=engine.edit(models(out),values,expected)
        if registered:out=replay_values(out,values,edited)
        else:out.update(edited)
    if not collisions and wiring:
        if out==raw and any(info['skipped'] for info,_ in wiring):
            raise ValueError('保留目标后没有其他可合入的改动。关联端点交换已整组跳过，两个方案均未改写。')
        index=checked(engine,out)
        for info,expected in wiring:named_connections.verify(index,info['file'],expected)
    return dict(files=out,conflicts=collisions,resolved=resolved,original=original,gitFiles=combined,
                wireFiles=[info for info,_ in wiring])

