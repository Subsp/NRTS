"""Render a local, standalone report. No analytics or network calls. All values come from the study."""
from pathlib import Path
import sys,json,math,html,collections,base64,gzip,re,csv,io,hashlib
from collections import Counter,defaultdict
from nrts.unified_drc.model import read
from nrts.unified_drc.catalog import restored
from nrts.unified_drc.exchange import issue_measures
from nrts.unified_drc.explain import evaluate_set,report
from nrts.electronics.evidence import fingerprint
from nrts.kernel import require
HERE=Path(__file__).resolve().parent
def compact(data):return json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def safe(data):return compact(data).replace('<',r'\u003c').replace('\u2028',r'\u2028').replace('\u2029',r'\u2029')
def text(path,s):path.parent.mkdir(exist_ok=True,parents=True);path.write_bytes(s.encode('utf-8'))
def csvout(dest,header,items):
    with dest.open('w',encoding='utf-8-sig',newline='')as f:
        c=csv.writer(f);c.writerow(header)
        for row in items:
            c.writerow([("'"+v)if isinstance(v,str)and v.lstrip().startswith(('=','+','@','-'))else v for v in row])
def store(item):
    return base64.b64encode(gzip.compress(compact(item).encode('utf8'),compresslevel=6,mtime=0)).decode('ascii')
def bundle(t,trial,preview):
    z=read(t/'audit.json')
    c=read(t/'indices/circuits.json');a=read(t/'data/circuit/spice.json')
    source=read(t/'data/circuit/binding.json')
    m=read(t/'indices/metrology.json')
    stages=[read(t/f'indices/stages/{q}.json')for q in ('Source','Repour','Route','Candidate')]
    agent=read(t/'indices/trial.json')
    entry=read(t/'indices/manager.json')
    exp=read(t/'indices/roundtrip.json')
    e=trial/'evidence';delta=read(e/'delta.json')
    fixed=read(e/'board.json');r=read(e/'reports.json')
    projectRows=[];documents={};rawData={};diffs=[];full=[];allDefinitions=[];recap=[]
    sheet_rules={v['id']:v for v in m['sheetRules']}
    csvdir=preview/'表格';csvdir.mkdir(exist_ok=True,parents=True)
    arithmetic=evaluate_set(t)
    rollup=report(arithmetic)
    require(rollup['evaluated']==z['summary']['checked'] and rollup['satisfied']==z['summary']['passed'],'panel.checks',rollup)
    def assertions():
        for file,key,law,line,args,ok,domain,meta,tool,receiver in arithmetic['rows']:
            ref=arithmetic['files'][file]
            terms=' | '.join(f"{name} = {path} = {raw}"+(f" [{unit}]"if unit else '')+f' (L{index})' for name,path,raw,unit,index in args)
            yield [ref[0],line,ref[1]+'::'+key,domain,law,arithmetic['laws'][law],terms,tool,receiver,'满足'if ok else'触发',compact(meta)]
    csvout(csvdir/'断言与实参.csv',['模型相对路径','行号','限定名称','用途','判据','关系式','形参、属性、值及属性来源行','第一工具','第二工具','十进制复算','来源索引'],assertions())
    proof=store(arithmetic)
    del arithmetic
    for f in sorted((t/'indices').glob('case-*.json')):
        case=read(f);num=case['sample'];path='native/'+f.stem
        card=dict(n=num,name=case['name'],layouts=0,parents=0,pages=0,board=0,sheet=0,errors=0,definitions=0,selectors=0,
           sha=case['source'],docs=[],scope=case['scope'])
        for d in case['documents']:
            did=d['id'];pcb=d['kind']=='pcb';card['docs'].append(did)
            items=restored(t,path,d,'Finding')
            rules=restored(t,path,d,'Rule')
            require(len(items)==d['count'],'panel.rows',did)
            for field in ('definitions','selectors','pages'):card[field]+=d[field]
            card['layouts'if pcb else'parents']+=1
            card['board'if pcb else'sheet']+=len(items)
            if not pcb:card['errors']+=sum(r.get('type')!='warn'for r in items)
            shapes={};dimensions=defaultdict(list)
            aux=sheet_rules.get(did,{})
            if pcb:
                geo=read(t/'data/metrology'/(did+'.json'))
                for pos,v in enumerate(geo['sizes']):
                    dimensions[v['index']].append([v['feature'],v['observed'],v['lower'],v.get('upper'),pos])
                for pos,v in enumerate(a for a in geo['geometry'] if a['minimum']>0):
                    shapes[v['index']]=[v['observed'],v['native'],v['minimum'],v['ok'],v['delta'],pos]
                    if v['ok']is True:
                        diffs.append([did,v['index'],v['record'],v['kind'],v['objects'][0][1],v['objects'][1][1],
                           round(v['native']*.0254,8),round(v['observed']*.0254,8),round(v['minimum']*.0254,8),v['rule']])
            uid=d['document']
            ranges={lab:[[k['first'],k['last'],k['file']]for k in d['ranges']if k['kind']==lab]for lab in ('Rule','Finding')}
            packed_issues=[]
            for i,q in enumerate(items):
                if pcb:
                    typ=q['errorType'];severity='violation';rule=q.get('ruleName','');numid=q['globalIndex']
                    key=q.get('obj1','');other=q.get('obj2','')
                else:
                    typ=q['rule'];severity=q['type'];rule=typ;numid='S'+str(i+1)
                    key=','.join(v.get('primitiveId','')for v in q.get('primitives',[]));other=''
                model=next(el[2]for el in ranges['Finding']if el[0]<=i<=el[1])
                met='metrology/'+f.stem+'/'+did
                measures=dimensions.get(i,[])
                dims=' | '.join(f"{met}Selected{a[4]//115:04d}.sysml#tested{a[4]:05d}" for a in measures)
                geo_ref=f"{met}Geometry{shapes[i][5]//185:04d}.sysml#pair{shapes[i][5]:05d}" if i in shapes else ''
                full.append([num,did,d['name'],uid,i,numid,typ,rule,severity,key,other,q.get('minDistance',''),
                    q.get('clearance',''),shapes.get(i,[''])[0],issue_measures(q),path+'/'+model+'.sysml',f'data{i:05}',dims,geo_ref])
                packed_issues.append(q)
            for i,q in enumerate(rules):
                model=next(el[2]for el in ranges['Rule']if el[0]<=i<=el[1])
                allDefinitions.append([num,did,d['name'],q['type'],q['key'],q['line'],path+'/'+model+'.sysml',f'data{i:05}'])
            documents[did]=dict(id=did,n=num,uid=uid,kind=d['kind'],name=d['name'],count=d['count'],pages=d['pages'],
              groups=d['groups'],definitions=d['definitions'],selectors=d['selectors'],files=ranges,path=path,
              types=d['types'],ruleNames=[q['key']for q in rules],selection=d['selection'])
            documents[did]['sheetRule']=aux.get('model')
            documents[did]['sheetCount']=len(aux.get('definitions',[]))
            rawData[did]=store(dict(issues=packed_issues,rules=rules or aux.get('definitions',[]),geometry=shapes,dimensions=dimensions))
        projectRows.append(card)
        recap.append([num,card['name'],card['layouts'],card['parents'],card['pages'],card['board'],card['sheet'],card['errors'],card['definitions'],card['selectors'],card['sha']])
    for row in m['sheetRules']:
        for i,rule in enumerate(row['definitions']):
            allDefinitions.append([row['sample'],row['id'],documents[row['id']]['name'],'SCH_RULE',rule['key'],rule['line'],row['model'],f'data{i:05}'])
    csvout(csvdir/'工程清单.csv',['编号','工程','板图','原理图组','图页','板级违规','原理图记录','其中错误及致命错误','板级规则','选择器','原件指纹'],recap)
    csvout(csvdir/'全部原生记录.csv',['工程编号','模型前缀','文档','文档标识','行序号从零开始','记录号','类别','命中规则','严重度','对象一','对象二','原生间距','原生限值','独立复算密耳','首次分流','模型相对路径','模型对象','尺寸断言及对象','几何复算及对象'],full)
    csvout(csvdir/'规则与选择器.csv',['工程编号','文档','名称','类型','键','归档行号','模型相对路径','对象名'],allDefinitions)
    csvout(csvdir/'原生报警而独立复算未越限.csv',['文档','序号','记录号','对象类型','对象一','对象二','原生值毫米','独立值毫米','下限毫米','原生命中规则'],diffs)
    flex=read(t/'data/physical/fpc.json');extra=[]
    for row in flex['rows']+flex['sizes']:
        if row['ok']or row.get('record'):continue
        extra.append([row['kind'],','.join(q[1]for q in row['objects']),','.join(row['net']),row['layer'],
              round(row['observed']*.0254,9),round(row['minimum']*.0254,9),round((row['minimum']-row['observed'])*25.4,7)])
    csvout(csvdir/'排线板独立复算额外检出.csv',['类型','对象','网络','图层','实算毫米','限值毫米','差额微米'],extra)
    observed=[v for v in flex['sizes'] if v['kind']=='Track']
    layout=[dict(id=v['objects'][0][1],width=v['observed'],**flex['geometry']['Track:'+v['objects'][0][1]])for v in observed]
    masks=[]
    for info in exp['stages']:
        b=read(t/('data/roundtrip/'+info['label']+'.json'));require(b['predicted']==b['actual'],'panel.width','objects')
        masks.append(b['actual'])
    results=[]
    for f,rows in c['records'].items():
        for row in rows:results.append([f,row['name'],'满足' if row['ok']else'触发约束',len(row['assertions']),','.join(row['failed'])])
    csvout(csvdir/'电路用例.csv',['类别','用例','判定','断言数','触发断言'],results)
    csvout(csvdir/'探头阻容扫描.csv',['标称串阻欧姆','工况','串阻欧姆','下拉欧姆','电容纳法','输出伏特','稳态损失百分比','仿真时间常数微秒','解析时间常数微秒','保守上界微秒'],
        [[o['nominal'],o['corner'],o['series'],o['shunt'],round(o['cap']*1e9,3),o['voltage'],o['loss']*100,o['tau']*1e6,o['analytic']*1e6,o['bound']*1e6]for o in a['soil']])
    csvout(csvdir/'测力采集读回.csv',['用例','仿真毫伏','共模伏特','预期码','实际码','时钟数','最高高电平纳秒','最低低电平纳秒','取样偏移纳秒','失败判据'],
        [[o['name'],o['input']*1e3,o['common'],o['signed'],o['observed']['readback'],o['observed']['clocks'],o['observed']['highMax'],
          o['observed']['low'],o['observed']['sample'],','.join(o['failed'])]for o in c['records']['mixed']])
    cases=read(e/'cases.json')
    reports=[]
    for meta in stages:
        label=meta['label'];rep=r[label]
        reports.append(dict(name=label,count=rep['count'],rat=rep['ratlines']['count'],empty=rep['channelDelta'],metrics=meta['metrics'],
            pins=rep['pinCount'],rules=rep['rules'],categories=rep['categories'],model=meta['pcb']['id']+'Index.sysml',hash=meta['archive'],
            stamp=rep['checkedAt'],warnings=rep['schematic']['warnings'],checked=meta['verification']['checked']))
    pins=read(t/'data/physical/terminals.json')
    badpins=[v['label']+'.'+v['number']for v in pins['pins'] if not v['wires']]
    pre=[]
    for x in (1,2):
        intent=read(t/f'data/intent/attempt{x:02d}.json')
        pre.append(dict(um=intent['micrometres'],ok=intent['eligible'],passed=intent['proof']['passed'],count=intent['proof']['verified']))
    ctl=read(t/'data/physical/probes.json')
    procs=read(t/'indices/physical.json')
    body=dict(audit=z,boards=fixed,stages=reports,projects=projectRows,docs=documents,frames=rawData,proof=proof,rollup=rollup,
        route=[dict(net=q['net'],required=q['requiredMm'],tested=q['tested'],feasible=q['feasible'],choice=q['options'][0],slot=q['slot'])for q in cases],
        preflight=pre,changes=delta['counts'],verified=read(e/'confirmation.json')['counts'],lineGap=read(e/'enumeration.json')['Source']['missing'],
        reference=source,measure=c['records'],limits=c['limits'],bridges=a['bridge'],spiceT=a['timePoints'],spiceF=a['frequencyPoints'],
        aggregate=procs['flex'],flex=layout,masks=masks,roundtrip=exp['stages'],roundFile=exp['model'],roundLine=exp['modelLine'],
        independent=m['counts'],methods=m['engine'],investigations=diffs,additional=extra,probes=ctl,manager=entry,
        faults=dict(grid=procs['terminals']['grid'],pins=badpins,compare=r['Candidate']['comparator']['loaded']['count']),
        gate=[dict(action=q['name'],ok=q['reply']['ok'],stage=q['after'],code=q['reply'].get('error'))for q in agent['actions']],
        verifiers=read(t/'runtime.json'),source=(t/'models/UnifiedRules.sysml').read_text('utf8'))
    require(len(diffs)==304 and len(full)==55290 and len(masks)==3 and len(extra)==135 and len(badpins)==16,
        'panel.evidence',[len(diffs),len(full),len(masks),len(extra),len(badpins)])
    return body

def build(folder,trial,dest):
    dest.mkdir(exist_ok=True,parents=True)
    data=bundle(folder,trial,dest)
    page=(HERE/'index.html').read_text('utf8').replace('/*STYLE*/',(HERE/'style.css').read_text('utf8')+'\n'+(HERE.parents[3]/'v2/nrts/engineering/web/system.css').read_text('utf8')).replace('/*CODE*/',
            '\n'.join((HERE/p).read_text('utf8')for p in ('common.js','layout.js','circuits.js','native.js','insight.js','summary.js','ui.js')))
    require('@@BOOT@@'in page,'panel.build','data slot')
    text(dest/'统一规则工作台.html',page.replace('@@BOOT@@',safe(data)))
    print('saved',dest,round((dest/'统一规则工作台.html').stat().st_size/1e6,2),'MB')
if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
