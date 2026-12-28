"""Reversible import of explicit engineering schedules and row-level source checks."""
from __future__ import annotations

import csv
import io
import json
import re
from .vault import audit, branch, demand, digest, fingerprint, manifest, revision, safe_set, title

MODEL='Register.sysml'
INDEX='register-index.json'
SUPPLEMENT='RegisterInputs/'


def raw_tables(raw):
    return {k:v for k,v in raw.items() if k.lower().endswith('.csv')}


def generate(tables):
    from .register_import import prepare
    demand(type(tables) is dict and 0<len(tables)<=20 and all(
        isinstance(k,str) and k.lower().endswith('.csv') and type(v) is bytes and 0<len(v)<2*1024**2
        for k,v in tables.items()) and sum(map(len,tables.values()))<=8*1024**2,
        '请选择 1 至 20 份逗号分隔的登记表，每份应小于 2 兆字节，合计最多 8 兆字节。')
    safe_set(tables,False)
    report=prepare(dict(sorted(tables.items())))
    safe_set(report['files'])
    demand(set(report['files'])==set(tables)|{MODEL,INDEX} and all(
        report['files'][k]==raw for k,raw in tables.items()),'来源材料与生成清单不一致。')
    return report


def inspect_or_create(d,a,x,tables,create):
    d.require(a,'create')
    generated=generate(tables)
    files=generated['files']
    rules=generated['rules']
    seal=fingerprint([manifest(files),rules])
    if not create:
        result=d.inspect_input(a,files)
        demand(result['valid'],'生成内容未通过模型检查，请检查输入数据。')
        return dict(summary=generated['summary'],seal=seal,model=files[MODEL].decode('utf-8-sig'),
                    objects=result['objects'],links=result['links'])
    demand(x.get('seal')==seal and x.get('confirmed') is True,'登记表已变化，请重新核对模型和来源行。')
    result=d.create(a,x['name'],files,shared=x.get('shared',False),rules=rules)
    with d.v.db(True) as db:
        audit(db,result['project'],a['user'],'registerCreate',dict(seal=seal,counts=generated['summary']['counts']),
              bid=result['branch'],rid=result['revision'])
    return result


def consistency(raw,previous=None,previous_raw=None):
    """Rebuild instead of trusting a user-supplied origin index or self-reported status."""
    before=(previous or {}).get('files',{})
    if INDEX not in raw and INDEX not in before:return None
    demand(MODEL in raw and INDEX in raw,'缺少根据登记表生成的模型或来源行清单。')
    check=generate(raw_tables(raw))
    ok=all(raw[k]==check['files'][k] for k in (MODEL,INDEX))
    details=check['summary']
    if previous_raw and INDEX in previous_raw:
        baseline=generate(raw_tables(previous_raw))
        ok=ok and same_scope(baseline,check) and related_rules(baseline,check)
    from .register_study import study
    additional=study(details,ok)
    attention=[dict(connection=r['connection'],label=r['label'],formula=r['formula']) for r in additional['rows']
               if not r['direct'] and r['status']=='fails']
    tests=details.get('checks',[])
    return dict(state='verified' if ok else 'stale',counts=details['counts'],
                study=dict(counts=additional['counts'],attention=attention[:8],limited=len(attention)>8),
                additions=recorded_inputs(raw),derivedRules=check['rules'] if ok else [],
                checks=len(tests),failed=sum(t['status']!='holds' for t in tests),
                failedLabels=[t['label'] for t in tests if t['status']!='holds'],
                missing=[dict(connection=t['connection'],reason=t['reason']) for t in details['missing'][:12]],
                manifest=fingerprint(manifest(check['files'])))


def _read(d,a,p,b,r):
    d.require(a,'read',p)
    with d.v.db() as db:
        branch(db,p,b)
        rev=revision(db,p,r)
    raw=d.v.raw(rev)
    demand(INDEX in raw and MODEL in raw,'当前版本未绑定工程登记表。')
    return raw


def review(d,a,p,b,r,*,lookup=None):
    raw=_read(d,a,p,b,r)
    record=generate(raw_tables(raw))
    ok=all(raw[k]==record['files'][k] for k in (MODEL,INDEX))
    result=dict(revision=r,paired=ok,summary=record['summary'])
    if lookup is None:
        from .register_study import study
        result.update(study=study(record['summary'],ok),additions=recorded_inputs(raw))
    if lookup is not None:
        key,row=lookup
        demand(type(key) is str and key in raw and type(row) is int and any(
            item['file']==key and item['row']==row for item in record['summary']['rows']),'请选择本版已识别的来源行。')
        lines=re.split(r'\r\n|\n|\r',raw[key].decode('utf-8-sig'))
        demand(1<row<=len(lines),'原件行号超出范围。')
        header=next(t['headerRow'] for t in record['summary']['sources'] if t['file']==key)
        result=dict(file=key,row=row,header=lines[header-1],text=lines[row-1],sha=digest(raw[key]),paired=ok)
    d.require(a,'read',p)
    return result


def _cell(line,column,new):
    # Keep the delimiters, quoting, untouched fields and original line endings.
    positions=[]
    start=0
    while start<=len(line):
        end=start
        if line[start:start+1]=='"':
            end+=1
            while end<len(line):
                if line[end]!='"':end+=1
                elif line[end+1:end+2]=='"':end+=2
                else:
                    end+=1
                    break
        else:
            while end<len(line) and line[end]!=',':end+=1
        demand(end==len(line) or line[end]==',','数值列引用不明确，请以整张表格换版。')
        positions.append((start,end))
        start=end+1
    demand(0<=column<len(positions),'未找到数值列。')
    lo,hi=positions[column]
    before=next(csv.reader([line],strict=True))
    if line[lo:lo+1]=='"':lo+=1;hi-=1
    out=line[:lo]+new+line[hi:]
    before[column]=new
    demand(next(csv.reader([out],strict=True))==before,'改值后其他字段变化，操作已停止。')
    return out


def replace_values(tables,summary,edits):
    demand(type(edits) is list and 1<=len(edits)<=100,'请选取 1 至 100 项表格数值。')
    targets={(row['file'],row['row']):row for row in summary['rows'] if row['kind']=='parameter' and 'valueColumn' in row}
    touched=set();changes={};notes=[]
    for upd in edits:
        demand(type(upd) is dict and type(upd.get('file')) is str and type(upd.get('row')) is int,'请选择有效来源行。')
        f,row=upd['file'],upd['row']
        cell=targets.get((f,row))
        demand(cell and (f,row) not in touched and cell['key']==upd.get('key'),'存在重复、失效或不可编辑的来源行。')
        new=upd.get('value')
        demand(type(new) is str and re.fullmatch(r'-?(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,14})?',new),
               '请输入十进制数值，符号和精度应符合原表要求。')
        touched.add((f,row))
        if f not in changes:changes[f]=re.split(r'(\r\n|\n|\r)',tables[f].decode('utf8'))
        lines=changes[f]
        pos=(row-1)*2
        demand(2<=pos<len(lines),'登记表行号不匹配。')
        lines[pos]=_cell(lines[pos],cell['valueColumn'],new)
        notes.append(dict(file=f,row=row,key=cell['key'],before=cell['value'],after=new,unit=cell['unit']))
    return {**tables,**{f:''.join(lines).encode('utf8') for f,lines in changes.items()}},notes


def parameter_source(raw,changes):
    # Keep model edits and the supporting schedule transactionally aligned.
    rows=generate(raw_tables(raw))['summary']['rows']
    by={}
    for item in rows:
        if item.get('kind')=='parameter' and 'valueColumn' in item:
            by.setdefault(item['key'],[]).append(item)
    demand(len(changes)<=100 and all(len(by.get(k,[]))==1 for k in changes),
           '每项改动都需唯一对应来源行。多来源声明请在工程表格中同时修订。')
    return dict(edits=[dict(file=by[k][0]['file'],row=by[k][0]['row'],key=k,value=v) for k,v in changes.items()])


def same_scope(before,after):
    old=before['summary']['context'];new=after['summary']['context']
    return all(new.get(k)==old.get(k) for k in ('system','configuration','condition','basis'))


def related_rules(before,after):
    # A manual supplement may only add a rule. Returning to an earlier version
    # may remove that supplement. The original project policy is always checked.
    if before['rules']==after['rules']:return True
    def signature(item):
        return {fingerprint(v) for v in item['rules']}
    for a,b in ((before,after),(after,before)):
        added=set(b['files'])-set(a['files'])
        if added and all(n.startswith(SUPPLEMENT) for n in added) and signature(a)<=signature(b):
            return True
    return False


def recorded_inputs(raw):
    additions=[]
    for name in sorted(raw):
        if not name.startswith(SUPPLEMENT) or not name.endswith('.csv'):continue
        proof=name[:-4]+'.json'
        demand(proof in raw and len(raw[proof])<4096,'缺少补录依据，请从原版本恢复。')
        item=json.loads(raw[proof])
        demand(type(item) is dict and item.get('kind')=='manual-register/1' and item.get('file')==name
               and all(isinstance(item.get(k),str) for k in ('connection','basis','initialDigest','key')),
               '补录依据无效，请从原版本恢复。')
        additions.append(dict(file=name,connection=title(item['connection'],160),basis=title(item['basis'],160),
                              key=item['key'][:640],original=digest(raw[name])==item['initialDigest']))
    return additions


def supplement(raw,fields):
    """A person may supply a missing design declaration, never an inferred physical observation."""
    from .register_study import study
    demand(type(fields) is dict and set(fields)=={'connection','known','value','unit','basis'},
           '请选择当前版本中缺失的一侧并注明依据。')
    base=generate(raw_tables(raw))
    demand(all(raw.get(k)==base['files'][k] for k in (MODEL,INDEX)),'原表与模型不一致，请先按表格复核。')
    scope=base['summary']['context']
    demand(scope['basis']=='设计','手工补录仅用于设计声明，实测或实装资料请另行导入。')
    candidates=[]
    for row in study(base['summary'],True)['rows']:
        if row['status']!='unverified' or fields['connection']!=row['connection']:continue
        known=row['leftSource'] or row['rightSource']
        if known and fields['known']==known['key'] and bool(row['leftSource'])!=bool(row['rightSource']):
            candidates.append((row,'right' if row['leftSource'] else 'left'))
    demand(len(candidates)==1,'该缺项已变化、来源不唯一或不能直接补录，请刷新后重新核对。')
    row,side=candidates[0]
    endpoint=row[side+'Endpoint']
    demand(isinstance(fields['basis'],str) and fields['basis'].strip(),'补录须填写资料来源或明确的演练假设依据。')
    unit=fields['unit'];value=fields['value'];basis=title(fields['basis'],160)
    if row['domain']=='software':
        demand(unit==(row['leftSource'] or row['rightSource'])['unit'],'位宽补录请沿用对端的单位标记，便于执行同单位判据。')
    demand(unit in row[side+'Units'] and type(value) is str and
           re.fullmatch(r'-?(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,14})?',value),'请核对所选单位和十进制数值。')
    f=io.StringIO(newline='')
    writer=csv.writer(f,lineterminator='\r\n')
    writer.writerow('系统编号,设计版本,构型,工况,依据类型,设备编码,端口,连接编号,参数,数值,单位'.split(','))
    writer.writerow([*(scope[k] for k in ('system','revision','configuration','condition','basis')),
        endpoint['object_id'],endpoint['terminal'],'',row[side+'Property'],value,unit])
    tables=raw_tables(raw)
    demand(len(tables)<20,'登记表数量已达上限，请先整理资料并另建基线。')
    name=next((SUPPLEMENT+f'input-{i:02d}' for i in range(1,251)
               if not any((SUPPLEMENT+f'input-{i:02d}'+ext).casefold() in {n.casefold() for n in raw}
                          for ext in ('.csv','.json'))),None)
    demand(name,'补录资料文件名均已占用。')
    target=name+'.csv'
    tables[target]=f.getvalue().encode('utf-8-sig')
    now=generate(tables)
    demand(related_rules(base,now) and same_scope(base,now),'补录改变已有工程判据，请复核。')
    record,=[r for r in now['summary']['rows'] if r['file']==target]
    demand(record['kind']=='parameter' and record['key'] not in {x['key'] for x in base['summary']['rows']}
           and any(item['connection']==row['connection'] and item[side+'Source'] and
                   item[side+'Source']['key']==record['key'] and item['status'] in ('holds','fails')
                   for item in study(now['summary'],True)['rows']),'没有形成新的可查证配对，请核对对象和单位。')
    note=dict(kind='manual-register/1',basis=basis,connection=row['connection'],file=target,
              key=record['key'],initialDigest=digest(tables[target]))
    after={**raw,**now['files'],name+'.json':json.dumps(note,ensure_ascii=False,sort_keys=True).encode('utf8')}
    safe_set(after)
    return after,dict(rows=[dict(file=target,row=2,key=record['key'],before='未登记',after=value,unit=unit)],
                      changed=[target],generated=MODEL,replacingUnmatched=False,supplement=note)


def change(raw,opts):
    demand(INDEX in raw and MODEL in raw,'请先从登记表建立工程。')
    if 'supplement' in opts:
        demand(len(opts)==1,'补录须单独预演，请先保存或清除其他修改。')
        return supplement(raw,opts['supplement'])
    tables=raw_tables(raw)
    baseline=generate(tables)
    matched=all(raw[k]==baseline['files'][k] for k in (INDEX,MODEL))
    notes=[]
    fields=opts.get('edits')
    if fields is not None:
        demand(matched,'原表与模型不同，请先核对来源并在方案中恢复一致。')
        tables,notes=replace_values(tables,baseline['summary'],fields)
    elif 'files' in opts:
        supplied=opts['files']
        demand(type(supplied) is dict and supplied and supplied.keys()<=tables.keys(),
               '只允许同名登记表换版，修改表格集合请另建基线。')
        tables.update(supplied)
    else:
        demand(opts.get('rebuild') is True,'请选择登记表换版或数值调整。')
    if not matched:
        demand(opts.get('replaceModel') is True,'工程模型与原表不一致，请先明确确认以原表重新生成。')
    updated=generate(tables)
    demand(same_scope(baseline,updated),
           '换版改变了系统、构型、工况或依据类型，请另建工程。')
    # Existing project rules are frozen. Refuse to silently remove or retarget a criterion.
    demand(updated['rules']==baseline['rules'],'变动改变了现有工程判据的对象或覆盖范围，请另建工程。')
    after={**raw,**updated['files']}
    return after,dict(rows=notes,changed=[k for k in tables if after[k]!=raw[k]],
                      generated=MODEL,replacingUnmatched=not matched)

