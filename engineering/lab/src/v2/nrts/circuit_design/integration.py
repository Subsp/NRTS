"""Narrow file-based handoff for the graphical workbench. All operations are local.
Only a validated request and a new output directory are accepted. No editor instance
or source project location can be supplied by the requester.
"""
from __future__ import annotations
from pathlib import Path
from datetime import datetime,timezone
import sys,os,json,hashlib,contextlib,tempfile,argparse,io,shutil,time,zipfile,traceback,re
from .input import Halt,check,unique_json,exact
from .workflow import generate,describe_error
from .handoff import inspect_packet
from .export import write,portable
from .origin import RAIN
from .system import parse,emit,validate_native
from .bench import simulation
from .audit import audit
from .rules import rulebook
from ..electronics.study import Study,CANDIDATE,TARGET,board_at,NAMES
from ..electronics.bundle import packed_study,inspect_archive
from ..electronics.handoff import export,Receiver,pins
from ..electronics.evidence import Basis,fingerprint,decode
from ..electronics.runtime import Runtime
from ..electronics.client import EXE
from ..kernel import Problem,digest
INPUT='nrts.circuit-run/1.0.0'
OUTPUT='nrts.circuit-result/1.0.0'
BASELINE='c60b95c5762e698c70955e112d755d0ec758ba55be02c340e5c7fbb00c711cb7'
CLIENT='7013b2d969aebed12e0f34108e3af520b39d0e3627306fefe8c23010a158a3e5'
LIBRARY='40f6ad5ea478c1d9905c35d86e7b2d06c4b6c34aac3907aa22b55eda79e369c7'
def now():return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
def serial(v):return json.dumps(v,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def filehash(path):return digest(path.read_bytes())
def file_read(p,size=8*1024**2):
    check(p.is_file()and not p.is_symlink()and p.stat().st_size<=size,'file','文件不存在、过大或包含未经允许的引用。')
    return p.read_bytes()
def document(p):return decode(file_read(p))
def parse_request(data):
    req=unique_json(data)
    check(type(req)is dict and req.get('contract')==INPUT,'request','请求契约版本不匹配。')
    op=req.get('operation')
    if op=='rainlily.route':
        exact(req,['contract','operation','extraUm'],['expectedSource'])
        check(type(req['extraUm'])is int and 0<=req['extraUm']<=100,
              'request','附加余量必须为 0 到 100 的整数，单位为微米。')
    elif op=='adc.verify':
        exact(req,['contract','operation','loadPf'],['adjustPullups','expectedSource'])
        check(type(req['loadPf'])in (int,float) and 1<=req['loadPf']<=1000 and
              type(req.get('adjustPullups',False))is bool,'request','请填写 1 至 1000 皮法的负载和可选的布尔调阻开关。')
    else:raise Halt('request','未知本机电路操作。')
    if 'expectedSource'in req:
        check(type(req['expectedSource'])is str and re.fullmatch('[0-9a-f]{64}',req['expectedSource']),
              'request','来源摘要格式不正确。')
    return req
def new_report():
    return dict(contract=OUTPUT,started=now(),status='error',operation=None,parameters={},source=None,
        checks=dict(boardCounts=[],unconnected=None,pinDelta=None,schematicWarnings=None,
            comparisonRows=None,repeatCounts=[]),changes=[],rules=[],artifacts=dict.fromkeys(
              ['candidate','review','pins','submission','crosswalk']),hashes={},decision='pending-human-review',
        writeAllowed=False,releaseAllowed=False,message='尚未完成本机复核。')
def natcheck(rep):
    return dict(board=rep['count'],unconnected=rep['ratlines']['count'],pinDelta=rep['pinDelta'],
      schematicWarnings=rep['schematic']['warnings'],schematicErrors=rep['schematic']['errors'],
      comparisonRows=rep.get('comparator',{}).get('loaded',{}).get('count'),
      pins=rep['pinCount'],incomplete=rep['failedItems'],channelDelta=rep['channelDelta'])
def rule_summary(group,result):
    return dict(group=group,total=len(result['rules']),satisfied=result['passed'],agreed=result['agreed'],
                failed=[q['id']for q in result['rules']if not q['ok']])
def report_files(out,rep):
    if rep['status']=='error':return
    rep['hashes']={p.relative_to(out).as_posix():filehash(p) for p in sorted(out.rglob('*'))
                  if p.is_file()and p.name not in ('report.json','progress.jsonl')and not p.is_symlink()}
    for p in rep['artifacts'].values():
        if p:check(p in rep['hashes'],'missing','缺少报告内声明的交付文件。')
def read_seed():
    basis=Basis.read();basis.recheck()
    check(fingerprint(basis.hashes)==BASELINE and basis.hashes[basis.design]==TARGET,'stale','登记的原件或支持资料已变化，禁止套用旧版规则。')
    return basis
def set_seed(rep,basis,req):
    h=basis.hashes[basis.design]
    rep['source']=dict(file=basis.design,sha256=h,snapshot=fingerprint(basis.hashes),
          files=len(basis.hashes),unchanged=False,scope=basis.scope)
    check(req.get('expectedSource',h)==h,'stale','指定的原板版本与重新读取的工程不同。')
def verify_seed(rep,basis):
    basis.recheck()
    again=read_seed()
    check(again.hashes==basis.hashes,'stale','本次运行期间原件或附件发生变更。')
    rep['source']['unchanged']=True
def route_run(req,rep,out,tmp,rt,stage):
    stage('ReadSource');basis=read_seed();set_seed(rep,basis,req)
    try:
        check(filehash(EXE)==CLIENT,'client','本机原生编辑器版本已变化。')
        s=Study(tmp/'study',basis,progress=stage)
        prior=s.start();pour=s.repour()
        chk=rep['checks'];chk['boardCounts']=[prior['count'],pour['count']]
        chk.update(natcheck(pour));chk['stages']=['Source','Repour']
        groups=s.search(req['extraUm'])
        text,pre=s.precheck
        write(out,'RoutingIntent.sysml',text);write(out,'preflight.json',pre)
        rep['artifacts'].update(intent='RoutingIntent.sysml',preflight='preflight.json')
        rep['rules'].append(rule_summary('RoutingIntent',pre))
        rep['search']=search_info(groups)
        if not all(g['feasible'] for g in groups) or not pre['eligible']:
            rep.update(status='blocked',message='指定余量下缺少满足试改条件的组合，未写出候选。')
            return
        routed=s.trial();final=s.propose()
        repeat=s.repeat();s.evaluate(rt);s.save()
        stage('Handoff')
        packet=export(s.root,basis)
        frozen=pins(packet)
        receipt=Receiver().inspect(s.root,basis,frozen)
        report=s.reports['Candidate']
        chk.update(natcheck(report))
        chk.update(boardCounts=[s.reports[k]['count'] for k in NAMES],stages=list(NAMES),
           repeatCounts=repeat['counts'],geometry=s.metrics['Candidate']['geometry'],
           grouped=report['grouped'],missingSegments=s.enumeration['Candidate']['missing'])
        rep['rules']+=[rule_summary(k,v) for k,v in s.evaluations.items()]
        rep['changes']=s.plan['operations']
        rep['changeCounts']=s.delta['counts']
        rep['management']=dict(submission=frozen['submission'],snapshot=frozen['snapshot'],
                candidate=frozen['candidate'],links=receipt['links'],checks=receipt['checks'],
                contract=packet.contract,sourceGraph=packet.DesignBasis.sourceGraph,
                configuration=frozen['configuration'],revision=frozen['revision'],condition=frozen['condition'])
        rep['openIssues']=packet.model_dump(mode='json')['VerificationRun']['openIssues']
        payload=packed_study(s.root)
        outputs={CANDIDATE:(s.out/CANDIDATE).read_bytes(),'OpenSysML-review.zip':payload,
            'pins.json':frozen,'submission.json':(s.root/'interface/submission.json').read_bytes(),
            'crosswalk.json':(s.out/'crosswalk.json').read_bytes(),'delta.json':(s.out/'delta.json').read_bytes(),
            'measurements.json':(s.out/'measurements.json').read_bytes(),'reports.json':(s.out/'reports.json').read_bytes()}
        check(digest(outputs[CANDIDATE])==frozen['candidate'],'candidate','输出副本摘要不匹配。')
        s.recheck();verify_seed(rep,basis)
        for n,buf in outputs.items():write(out,n,buf)
        rep['artifacts'].update(candidate=CANDIDATE,review='OpenSysML-review.zip',pins='pins.json',
                   submission='submission.json',crosswalk='crosswalk.json',delta='delta.json',
                   measurements='measurements.json',native='reports.json')
        rep.update(status='candidate',message='试改已重开并复验，保留原理图警告和跨图比较异常，等待人工评审。')
    finally:
        verify_seed(rep,basis)


def search_info(groups):
    return [dict(net=g['net'],requiredMm=g['requiredMm'],initialMm=g['initialMm'],
             extraMm=g['extraMm'],tested=g['tested'],feasible=g['feasible'],exhaustive=g['exhaustive'],
             choice=({key:g['options'][0][key]for key in ('offsetMm','clearanceMm','travelMm')}if g['feasible']else None))for g in groups]

def adc_summary(rep,c,z,native):
    rep['rules']=[dict(group='CircuitEvidence',total=c['checked'],satisfied=c['passed'],
        agreed=c['agreed'],failed=[t['key']for t in c['verdicts']if not t['ok']])]
    rep['checks'].update(measured=z['facts']['U1Bus']['lines'],blockingFailed=c['blockingFailed'],
        diagnosticFailed=c['diagnosticFailed'])
    if native:
        q=native['summary']
        rep['checks'].update(boardCounts=[q['board']],pinDelta=q['mismatches'],pins=native['pins'],
            comparisonRows=native['comparisonRows'],grouped=native['grouped'],unconnected=q['unconnected'],
            schematicFindings=q['schematic'],incomplete=q['unverified'])

def recovery_archive(blob):
    """Read a small local design archive without extracting members to any supplied path."""
    with zipfile.ZipFile(io.BytesIO(blob))as z:
        rows=z.infolist()
        check(1<=len(rows)<=180 and sum(r.file_size for r in rows)<=48*1024**2
            and len(rows)==len({r.filename.casefold()for r in rows})
            and all(r.file_size<=16*1024**2 and r.compress_type in (0,8) and not r.is_dir()
                and not set(r.filename.split('/'))&{'','.','..'}and ':'not in r.filename and '\\'not in r.filename
                for r in rows),'archive','采集板归档成员不完整或超出限制。')
        index=decode(z.read('SHA256SUMS.json'))
        check(set(index)|{'SHA256SUMS.json'}==set(z.namelist()) and 'SHA256SUMS.json'not in index,
              'archive','采集板归档目录与清单不一致。')
        contents={r.filename:z.read(r)for r in rows}
        check(all(digest(contents[n])==h for n,h in index.items()),'archive','采集板归档摘要不同。')
        return contents

def replay_adjustment(req,origin,rep,names,loadfile,src,packet):
    import copy
    from .repair import recheck
    start=copy.deepcopy(origin['design'])
    rep['changes']=[dict(field='U1.loadPf',before=start['buses'][0]['loadPf'],after=req['loadPf'])]
    start['buses'][0]['loadPf']=req['loadPf']
    initial=emit(start)
    if src==initial:
        check(not names.get('before')and packet['predecessor']==SAMPLE_HASH,'revision','初次修订来源不同。')
        return
    check(req.get('adjustPullups')and names.get('before')=='before-repair.zip','revision','实际改动与调阻开关不一致。')
    old=recovery_archive(loadfile(names['before']))
    parent=digest(initial.encode())
    blocked=decode(old['handoff.json'])
    check(old['Circuit.sysml']==initial.encode() and parent==packet['predecessor']==blocked['snapshot']
          and not blocked['candidate']and blocked['predecessor']==SAMPLE_HASH and 'Board.epro2'not in old,
          'revision','调阻前置模型不同。')
    trial=parse(initial)
    original,_=simulation(trial)
    n=sum(1 for q in original['checks']if not q['ok'])
    check(n>0 and n==blocked['blockingFailures']and original['checks']==decode(old['simulation.json'])['checks'],
          'replay','调阻前试验不能复现。')
    plan,points=recheck(dict(design=trial,source=initial,revision=parent,simulate=original))
    check(src==plan['source'],'revision','当前修订与原目标重新求解所得结果不同。')
    rep['beforeRepair']=dict(revision=parent,blocked=n,measured=original['facts']['U1Bus']['lines'])
    rep['toleranceChecks']=points
    rep['changes']+=plan['changes']

def check_summary(rep,previous):
    """Never copy editable summary fields into a fresh verification result."""
    for k in ('parameters','source','rules','checks','management','changes','changeCounts','search','openIssues',
              'beforeRepair','toleranceChecks'):
        check(fingerprint(rep.get(k))==fingerprint(previous.get(k)),'summary',
              '摘要与归档和重新计算的证据不符。请检查 '+k+'。')

def verify_run(root,rep,out,tmp,rt,stage,expected):
    stage('InspectReceipt')
    root=root.resolve(strict=True)
    prior=document(root/'report.json')
    check(prior['contract']==OUTPUT and prior['status']=='candidate' and prior['decision']=='pending-human-review'
          and prior['writeAllowed'] is False and prior['releaseAllowed'] is False,'receipt','仅复核待评审候选。')
    names=prior['artifacts'];hashes=prior['hashes']
    check(type(hashes)is dict and 1<=len(hashes)<=256,'receipt','交接记录不完整。')
    def loadfile(key):
        check(type(key)is str and re.fullmatch(r'[A-Za-z0-9_\-一-鿿.]+(?:/[A-Za-z0-9_\-一-鿿.]+)*',key)
            and not any(e in ('.','..')for e in key.split('/')),'path','非法文件引用。')
        path=root/key
        check(path.resolve().is_relative_to(root),'path','交接文件不在交接根目录。')
        raw=file_read(path,32*1024**2)
        check(digest(raw)==hashes[key],'hash','交接文件摘要已发生变化。',[key])
        return raw
    for k in hashes:loadfile(k)
    req=parse_request(loadfile('request.json'))
    op=req['operation']
    check(prior['operation']==op and prior['contract']==OUTPUT,'receipt','操作类型与请求不同。')
    rep['parameters']={k:v for k,v in req.items()if k not in ('operation','contract')}
    rep['verifies']=op
    check(names['pins']=='pins.json','receipt','缺少预期交接信息。')
    proof=decode(loadfile(names['pins']))
    check(expected is None or expected==proof['submission'],'stale','当前管理端的提交摘要与待复验工程不同。')
    check(digest(loadfile(names['candidate']))==proof['candidate'],'candidate','候选来源不一致。')
    rep['checks']['boardReopenedNow']=True
    if op=='rainlily.route':
        stage('ReadSource')
        basis=read_seed();set_seed(rep,basis,req)
        try:
            stage('Reevaluate')
            locations=dict(candidate=CANDIDATE,review='OpenSysML-review.zip',pins='pins.json',
                submission='submission.json',crosswalk='crosswalk.json',delta='delta.json',
                intent='RoutingIntent.sysml',preflight='preflight.json',measurements='measurements.json',native='reports.json')
            check(names==locations and set(hashes)==set(locations.values())|{'request.json'},
                  'archive','复核包位置或清单异常。')
            r=inspect_archive(root/names['review'],basis,proof,runtime=rt,parent=tmp)
            check(r['submission']==proof['submission'],'receipt','复验提交摘要不同。')
            with zipfile.ZipFile(io.BytesIO(loadfile(names['review'])))as z:
                for key,archive in [('submission','interface/submission.json'),('crosswalk','evidence/crosswalk.json'),
                    ('candidate','evidence/'+CANDIDATE),('delta','evidence/delta.json'),('native','evidence/reports.json'),
                    ('measurements','evidence/measurements.json'),('preflight','evidence/intent/RoutingIntent.json'),
                    ('intent','evidence/intent/RoutingIntent.sysml')]:
                    check(z.getinfo(archive).file_size<=12*1024**2 and z.read(archive)==loadfile(names[key]),
                          'archive','外部文件与归档内容不一致。')
                def item(k):return decode(z.read('evidence/'+k+'.json'))
                p=decode(loadfile(names['submission']))
                check(p['DesignStudy']['extraClearanceMm']==req['extraUm']/1000,'revision','请求的余量与提交不一致。')
                rep['changes']=item('plan')['operations']
                rep['changeCounts']=item('delta')['counts']
                rep['search']=search_info(item('cases'))
                raw=item('reports')
                chk=rep['checks'];chk.update(natcheck(raw['Candidate']))
                chk.update(stages=list(NAMES),boardCounts=[raw[k]['count']for k in NAMES],
                    repeatCounts=p['VerificationRun']['repeatViolationCounts'],grouped=raw['Candidate']['grouped'],
                    missingSegments=item('enumeration')['Candidate']['missing'],geometry=item('measurements')['Candidate']['geometry'])
                rep['openIssues']=p['VerificationRun']['openIssues']
                rep['management']=dict(submission=proof['submission'],snapshot=proof['snapshot'],
                    candidate=proof['candidate'],links=r['links'],checks=r['checks'],
                    contract=p['contract'],sourceGraph=p['DesignBasis']['sourceGraph'],
                    configuration=proof['configuration'],revision=proof['revision'],condition=proof['condition'])
                rep['rules']=[rule_summary('RoutingIntent',item('intent/RoutingIntent'))]+[
                    rule_summary(k,item('checks/'+k))for k in [*('Review'+m for m in NAMES),'InterlockStudy','InputStudy']]
        finally:verify_seed(rep,basis)
    elif op=='adc.verify':
        stage('ReadSource')
        source_dir=Path(os.environ['NRTS_CIRCUIT_SAMPLE'])
        origin=sample_source(source_dir,rep,req)
        directory=root/'project'
        locations=dict(candidate='project/Board.epro2',review='project.zip',pins='pins.json',
            submission='project/handoff.json',crosswalk='project/receiver.json',model='project/Circuit.sysml',
            constraints='project/CircuitEvidence.sysml',board='project/Board.svg',schematic='project/Schematic.svg',
            measurements='project/simulation.json')
        if 'before'in names:locations.update(before='before-repair.zip')
        check(names==locations,'archive','归档路径和交接记录不同。')
        contents=recovery_archive(loadfile(names['review']))
        check(set(hashes)=={'project/'+n for n in contents}|{'project.zip','request.json','pins.json'}|
                ({'before-repair.zip'}if 'before'in names else set()) and
              all(loadfile('project/'+k)==v for k,v in contents.items()),'archive','工程副本与交接归档不同。')
        p=inspect_packet(decode(contents['handoff.json']),directory)
        frozen={k:p[k]for k in ('submission','snapshot','sourceGraph','candidate','condition','revision','configuration')}
        check(frozen==proof,'candidate','本机候选与审核记录不一致。')
        stage('Reevaluate')
        src=contents['Circuit.sysml'].decode('utf8');d=parse(src)
        replay_adjustment(req,origin,rep,names,loadfile,src,p)
        rec=validate_native(src,d,rt);z,_=simulation(d);board=decode(contents['layout.json'])
        geometry=audit(d,board);native=decode(contents['editor.json'])
        check(geometry['ok']and geometry==decode(contents['geometry.json']) and
              z['checks']==decode(contents['simulation.json'])['checks'] and native['archiveHash']==p['candidate'],
              'replay','几何或仿真与原数据不同。')
        from .native_verify import replay_native
        replay_native(directory,d,board,native)
        rules,body,_=rulebook(d,board,geometry,z,native,src,rt)
        check(digest(body.encode())==p['evidenceDigest'] and not rules['blockingFailed'],'replay','规则与候选不符。')
        rep['management']=dict(**frozen,contract=p['contract'],links=len(rec['bindings']),checks=rules['checked'])
        adc_summary(rep,rules,z,native)
        check(origin==read_sample(source_dir),'stale','基础样本发生了变化。')
        rep['source']['unchanged']=True
    else:raise Halt('request','无法复验未知来源的交接包。')
    check_summary(rep,prior)
    rep['checks']['boardReopenedNow']=False
    rep['checks']['boardEvidence']='recorded-native-receipts'
    for k in hashes:loadfile(k)
    check(document(root/'report.json')==prior,'stale','复验期间原报告发生变化。')
    receipt=dict(submission=proof['submission'],verified=True,trustedSubmissionProvided=bool(expected),
                 original=op,candidate=proof['candidate'],sourceUnchanged=rep['source']['unchanged'],
                 boardReopenedNow=False,decision='pending-human-review',writeAllowed=False,releaseAllowed=False)
    write(out,'verification.json',receipt);rep['artifacts'].update(verification='verification.json')
    rep.update(status='verified',message='已重读原件并重算模型和几何。原生检查读取原始回执，本次未再次打开编辑器。')

def main(argv=None):
    ap=argparse.ArgumentParser(allow_abbrev=False)
    group=ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--request',type=Path);group.add_argument('--verify',type=Path)
    ap.add_argument('--expect-submission')
    ap.add_argument('--out',type=Path,required=True)
    opts=ap.parse_args(argv);rep=new_report();folder=None;begin=time.monotonic()
    def stage(s):
        event=dict(at=now(),step=s,elapsedSeconds=round(time.monotonic()-begin,2))
        print(serial(event),file=sys.stderr,flush=True)
        if folder:
            with (folder/'progress.jsonl').open('a',encoding='utf8')as f:f.write(serial(event)+'\n')
    try:
        out=opts.out.resolve()
        check(not out.exists() and not out.is_relative_to(RAIN.parents[2]) and
            not out.is_relative_to(Path(__file__).resolve().parents[1]) and
            (not opts.verify or not out.is_relative_to(opts.verify.resolve())),
            'output','请在原件与运行程序目录外指定全新的独立输出目录。')
        out.mkdir(parents=True,exist_ok=False);folder=out
        if opts.request:
            check(not opts.expect_submission,'request','指定可信摘要仅用于复验。')
            req=parse_request(file_read(opts.request,65536))
            rep.update(operation=req['operation'],parameters={k:v for k,v in req.items()if k not in ('operation','contract')})
            write(out,'request.json',req)
        else:rep['operation']='verify'
        stage('ValidateRuntime')
        with contextlib.redirect_stdout(sys.stderr),tempfile.TemporaryDirectory(prefix='nr-',ignore_cleanup_errors=True)as name:
            tmp=Path(name).resolve()
            os.environ.update(NRTS_STORAGE=str(tmp/'store'),SYSMLV2_CACHE_DIR=str(tmp/'cache'),TEMP=str(tmp),TMP=str(tmp))
            tempfile.tempdir=str(tmp)
            rt=Runtime()
            check(rt.identity['current']['library']==dict(count=94,sha256=LIBRARY),'runtime','建模标准库版本变化。')
            if opts.verify:verify_run(opts.verify,rep,out,tmp,rt,stage,opts.expect_submission)
            elif req['operation']=='rainlily.route':route_run(req,rep,out,tmp,rt,stage)
            else:adc_run(req,rep,out,tmp,rt,stage)
            stage('Finalize')
            if rep['status']!='verified':rep['checks'].update(boardReopenedNow=rep['status']=='candidate' or rep['operation']=='rainlily.route')
            report_files(out,rep)
            if rep['status']=='candidate':
                check(rep['hashes'][rep['artifacts']['candidate']]==rep['management']['candidate'],'candidate','最终字节与证据不同。')
    except Exception as e:
        rep.update(status='error',error=getattr(e,'code',type(e).__name__),message=describe_error(e),
                   artifacts=dict.fromkeys(new_report()['artifacts']),hashes={})
        rep.pop('management',None)
        if os.environ.get('NRTS_CIRCUIT_TRACE')=='1':traceback.print_exc(file=sys.stderr,limit=6)
    rep.update(finished=now(),elapsedSeconds=round(time.monotonic()-begin,3))
    if folder:
        tmpfile=folder/'report.part'
        write(folder,'report.part',serial(rep)+'\n')
        tmpfile.rename(folder/'report.json')
    print(serial(rep),flush=True)
    return {'candidate':0,'verified':0,'blocked':3,'error':2}[rep['status']]


SAMPLE_HASH='933ab053cbbcfbb0b45c9f6644e8727518ed870e50059a15b59b291f5c1f0600'
def read_sample(source_dir):
    raw=file_read(source_dir/'Circuit.sysml')
    check(digest(raw)==SAMPLE_HASH,'stale','采集板基础模型已变动。')
    p=inspect_packet(document(source_dir/'handoff.json'),source_dir)
    check(p['snapshot']==SAMPLE_HASH,'stale','采集板交接版本不同。')
    return dict(source=raw.decode('utf8'),revision=SAMPLE_HASH,design=parse(raw.decode('utf8')),handoff=p)
def sample_source(source_dir,rep,req):
    base=read_sample(source_dir)
    check(req.get('expectedSource',SAMPLE_HASH)==SAMPLE_HASH,'stale','请求的基础修订不同。')
    rep['source']=dict(file='M01/Circuit.sysml',sha256=SAMPLE_HASH,snapshot=SAMPLE_HASH,files=1,
                       unchanged=False,scope='四路模数转换板模型，非 F 盘原工程')
    return base
def adc_run(req,rep,out,tmp,rt,stage):
    import copy
    stage('ReadSource')
    source_dir=Path(os.environ['NRTS_CIRCUIT_SAMPLE'])
    base=sample_source(source_dir,rep,req)
    try:
        d=copy.deepcopy(base['design']);d['buses'][0]['loadPf']=req['loadPf']
        rep['changes'].append(dict(field='U1.loadPf',before=base['design']['buses'][0]['loadPf'],after=req['loadPf']))
        source=emit(d)
        first=tmp/'load'
        data=generate(dest=first,mode='model',base=base,source=source,rt=rt,stage=stage,work=tmp)
        dst=first
        if not data['host']['eligible'] and req.get('adjustPullups',False)and data.get('repairPlan'):
            dst=tmp/'fixed';prior=data
            data=generate(dest=dst,mode='repair',base=prior,rt=rt,stage=stage,work=tmp)
            rep['changes']+=data['receipt']['repair']['changes']
            rep['beforeRepair']=dict(revision=prior['revision'],blocked=prior['checks']['blockingFailed'],
                    measured=prior['simulate']['facts']['U1Bus']['lines'])
            rep['toleranceChecks']=data['receipt']['verification']
            write(out,'before-repair.zip',portable(first))
            rep['artifacts']['before']='before-repair.zip'
        ok=data['host']['eligible'];native=data['native']
        c=data['checks'];adc_summary(rep,c,data['simulate'],native)
        check(read_sample(source_dir)==base,'stale','原始采集板模型版本变化。')
        shutil.copytree(dst,out/'project')
        p=inspect_packet(document(dst/'handoff.json'),dst)
        frozen={k:p[k]for k in ('submission','snapshot','sourceGraph','candidate','condition','revision','configuration')}
        rep['management']=dict(**frozen,contract=p['contract'],links=len(p['bindings']),checks=c['checked'])
        write(out,'pins.json',frozen);write(out,'project.zip',portable(dst))
        rep['artifacts'].update(review='project.zip',pins='pins.json',submission='project/handoff.json',
           crosswalk='project/receiver.json',model='project/Circuit.sysml',constraints='project/CircuitEvidence.sysml',
           board='project/Board.svg'if ok else None,schematic='project/Schematic.svg',
           candidate='project/Board.epro2'if ok else None,measurements='project/simulation.json')
        rep.update(status='candidate'if ok else'blocked',message='采集板候选已重开，等待人工复核。'if ok else'电气条件未满足，保留证据，未写出板图工程。')
    finally:
        check(read_sample(source_dir)==base,'stale','原始采集板模型版本变化。')
        rep['source']['unchanged']=True
