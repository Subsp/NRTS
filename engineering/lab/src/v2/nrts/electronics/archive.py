"""Reversible materialization of an experiment-only EPRO2, with three field classes.
The application never grants a model access to a path, approval, save or publish tool."""
from __future__ import annotations
from collections import Counter
import copy
import io
import json
from pathlib import Path
import zipfile
import re

from ..kernel import digest,packed,require
from ..sources import native_reader
from .evidence import fingerprint,decode
from .route import POSITION, Board, diffs


def verified_netlist(result,evidence):
    parts=result.get("netlist",{}).get("components")
    expected=evidence["parts"]
    require(isinstance(parts,dict) and len(parts)==len(expected)>0,'eda.netlist_missing','component count')
    pins={}
    channels={}
    for key,item in parts.items():
        props=item['props']
        name=props['Designator']
        require(name in expected and key==props['Unique ID']==expected[name]['occurrence'] and
                props['Device']==expected[name]['device'] and props['Value']==expected[name]['value'],
                'eda.netlist_identity',name)
        channels[key]=props.get("Channel ID")
        for num,rec in item['pinInfoMap'].items():
            require(num==rec['number'] and (name,num) not in pins,'eda.netlist_pin','ambiguous pin')
            pins[name,num]=rec['net']
    actual={(p["ref"],p["pin"]):p["net"] for p in evidence['endpoints']}
    delta=[dict(ref=k[0],pin=k[1],expected=actual.get(k),net=pins.get(k))for k in sorted(actual.keys()|pins.keys())
           if k not in actual or k not in pins or pins[k]!=actual[k]]
    return dict(size=len(pins),delta=delta,channels=channels,endpointHash=fingerprint(sorted((a,b,c)for (a,b),c in pins.items())))


def grouped_nets(text,evidence):
    """Second native exporter. Read explicit Protel2 net blocks separately from pin maps."""
    require(isinstance(text,str) and text.startswith("PROTEL NETLIST 2.0"),'eda.grouped_missing','Protel2')
    lines=[l.strip()for l in text.splitlines()if l.strip()]
    groups={}
    pins=set()
    require(lines.count('(')==lines.count(')')==len(evidence['networks'])>0,'eda.grouped_nets','blocks')
    for i,v in enumerate(lines):
        if v!='(':
            continue
        k=lines[i+1]
        require(k and k not in groups,'eda.grouped_nets','duplicate network')
        members=[]
        for row in lines[i+2:lines.index(')',i+2)]:
            pin=row.split()[0]
            require(re.fullmatch('[A-Z]+[0-9]+-[0-9A-Za-z]+',pin) and pin not in pins,
                    'eda.grouped_nets','unknown or duplicated pin')
            members.append(pin.replace('-','.'))
            pins.add(pin)
        groups[k]=sorted(members)
    require(groups==evidence['networks'],'eda.grouped_nets','membership mismatch')
    return dict(nets=len(groups),assignments=len(pins),hash=fingerprint(groups))


def check_run(receipt,evidence,phase='drc'):
    require(receipt['state']=='ready' and len(receipt['results'])==2 and
            [x['op'] for x in receipt['commands']]==['open','invoke','session'] and
            all(x['ok'] is True for x in receipt['commands']),'eda.session','invalid receipt')
    pcb,sch=receipt['results']
    require(pcb.get("kind")=='pcb' and sch.get('kind')=='sch' and 'error' not in pcb and 'error' not in sch and
            pcb.get("uuid")==evidence["pcb"] and sorted(pcb['refs'])==sorted(evidence['parts']) and
            pcb['lines']>0,'eda.wrong_board','project mismatch')
    # getAllNets displays uppercase. Both exported pin maps below must still match exactly.
    labels=list(evidence["networks"])
    upper={v.upper():v for v in labels}
    require(len(upper)==len(labels) and (sorted(pcb["nets"])==sorted(labels) or
            sorted(pcb["nets"])==sorted(upper)),'eda.net_case','ambiguous or missing display net')
    report=pcb[phase]
    require(report['state'] in ('passed','failed') and type(report['failedItems']) is int and report['failedItems']==0
            and type(report['totalCount']) is int and report['totalCount']==len(report['violations'])
            and ((report['state']=='passed')==(report['totalCount']==0)) and bool(report.get('checkedAt')),
            'eda.incomplete','incomplete or inconsistent board report')
    require({p['id'] for p in sch["pages"]}=={p['pageId'] for p in evidence['parts'].values()} and
            sorted((key,val)for row in sch['pages']for key,val in row['parts'])==
            sorted((key,p['value'])for key,p in evidence['parts'].items()) and isinstance(sch['drc'],list),
            "eda.wrong_schematic","pages or values")
    left,right=[verified_netlist(r,evidence) for r in (pcb,sch)]
    channel_diffs=sum(left['channels'][k]!=v for k,v in right['channels'].items())
    errors=Counter((r['type']for r in sch['drc']))
    require(set(errors)<={'warn','error','fatalError'},'eda.check','unexpected issue level')
    return dict(state=report['state'],client=receipt['client'],checkedAt=report['checkedAt'],
        count=report['totalCount'],failedItems=report['failedItems'],
        grouped=[grouped_nets(x['grouped'],evidence) for x in (pcb,sch) if 'grouped' in x],
        categories=dict(Counter(x['errorType']for x in report['violations'])),
        rules=dict(Counter(x['ruleName']or x['errorType'] for x in report['violations'])),
        layoutId=pcb['uuid'],violations=report['violations'],lineCount=pcb['lines'],ratlines=pcb.get('ratlines'),
        schematic=dict(errors=errors['error']+errors['fatalError'],warnings=errors['warn'],
          pages=len(sch['pages']),counts=dict(Counter(r['rule'] for r in sch['drc'])),findings=sch['drc']),
        pinDelta=len(left['delta'])+len(right['delta']),channelDelta=channel_diffs,
        pinCount=left['size'],pinHashes=[left['endpointHash'],right['endpointHash']],
        displayNames={n:upper[n] for n in pcb['nets'] if n not in labels},
        comparator=receipt.get('audit',{}),snapshot=fingerprint(receipt['source']),
        readback=fingerprint(receipt['readback']),evidence=fingerprint(receipt))


def project_channels(board,receipt,evidence):
    status=check_run(receipt,evidence)
    require(status['pinDelta']==0 and status['count']==1 and status["categories"]=={"Netlist Error":1} and
            status['channelDelta']>0,"eda.channel_scope","not an isolated channel hypothesis")
    before,after=[verified_netlist(r,evidence)['channels'] for r in receipt['results']]
    require(len(set(after.values()))==len(after) and all(re.fullmatch(r"\$\d+I\d+",v)for v in after.values()),
            'eda.channel_pattern','ambiguous channel paths')
    changes={}
    for (kind,k),(_,value) in board.rows.items():
        if kind!='COMPONENT':
            continue
        unique=value['attrs']['Unique ID']
        require(before[unique]==value["attrs"].get('Channel ID'),"eda.stale_channel",unique)
        if before[unique]!=after[unique]:
            require(before[unique]=='','eda.existing_channel',k)
            changes[k]=after[unique]
    require(len(changes)==status['channelDelta'],'eda.channels','count')
    return changes


def route_delta(original,routed,plan):
    require(plan['before']==original.checksum and plan['after']==routed.checksum,'eda.stale_geometry','plan source')
    diff=diffs(original.records,routed.records)
    require(diff==plan['delta'] and set(diff['counts'])=={'PCB.LINE'} and
            {(i['key'],f) for i in diff['changes'] for f in i['fields']}==
            {(i['primitive'],i['field'])for i in plan['operations']},'eda.delta','unauthorised trial difference')
    for op in plan['operations']:
        k,f=op['primitive'],op['field']
        require(f in POSITION and not original.lines[k]['locked'] and
                original.lines[k][f]==op['before'] and routed.lines[k][f]==op['after'],'eda.line_value',k)


def serial(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()


def materialize(source,source_hash,imported,rebuilt,routed,plan,channels):
    """Retain source lines verbatim except selected numeric endpoints, empty channel
    paths and the editor-produced filled polygon. Only accept a compact source log."""
    require(digest(source)==source_hash and imported.uid==rebuilt.uid==routed.uid,'eda.source_changed','archive')
    route_delta(rebuilt,routed,plan)
    for obj in (imported,rebuilt,routed):
        require(obj.checksum==digest(obj.path.read_bytes()),'eda.stale','changed board')
    d=diffs(imported.records,rebuilt.records)
    require(set(d['counts'])<={'SYMBOL.DOCHEAD','FOOTPRINT.DOCHEAD','DEVICE.DOCHEAD','PCB.DOCHEAD','PCB.POURED','PCB.PRIMITIVE'}
            and d['counts'].get('PCB.POURED')==1,"eda.rebuild","unexpected fields")
    stream=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(source)) as z:
        require(len(z.namelist())==2 and z.namelist().count('project2.json')==1 and
                sum(x.file_size for x in z.infolist())<64*1024**2,"eda.archive","only compact design archives")
        member,=[x for x in z.namelist()if x.endswith('.epru')]
        require('/' not in member and '\\' not in member,'eda.member','unexpected member')
        lines=z.read(member).splitlines(keepends=True)
        delta=[]
        active=False
        seen=set()
        targets={o['primitive'] for o in plan['operations']}
        for n,line in enumerate(lines,1):
            raw=line.rstrip(b'\r\n')
            head,body=raw.split(b'||',1)
            h=decode(head)
            value=decode(body.removesuffix(b'|'))
            kind,key=h['type'],h.get('id')
            if kind=='DOCHEAD':
                active=value['docType']=='PCB' and value['uuid']==imported.uid
                continue
            if not active:
                continue
            require((kind,key) not in seen and imported.rows[kind,key][1]==value,"eda.import_drift",[kind,key])
            seen.add((kind,key))
            after=copy.deepcopy(value)
            path=[]
            if kind=='POURED':
                after=copy.deepcopy(rebuilt.rows[kind,key][1])
                require(isinstance(after.get('pourFill'),list) and after['pourFill'] and
                        set(after)==set(value)=={'pourFill'},'eda.fill','missing copper')
                # A native rebuild allocates a fresh random island identifier. Keep the one
                # existing ID only for an unambiguous single island of the same ground plane.
                old,=value['pourFill']
                new,=after['pourFill']
                require(old['fill']==new['fill']==True and old['strokeWidth']==new['strokeWidth']
                         and old.keys()==new.keys()=={'id','fill','strokeWidth','path'},'eda.islands','ambiguous fill')
                new['id']=old['id']
                path=['pourFill']
            elif kind=='LINE' and key in targets:
                after=routed.lines[key]
                path=[f for f in POSITION if value[f]!=after[f]]
                require(path and {k:v for k,v in after.items() if k not in path}==
                        {k:v for k,v in value.items() if k not in path},'eda.frozen_line',key)
            elif kind=='COMPONENT' and key in channels:
                require(value['attrs']['Channel ID']=='' and bool(re.fullmatch(r'\$\d+I\d+',channels[key])),
                        'eda.channel',key)
                after['attrs']['Channel ID']=channels[key]
                path=['attrs.Channel ID']
            if not path:
                continue
            if kind=='LINE':
                new_body=body
                for f in path:
                    new_body,count=re.subn(rb'("'+f.encode()+rb'"\s*:\s*)([-+0-9.eE]+)',
                                           lambda m:m[1]+serial(after[f]),new_body)
                    require(count==1,'eda.field','not unique')
            elif kind=='COMPONENT':
                require(body.count(b'"Channel ID":""')==1,'eda.channel','unexpected serialization')
                new_body=body.replace(b'"Channel ID":""',b'"Channel ID":'+serial(channels[key]))
            else:
                new_body=serial(after)+(b'|' if body.endswith(b'|') else b'')
            require(decode(new_body.removesuffix(b'|'))==after,'eda.mutation',n)
            def values(record):
                if kind=='POURED':
                    return {'pourFill':fingerprint(record['pourFill'])}
                if kind=='COMPONENT':
                    return {'attrs.Channel ID':record['attrs']['Channel ID']}
                return {k:record[k]for k in path}
            lines[n-1]=head+b'||'+new_body+line[len(raw):]
            delta.append(dict(member=member,line=n,primitive=key,kind=kind,fields=path,before=values(value),after=values(after),
                              beforeHash=digest(line),afterHash=digest(lines[n-1])))
        counts=dict(Counter(op['kind'] for op in delta))
        require(counts==dict(LINE=len(targets),COMPONENT=len(channels),POURED=1)
                and len(seen)==len(imported.rows)-1,'eda.coverage','record count')
        with zipfile.ZipFile(stream,'w') as dest:
            dest.comment=z.comment
            for entry in z.infolist():
                dest.writestr(copy.copy(entry),b''.join(lines) if entry.filename==member else z.read(entry))
    output=stream.getvalue()
    with zipfile.ZipFile(io.BytesIO(source)) as a,zipfile.ZipFile(io.BytesIO(output)) as b:
        require(not b.testzip() and a.namelist()==b.namelist() and a.read('project2.json')==b.read('project2.json'),
                'eda.manifest','package')
        changes=[i for i,(l,r) in enumerate(zip(a.read(member).splitlines(keepends=True),b.read(member).splitlines(keepends=True),strict=True),1) if l!=r]
        require(changes==[x['line']for x in delta],'eda.unexpected_lines','readback')
    return output,dict(source=source_hash,candidate=digest(output),counts=counts,changed=delta,
                       sourceRows=len(lines),unchanged=len(lines)-len(delta),member=member)


def check_roundtrip(before,after,delta):
    require(digest(before)==delta['source'] and digest(after)==delta['candidate'],'eda.candidate_hash','different archive')
    reader=native_reader()
    def material(data):
        f=reader.parse(data,'local','design.epro2')
        refs={e['id']:e['nativeKey'] for e in f['entities']}
        require(not f['issues'],'eda.unresolved_issue','candidate')
        return dict(entities=sorted((e["kind"],e["nativeKey"],e.get('designator'),e.get('terminalLabel'),e.get('name'))
                         for e in f['entities']),
                    facts=sorted((r['predicate'],refs[r['subjectRef']],refs.get(r['objectRef'],['snapshot']))
                         for r in f['facts']))
    first,second=material(before),material(after)
    require(first==second,'eda.topology_changed','native projection')
    with zipfile.ZipFile(io.BytesIO(before)) as a,zipfile.ZipFile(io.BytesIO(after)) as b:
        key=delta["member"]
        raw=a.read(key).splitlines(keepends=True)
        restored=b.read(key).splitlines(keepends=True)
        for i in delta['changed']:
            pos=i['line']-1
            require(digest(restored[pos])==i['afterHash'] and digest(raw[pos])==i['beforeHash'],'eda.inverse','stale')
            restored[pos]=raw[pos]
        require(b''.join(restored)==a.read(key),'eda.inverse','unexpected bytes')
    return dict(entities=len(first['entities']),facts=len(first['facts']),projectionHash=fingerprint(first),
                recordStreamRestored=True,sourceArchiveHash=digest(before),candidateArchiveHash=digest(after))
