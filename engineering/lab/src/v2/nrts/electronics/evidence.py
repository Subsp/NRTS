"""Source isolation, scoped native pad memberships, ordered model + table recheck."""
from __future__ import annotations
import collections
import csv
from dataclasses import dataclass
import io
import json
from pathlib import Path
import re
import time

from ..kernel import digest, packed, require
from ..sources import native_reader
from ..native import compile_model

import os
CASE = Path(os.environ.get('NRTS_RAIN_ROOT', Path(__file__).resolve().parents[5] / 'private/rain'))
RAIN = CASE / '工程资料' / 'Rainlily R1.2 四工位台架'
MODEL = CASE / '原生模型' / RAIN.name
CAMERA = Path(os.environ.get('NRTS_CAMERA_ROOT', Path(__file__).resolve().parents[5] / 'private/camera'))
SCOPE = ('系统编号','设计版本','构型','工况','依据类型')
SUPPORT = ('设备表.csv','连接表.csv','成品工程检查.json','台架模型边界.md','机器码台架历史核对.json',
           'control.c.txt','target.c.txt','电脑直连、烧录与联合数据.txt','整机虚拟台架结果.json')


def strict_keys(pairs):
    d = {}
    for key,v in pairs:
        require(key not in d,'eda.duplicate_field',key)
        d[key]=v
    return d


def decode(data):
    return json.loads(data, object_pairs_hook=strict_keys, parse_constant=lambda s: require(False,'eda.number',s))


def fingerprint(obj):
    return digest(packed(obj).encode())


def local_data(folder, pattern):
    root=Path(folder).resolve(strict=True)
    files=sorted(root.glob(pattern))
    require(bool(files),'eda.missing_source',pattern)
    for p in files:
        require(p.is_file() and not p.is_symlink() and p.resolve().parent==root,
                'eda.unsafe_source',p.name)
    return files


def table(data):
    stream=csv.DictReader(io.StringIO(data.decode('utf-8-sig'),newline=''))
    require(stream.fieldnames and len(set(stream.fieldnames))==len(stream.fieldnames),'eda.headers','table')
    rows=[]
    for row in stream:
        require(None not in row and None not in row.values(),'eda.table_shape',stream.line_num)
        rows.append(dict(row,line=stream.line_num))
    require(bool(rows),'eda.empty_table','no data')
    return rows


def by_unique(rows,field):
    keys=[x[field] for x in rows]
    require(len(set(keys))==len(rows) and all(keys),'eda.ambiguous',field)
    return {x[field]:x for x in rows}


def compact(facts):
    kinds=collections.Counter(i['kind'] for i in facts['entities'])
    rels=collections.Counter(i['predicate'] for i in facts['facts'])
    issues=collections.Counter(i['code'] for i in facts['issues'])
    return dict(format=facts['format'],sha256=facts['sha256'],parser=facts["parserVersion"],
                boards=kinds['Board'],sheets=sum(i.get("nativeKind")=="SCH_PAGE" for i in facts['entities']),
                layouts=sum(i.get("nativeKind")=="PCB" for i in facts['entities']),
                placed=sum(i["kind"]=="Component" and i["nativeKey"][0]=="PCB" for i in facts["entities"]),
                pads=kinds['Pad'],owned=rels['componentOwnsPad'],mapped=rels['mapsPinToPad'],
                assigned=rels['padOnNet'],nets=kinds["Net"],issues=dict(issues),issueCount=sum(issues.values()))


def survey(paths):
    """Read all supplied cases. A missing layout, failed parse, and unresolved reference stay distinct."""
    records=[]
    for p in paths:
        row=dict(name=p.name,domain='台架与补光' if CASE in p.parents else '相机',source=p.as_posix())
        t=time.perf_counter()
        try:
            data=p.read_bytes()
            f=native_reader().parse(data,'local-research',p.name)
            row.update(compact(f),bytes=len(data))
            row["state"]="partial" if row["issueCount"] else "no_layout" if not row["layouts"] else "no_membership" if not row["assigned"] else "parsed"
            del data,f
        except Exception as e:
            row.update(state="read_failure",reason=type(e).__name__)
        row['seconds']=round(time.perf_counter()-t,3)
        records.append(row)
    return records


@dataclass
class Basis:
    paths: dict
    data: dict
    hashes: dict
    design: str
    model: dict
    scope: dict
    @classmethod
    def read(cls,folder=RAIN,model=MODEL):
        design,=local_data(folder,'*.epro2')
        paths={p.name:p for pattern in SUPPORT
               for p in local_data(folder,pattern)}
        paths.update({design.name:design})
        paths.update({p.name:p for p in local_data(model,'*.sysml')})
        data={k:p.read_bytes() for k,p in paths.items()}
        hashes={k:digest(v) for k,v in data.items()}
        units={k:v.decode('utf-8-sig') for k,v in data.items() if k.endswith('.sysml')}
        scopes={tuple(row.get(k) for k in SCOPE) for doc in ('连接表.csv','设备表.csv') for row in table(data[doc])}
        require(len(scopes)==1 and all(next(iter(scopes))),'eda.scope','mixed configuration')
        return cls(paths,data,hashes,design.name,units,dict(zip(SCOPE,next(iter(scopes)))))
    def recheck(self):
        require(set(self.paths)==set(self.hashes) and all(digest(p.read_bytes())==self.hashes[k]
               for k,p in self.paths.items()),'source.stale','snapshot')
        require({p.name for p in local_data(next(p.parent for k,p in self.paths.items() if k.endswith('.sysml')),'*.sysml')}==set(self.model),
                'source.stale','model roster')
        require([p.name for p in local_data(self.paths[self.design].parent,'*.epro2')]==[self.design],'source.stale','board roster')

    def investigate(self):
        self.recheck()
        reader=native_reader()
        facts,members=reader.parse_with_members(self.data[self.design],"local",self.design)
        items,info=compile_model(self.model)
        result=crosscheck(self,facts,members,items)
        result['projection']=[dict(key=v['id'],path=v['path'],file=v['file'],kind=v['metaclass'],
            ends=[[items[q]['name']for q in p]for p in v['endPaths']]) for v in items.values()if v["kind"]=='connection']
        result.update(scope=self.scope,summary=compact(facts),files=self.hashes,design=self.design,
                      historical=decode(self.data['成品工程检查.json']),
                      modelSummary=dict(hash=info['modelHash'],items=len(items),links=info['graph']['projectedLinks'],
                            errors=info['errors'],warnings=info['warnings'],rules=len(info['verification']['rules']),
                            verdict=info['verification']['status']))
        self.recheck()
        return result


def crosscheck(basis,facts,members,items):
    reader=native_reader()
    # The full four-way comparison is currently qualified for a single PCB per study.
    pcbs=[i for i in facts['entities'] if i.get('nativeKind')=='PCB']
    require(len(pcbs)==1 and not facts['issues'],'eda.ambiguous_source','require a resolved single layout')
    pcb=pcbs[0]
    byid=by_unique(facts['entities'],'id')
    components=by_unique([e for e in byid.values() if e['kind']=='Component' and e['nativeMemberRef']==pcb['id']],'designator')
    relations=collections.defaultdict(list)
    for f in facts['facts']:
        require(f['artifactSnapshotId']==facts['artifactSnapshotId'] and f['sha256']==facts['sha256']
                and f['validationStatus']=='verified','eda.invalid_fact','snapshot')
        relations[f['predicate'],f['subjectRef']].append(f)
    nets={}
    ends={}
    for ref,component in sorted(components.items()):
        for owns in relations["componentOwnsPad",component['id']]:
            pad=byid[owns['objectRef']]
            label=pad['terminalLabel']
            k=(ref,label)
            require(label and k not in ends and pad["nativeMemberRef"]==pcb["id"],"eda.pad_ambiguous",k)
            claims=relations['padOnNet',pad['id']]
            require(len(claims)<=1,'eda.claims',k)
            net=byid[claims[0]['objectRef']] if claims else None
            if net:
                require(net['nativeMemberRef']==pcb['id'],'eda.cross_board',k)
                nets.setdefault(net['name'],[]).append(ref+'.'+label)
            ends[k]=dict(ref=ref,pin=label,net=net['name'] if net else "",key=pad["nativeKey"],
                  record=pad["source"]["recordId"],line=pad['source']['recordLine'],member=pad['source']['archiveMember'],
                  fact=claims[0]['factId'] if claims else None,id=pad['id'])
    sheet_components=by_unique([e for e in byid.values() if e['kind']=='Component' and e['nativeKey'][0]=='SCH_PAGE'],'designator')
    require(set(sheet_components)==set(components),"eda.component_set","sheet/layout")
    parts={}
    for ref,e in components.items():
        s=sheet_components[ref]
        _,page,instance=s['nativeKey']
        page_doc=members["SCH_PAGE",page]
        def get(doc,instance,name):
            rows=reader.attrs(doc,name).get(instance,[])
            require(len(rows)==1,'eda.attribute',ref+"."+name)
            return rows[0]
        pcb_doc=members["PCB",e['nativeKey'][1]]
        board_instance=e['nativeKey'][2]
        occurrence=pcb_doc.rows["COMPONENT",board_instance].fields["attrs"]["Unique ID"]
        value=get(page_doc,instance,'Value')
        device=get(page_doc,instance,'Device').fields['value']
        require(get(page_doc,instance,'Unique ID').fields['value']==occurrence and
                get(pcb_doc,board_instance,'Device').fields['value']==device,
                'eda.occurrence',ref)
        parts[ref]=dict(occurrence=occurrence,primitive=board_instance,device=device,
                  value=value.fields["value"],sheet=page_doc.title,pageId=page,valueLine=value.line,
                  sheetLine=s['designatorSources'][0]['recordLine'],layoutLine=e['designatorSources'][0]['recordLine'])
    by_unique(list(parts.values()),"occurrence")
    devices=by_unique(table(basis.data['设备表.csv']),'设备编码')
    links=by_unique(table(basis.data['连接表.csv']),'连接编号')
    by_unique(list(devices.values()),'设备名称')
    system=[x for x in items.values() if x['kind']=='connection' and x['file'].startswith('System-')]
    system_by_name=by_unique(system,"name")
    reverse={v['设备名称']:k for k,v in devices.items()}
    require(set(system_by_name)=={'连接 '+k for k in links},'eda.link_set','system/table')
    table_parts=[]
    for ref,dev in devices.items():
        if ref in parts:
            d=parts[ref]
            table_parts.append(dict(ref=ref,device=dev['设备名称'],value=dev['型号'],actual=d['value'],line=dev['line'],
                          matches=dev['型号']==d['value'] and ('型号 '+dev['型号']+' | 设备 '+ref) in {
                              item['name'] for item in items.values() if item['file'].startswith('System-') and item['metaclass']=='PartDefinition'}))
    system_links=[]
    for label,row in links.items():
        item=system_by_name["连接 "+label]
        paths=[[items[q]['name'] for q in p] for p in item['endPaths']]
        actual=[[reverse.get(p[-2]),p[-1]] for p in paths]
        expected=[[row[start+"设备编码"],row[start+"端口"]] for start in ("起点","终点")]
        kind=row["关系类型"]
        ordered=expected==actual
        for p,(code,pin) in zip(paths,expected):
            lineage=[]
            while code:
                require(code in devices and len(lineage)<len(devices),'eda.lineage',label)
                lineage.insert(0,devices[code]['设备名称'])
                code=devices[code]['上级设备编码']
            ordered &= p==lineage+[pin]
        match=ordered and item['metaclass']==('FlowUsage' if kind=='有向流' else 'ConnectionUsage')
        source=basis.model[item["file"]].splitlines()
        line,=[i for i,v in enumerate(source,1) if "'连接 "+label+"'" in v]
        info=dict(name=label,tableLine=row['line'],modelLine=line,element=item['id'],file=item['file'],expected=expected,
                  actual=actual,kind=kind,ordered=ordered,meaning=row['性质'],matches=match,dimension=row['维度'])
        if kind in ('接线','器件内通路'):
            a,b=[ends.get(tuple(x)) for x in expected]
            if not (a and b and a['net'] and b['net']):
                info.update(board=False,reason="unknown")
            elif kind=='器件内通路':
                value=parts[a['ref']]['value']
                ok=(a["ref"]==b["ref"] and a['pin']!=b['pin'] and a["net"]!=b["net"] and
                    f"数值行{parts[a['ref']]['valueLine']} {value} · {a['net']}和{b['net']} ·" in row["资料定位"]
                    and bool(re.fullmatch(r"\d+(?:\.\d+)?[RkMΩ](?: \d+(?:\.\d+)?%)?",value)))
                info.update(board=ok,net=[a['net'],b['net']],pins=[a,b],value=value)
            else:
                proof=reader.same_net(facts,a['id'],b['id'])
                ok=bool(proof and label.split()[-1]==a['net']==b['net'])
                info.update(board=ok,net=[a['net'],b['net']],pins=[a,b])
        else:
            require(kind=='有向流','eda.unsupported_relation',kind)
            info.update(board=None)
        system_links.append(info)
    # Layout has its own file-local IDs. Compare each ordered pad -> named-net triple.
    memberships=[]
    actual_keys=[]
    files={i['file'] for i in items.values() if i['file'].startswith('layout-')}
    require(len(files)==1,"eda.layout_scope","missing or ambiguous")
    for item in items.values():
        if item['file'] not in files or item['kind']!='connection':
            continue
        one,two=[[items[k]['name']for k in q] for q in item['endPaths']]
        require(len(one)==3 and len(two)==2 and one[2]=='contact' and two[1]=='tap' and
                one[0].startswith("Component ") and one[1].startswith("Pad ") and two[0].startswith("Net "),
                'eda.layout_shape',item['id'])
        ref,num,net=[' '.join(label.split()[1:-1])for label in (one[0],one[1],two[0])]
        memberships.append((ref,num,net))
        original=ends.get((ref,num))
        component=components.get(ref)
        if original and component and net in nets:
            valid=(one[0].endswith(' '+fingerprint(component['nativeKey'])[:12])
                   and one[1].endswith(' '+fingerprint(original['key'])[:12])
                   and two[0].endswith(' '+fingerprint([pcb["nativeKey"][1],net])[:12])
                   and item['name']=='Membership '+fingerprint(original['key'])[:16])
            if valid:
                actual_keys.append(dict(path=item['path'],element=item['id'],net=net,ref=ref,pin=num,key=original['key']))
    expected=[(r,t,p['net']) for (r,t),p in ends.items() if p["net"]]
    missing=collections.Counter(expected)-collections.Counter(memberships)
    extra=collections.Counter(memberships)-collections.Counter(expected)
    return dict(pcb=pcb["nativeKey"][1],name=pcb["title"],archiveMember=pcb["source"]["archiveMember"],
                endpoints=[ends[k] for k in sorted(ends)],networks={k:sorted(v)for k,v in sorted(nets.items())},
                parts=parts,tableParts=table_parts,links=system_links,
                membership=dict(expected=len(expected),actual=len(memberships),keyMatches=len(actual_keys),missing=list(missing.elements()),extra=list(extra.elements())),
                modelMap=actual_keys,
                modelFiles=sorted(basis.model),orderedMatches=sum(x['matches']for x in system_links),
                connectionMatches=sum(x['board']==True for x in system_links if x["kind"]=="接线"),
                pathMatches=sum(x['board']==True for x in system_links if x["kind"]=="器件内通路"),
                typeMatches=sum(x['matches'] for x in table_parts))
