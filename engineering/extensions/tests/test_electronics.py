"""Regression tests. No network, editor or model calls. F-drive tests require the exported package."""
from __future__ import annotations
import copy
from datetime import datetime
import hashlib, http.client, os, json, pathlib, re, shutil, threading, zipfile
from pathlib import Path
import pytest
from pydantic import ValidationError
from nrts.kernel import Problem, packed, digest
from nrts.agent.contract import Answer,Ledger,tools
from nrts.electronics.agent import ReviewProject,TrialProject,ask
from nrts.electronics.archive import check_run,check_roundtrip
from nrts.electronics.bundle import packed_study,inspect_archive
from nrts.electronics.evidence import Basis,decode,table,fingerprint,by_unique
from nrts.electronics.experiments import filter_case,ordered_events,measurements,frozen,component_parameters
from nrts.electronics.handoff import Packet,ManagerRef,Operation,Receiver,Check,pins,tree,build
from nrts.electronics.manager import ManagementContext,bind,inspect_for_manager
from nrts.electronics.reconstruction import reconstruct,ledger_proof
from nrts.electronics.rules import Overlay
from nrts.electronics.snapshot import load,read
from nrts.electronics.route import Board,MM,DRC_MM
from nrts.electronics.server import Bench,spawn_http
from nrts.electronics.study import NAMES,Study,CANDIDATE,qualify


@pytest.fixture(scope='module')
def package():
    v=os.environ.get('NRTS_ELECTRONICS_SAMPLE')
    if not v:
        pytest.skip("Set NRTS_ELECTRONICS_SAMPLE to the local study package root")
    return Path(v).resolve(strict=True)

@pytest.fixture(scope='module')
def evidence(package): return package/'study/evidence'
@pytest.fixture(scope='module')
def basis(package): return Basis.read()
@pytest.fixture(scope='module')
def d(evidence): return load(evidence)
@pytest.fixture(scope='module')
def packet(package): return Packet.model_validate(read(package/'study/interface/submission.json'))
@pytest.fixture(scope='module')
def baseline(evidence): return Board.open(evidence/'boards/Repour.epcb2')
@pytest.fixture(scope='module')
def native(evidence):return read(evidence/'native/Repour.json')
@pytest.fixture(scope='module')
def expected(packet):return pins(packet)


@pytest.mark.parametrize('text',['{"n":NaN}','{"n":Infinity}','{"n":-Infinity}','{"x":1,"x":1}','{"n":{"d":2,"d":3}}'])
def test_json_rejects_ambiguity(text):
    with pytest.raises(Problem):decode(text)

@pytest.mark.parametrize('content',[b'x,x\n1,2\n',b'a,b\n1\n',b'a,b\n1,2,3\n',b'a,b\n'])
def test_strict_table(content):
    with pytest.raises(Problem):table(content)

def test_non_unique_design_key():
    with pytest.raises(Problem):by_unique([{'id':'a'},{'id':'a'}],'id')

def test_same_tick_events():
    raw={'泵动作记录':[[43,'motor_enabled',1],[2050,'pump',1],[2050,'motor_enabled',0],[2200,'pump',0]],
         '镜像指纹':'f'*64,'检查数':1,'通过数':0,'互锁重叠':[2050],'未通过':['pump_from_hold.pin_interlock']}
    result=ordered_events(raw)
    assert result['overlap']==[2050]and result['endOfMillisecond']==[]
    raw['泵动作记录'][1:3]=raw['泵动作记录'][1:3][::-1]
    raw.update(通过数=1,互锁重叠=[],未通过=[])
    assert ordered_events(raw)['overlap']==[]
    raw['泵动作记录'][2][0]=2020
    with pytest.raises(Problem):ordered_events(raw)

@pytest.mark.parametrize('series',[0,-1,1_000_001,'1500',True,float('nan'),float('inf')])
def test_bad_parameter(series):
    with pytest.raises(Problem):filter_case({},series)

def test_tolerance_limits():
    m=dict(shuntOhm=1e6,capF=10e-9,seriesOhm=1000)
    a,b=filter_case(m,1000),filter_case(m,1500)
    assert a['timeOk'] and a['lossOk'] and not b['timeOk']and not b['lossOk']
    assert b['upperUs']==pytest.approx(18.18)and b['loss']*100==pytest.approx(0.152796,abs=1e-6)
    assert b['parallelUs']<b['upperUs'] and b['fullScaleLossMv']>a['fullScaleLossMv']

def test_implicit_model_facts_prohibited():
    with pytest.raises(Problem):Overlay('bad name',{})
    o=Overlay('Study',{})
    with pytest.raises(Problem):o.value('m',float('nan'))
    o.value('m',42)
    with pytest.raises(Problem):o.value('m',42)
    assert 'part sample[1]' in o.emit()

def test_manager_never_partly_bound():
    with pytest.raises(ValidationError):ManagerRef(projectId='a',branchId=None,commitId=None,elementId=None)


def test_frozen_inputs(basis,d):
    basis.recheck()
    q=basis.investigate()
    assert len(basis.hashes)==14 and fingerprint(q)==fingerprint(d['source'])
    assert len(q['modelFiles'])==4 and q['modelSummary']['rules']==0
    assert q['summary']['pads']==213 and q['summary']['owned']==209 and len(q['networks'])==44
    assert len(q['links'])==43 and q['membership']['keyMatches']==193 and q['typeMatches']==23
    assert (q['connectionMatches'],q['pathMatches'])==(37,4)
    assert q['networks']['SOIL_AO']!=q['networks']['SOIL_ADC']

@pytest.mark.parametrize('field,value',[('orderedMatches',42),('connectionMatches',36),('typeMatches',24)])
def test_changed_coverage_refused(basis,d,field,value):
    with pytest.raises(Problem,match='not_qualified'):qualify(basis,dict(d['source'],**{field:value}))

def test_corrupt_model_or_input_rejected(basis,tmp_path):
    for folder in ('models','design'):(tmp_path/folder).mkdir()
    def copied(k):return tmp_path/('models'if k.endswith('.sysml')else'design')/k
    for k,data in basis.data.items():copied(k).write_bytes(data)
    local=Basis.read(tmp_path/'design',tmp_path/'models')
    local.recheck()
    for k in (basis.design,'Procedure.sysml','连接表.csv'):
        copied(k).write_bytes(basis.data[k]+b'\n')
        with pytest.raises(Problem,match='stale'):local.recheck()
        copied(k).write_bytes(basis.data[k])
    copied('extra.sysml').write_bytes(b'package Hidden {}')
    with pytest.raises(Problem,match='stale'):local.recheck()
    basis.recheck()

def test_study_isolation_and_order(tmp_path,basis,d):
    isolated=copy.deepcopy(basis)
    isolated.paths[basis.design]=tmp_path/basis.design
    with pytest.raises(Problem,match='eda.output'):
        Study(tmp_path/'not-used',isolated,d['source'])
    st=Study(tmp_path/'private',basis,d['source'])
    for f in [st.repour,st.search,st.trial,st.propose,st.repeat,st.save]:
        with pytest.raises(Problem,match='eda.order'):f()
    assert not list(st.out.iterdir())

@pytest.mark.parametrize('k,expected',list(zip(NAMES,[127,4,1,0])))
def test_receipts_and_geometry(k,expected,evidence,d):
    b=Board.open(evidence/'boards'/(k+'.epcb2'))
    a=Board.open(evidence/'boards/Source.epcb2')
    report=check_run(read(evidence/'native'/(k+'.json')),d['source'])
    assert report==d['reports'][k]and report['count']==expected and report['failedItems']==0
    assert report['pinDelta']==0 and report['pinCount']==209 and report['schematic']['warnings']==92
    assert frozen(b)==frozen(a)
    assert measurements(b,a,report,d['cases'],d['source'])==d['metrics'][k]
    assert [x['assignments']for x in report['grouped']]==[193,193]

@pytest.mark.parametrize('bad',['failed','count','wrong_uuid','line','sch','lost_net','missing_component','truncated','state'])
def test_partial_or_forged_readback(bad,native,d):
    r=copy.deepcopy(native)
    p,s=r['results']
    if bad=='failed':p['drc']['failedItems']=1
    if bad=='count':p['drc']['totalCount']=0
    if bad=='wrong_uuid':p['uuid']='unrelated'
    if bad=='line':p['lines']=0
    if bad=='sch':s['pages'].pop()
    if bad=='lost_net':p['nets'].pop()
    if bad=='missing_component':p['netlist']['components'].popitem()
    if bad=='truncated':p['grouped']='PROTEL NETLIST 2.0'
    if bad=='state':p['drc']['state']='passed'
    with pytest.raises(Problem):check_run(r,d['source'])

def test_missing_pin_blocks_trial(baseline,native,d):
    from nrts.electronics.study import checked_snapshot
    a=copy.deepcopy(native)
    part=next(v for v in a['results'][0]['netlist']['components'].values()if v['pinInfoMap'])
    part['pinInfoMap'].popitem()
    receipt=check_run(a,d['source'])
    assert receipt['pinDelta']==1 and receipt['pinCount']==208
    from dataclasses import replace
    orig=next(k for k in a['source']if k.endswith('.epcb2'))
    linked=replace(baseline,path=Path(orig))
    checked_snapshot(linked,native,check_run(native,d['source']))
    with pytest.raises(Problem):checked_snapshot(linked,a,receipt)

def test_solver_units_and_ranks(baseline,native,d):
    assert MM==pytest.approx(.0254)and DRC_MM==pytest.approx(.254)
    report=native['results'][0]['drc']
    for extra,counts in [(0,[89,6]),(.010,[81,4]),(.020,[74,2]),(.030,[67,0])]:
        c=baseline.candidates(report,extra)
        assert [x['tested']for x in c]==[200,300]and [x['feasible']for x in c]==counts
        assert all(x['requiredMm']==pytest.approx(.29972)for x in c)
        if extra==.010:
            assert fingerprint(c)==fingerprint(d['cases'])
            assert [round(abs(x['options'][0]['offsetMm'])*1000)for x in c]==[20,110]
    limited=baseline.candidates(report,budget=10)
    assert not any(c['exhaustive'] for c in limited)

def test_solver_detects_wrong_distance_units(baseline,native):
    r=copy.deepcopy(native['results'][0]['drc'])
    for x in r['violations']:
        if x.get('obj2Type')=='Slot Region':x['minDistance']*=10
    with pytest.raises(Problem,match='geometry_units'):baseline.candidates(r)

@pytest.mark.parametrize('choice',[(0,4),(-1,0),(True,0),(0,),('0',0)])
def test_candidate_out_of_range(choice,baseline,d,tmp_path):
    with pytest.raises(Problem,match='no_candidate'):
        baseline.apply_trial(tmp_path/'never',d['cases'],choice)

def test_edited_candidate_not_executable(baseline,d,tmp_path):
    bad=copy.deepcopy(d['cases'])
    bad[0]['options'][0]['changes'][0]['field']='width'
    with pytest.raises(Problem,match='operation'):
        baseline.apply_trial(tmp_path/'never',bad)
    assert not (tmp_path/'never').exists()

def test_end_to_end_archive(evidence,d,basis,packet):
    before=basis.data[basis.design]
    after=(evidence/CANDIDATE).read_bytes()
    assert check_roundtrip(before,after,d['delta'])==d['roundtrip']
    assert d['delta']['counts']=={'POURED':1,'LINE':6,'COMPONENT':58}
    assert (d['delta']['sourceRows'],d['delta']['unchanged'])==(5214,5149)
    assert len(d['plan']['operations'])==12
    assert packet.ChangeSet.candidate==digest(after)
    assert d['confirmation']['counts']==[0]*4 and len(set(d['confirmation']['checkedAt']))==4
    with pytest.raises(Problem,match='candidate_hash'):check_roundtrip(before,after+b'x',d['delta'])

def test_provisional_and_negative_controls(d):
    assert sum(r['agreed']for r in d['rules'].values())==66
    assert [r['passed']for r in d['rules'].values()]==[6,7,9,11,2,8]
    assert d['controls']['instance']['toolkit']=='undecided'and d['controls']['instance']['receiver']=='fails'
    assert d['reports']['Candidate']['comparator']['loaded']['count']==44
    assert d['enumeration']['Candidate']['stored']==753 and d['enumeration']['Candidate']['loaded']==752
    assert d['profile']['history']['freshRun']is False and d['profile']['filter']['assumptions']['approved']is False

def test_field_tamper_prevents_independent_reconstruction(evidence,d,basis):
    reports={k:read(evidence/'native'/(k+'.json'))for k in (*NAMES,'CandidateReopen','FreshReopen')}
    for key in ('metrics','plan','delta','confirmation'):
        bad=copy.deepcopy(d)
        if key=='metrics':bad[key]['Candidate']['geometry']['USB_5V']['gapMm']+=0.0001
        if key=='plan':bad[key]['operations'][0]['after']+=1
        if key=='delta':bad[key]['changed'][0]['after']['attrs.Channel ID']='reassigned'
        if key=='confirmation':bad[key]['checkedAt'][2]+=1
        with pytest.raises(Problem):reconstruct(evidence,bad,basis,reports)

def test_no_approval_channel(d):
    p=ReviewProject(d,lambda:None)
    assert set(tools(p))<={'coverage','event_order','input_response','audit_board','review_gate','compare_changes','sample_inventory'}
    actual=Ledger(p)
    for name in ['approve','execute','shell','save','publish','try_empty_channels','prepare_import']:
        r=actual.call(name,{})
        assert not r['ok'] and r['error']=='agent.tool'
    for values in [{'ohms':'42'},{'ohms':False},{'ohms':-1},{'ohms':1,'path':'test'}]:
        assert actual.call('input_response',values)['error']=='agent.arguments'
    measured=actual.call('input_response',{'ohms':1500})
    assert measured['ok']and not measured['data']['两项都满足']
    assert 'Rainlily'not in packed(measured)
    with pytest.raises(Problem,match='citation'):
        actual.finish(Answer(type='finding',message='test',display=0,evidence=[1]))

def test_unscoped_object_rejected():
    with pytest.raises(Problem,match='registry'):ask(object(),'question')

def test_isolated_ledger(d,basis,tmp_path):
    st=Study(tmp_path/'temp',basis,d['source'])
    p=TrialProject(st)
    assert set(tools(p))=={'coverage','input_response','event_order','native_baseline','rebuild_ground',
        'explore_clearance','try_spacing','try_empty_channels','recheck_candidate','verify_models'}
    probe=Ledger(p,limit=4)
    assert probe.call('try_empty_channels',{})['error']=='eda.order'
    assert probe.call('explore_clearance',{'extra_micrometres':51})['error']=='agent.arguments'
    assert probe.call('rebuild_ground',{})['error']=='eda.order'
    assert probe.call('coverage',{})['ok']
    assert probe.call('input_response',{})['error']=='agent.budget'
    assert not list(st.out.iterdir()) and st.stage=='Empty'

def test_authentic_event_chain(evidence):
    log=read(evidence/'agent.json')
    assert ledger_proof(log)==9
    assert set(log['answer']['evidence'])==set(range(1,10))
    log['receipts']['3']['电路板']=85
    with pytest.raises(Problem,match='ledger'):ledger_proof(log)

def test_schema_and_mutability_limits(package,packet):
    from jsonschema import Draft202012Validator
    schema=read(package/'study/interface/schema.json')
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(packet.model_dump(mode='json'))
    assert packet.ReviewDecision.reviewer is None and not packet.VerificationRun.releaseAllowed
    assert len(packet.VerificationRun.openIssues)==6 and packet.DesignBasis.receiver.elementId is None
    assert not packet.DesignBasis.approvedClaims and packet.DesignStudy.output=='isolated-study-only'

@pytest.mark.parametrize('name,key,value',[
    ('ReviewDecision','decision','approved'),('ReviewDecision','consumeWriteAuthority',True),
    ('VerificationRun','releaseAllowed',True),('VerificationRun','extraControl','bypass'),
    ('DesignBasis','configuration','other'),('DesignStudy','basis','a'*64),
    ('ChangeSet','candidate','0'*64),('DesignBasis','approvedClaims',['unconfirmed'])])
def test_wrong_version_or_role(packet,name,key,value):
    v=packet.model_dump(mode='json')
    v[name][key]=value
    with pytest.raises(ValidationError):Packet.model_validate(v)

def test_operation_not_allowed(packet):
    line=next(x for x in packet.ChangeSet.operations if x.kind=='LINE').model_dump()
    for field in ['width','layerId','netName','startX']:
        v=dict(line,fields=[field],before={field:'1'},after={field:'2'})
        with pytest.raises(ValidationError):Operation.model_validate(v)

def test_inconsistent_verdict(packet):
    v=packet.VerificationRun.assertions[0].model_dump()
    v['status']='satisfied'if v['status']=='violated'else'violated'
    with pytest.raises(ValidationError):Check.model_validate(v)

def test_receiver_idempotent_and_stale(package,basis,expected):
    r=Receiver()
    root=package/'study'
    x=r.inspect(root,basis,expected)
    assert x==r.inspect(root,basis,expected) and len(r.accepted)==1 and x['releaseAllowed']is False
    for key in ['revision','configuration','condition','tools','candidate','submission']:
        with pytest.raises(Problem,match='stale_submission'):
            r.inspect(root,basis,dict(expected,**{key:'other'}))

def test_receiver_does_not_trust_changed_bytes(tmp_path,package,basis,expected):
    source=package/'study'
    dest=tmp_path/'review'
    shutil.copytree(source,dest)
    for name in ['evidence/models/InterlockStudy.sysml','evidence/boards/Route.epcb2','evidence/'+CANDIDATE,
                 'evidence/agent.json','evidence/measurements.json','evidence/native/Source.json']:
        file=dest/name
        data=file.read_bytes()
        file.write_bytes(data+b'\n')
        with pytest.raises(Problem,match='artifacts'):Receiver().inspect(dest,basis,expected)
        file.write_bytes(data)
    v=read(dest/'interface/schema.json')
    v['type']='string'
    (dest/'interface/schema.json').write_text(packed(v),encoding='utf-8')
    with pytest.raises(Problem,match='stale_submission'):Receiver().inspect(dest,basis,expected)


def context_for(packet,d):
    # Test-only local identifiers. Real values must be assigned by the upstream project manager.
    b=packet.DesignBasis
    return dict(contract='nrts.circuit-context/1.0.0',projectId='test-project',branchId='test-branch',
        commitId='test-revision',rootElementId='test-root',submission=packet.key(),snapshot=b.snapshot,
        requirementVersion=b.requirementVersion,sourceGraph=b.sourceGraph,configuration=b.configuration,
        revision=b.revision,condition=b.condition,elementsByQualifiedName={
           row['path']:dict(elementId='test-'+str(i),endpointHash=row['endpointHash'])
           for i,row in enumerate(d['mapping']['bindings'])})

def test_manager_read_only(packet,d):
    ctx=context_for(packet,d)
    proposal=bind(packet,d['mapping'],ctx)
    assert proposal.linkCount==236 and proposal.issueCount==6
    assert proposal.receiver.commitId=='test-revision'and not proposal.writeAllowed and not proposal.releaseAllowed
    assert packet.DesignBasis.receiver.commitId is None
    assert proposal==bind(packet,d['mapping'],ctx)

def test_manager_binding_conflicts(packet,d):
    def bad(ctx):
        with pytest.raises((ValidationError,Problem)):bind(packet,d['mapping'],ctx)
    ctx=context_for(packet,d)
    for k in ['projectId','commitId','branchId','rootElementId','revision','sourceGraph','condition',
                   'configuration','submission','requirementVersion']:
        bad(dict(ctx,**{k:'' if k.endswith('Id') else '0'*64}))
    keys=list(ctx['elementsByQualifiedName'])
    for v in [dict(elementId='test-1',endpointHash='0'*64),dict(elementId='unknown',endpointHash='e'*64)]:
        changed=copy.deepcopy(ctx)
        changed['elementsByQualifiedName'][keys[0]]=v
        bad(changed)
    graph=copy.deepcopy(d['mapping'])
    graph['bindings'][0]['endpoints'].reverse()
    with pytest.raises(Problem,match='management_endpoints'):bind(packet,graph,ctx)
    ctx['elementsByQualifiedName'].pop(keys[1])
    bad(ctx)

def test_manager_detects_head_move(package,packet,d,basis,expected):
    ctx=context_for(packet,d)
    current=iter([ctx,dict(ctx,commitId='test-rebased')])
    with pytest.raises(Problem,match='management_revision'):
        inspect_for_manager(package/'study',basis,expected,lambda:next(current),runtime=None)

def test_standalone_bundle_roundtrip(tmp_path,package,basis,expected):
    binary=packed_study(package/'study')
    assert binary==packed_study(package/'study')
    item=tmp_path/'review.zip'
    item.write_bytes(binary)
    result=inspect_archive(item,basis,expected,parent=tmp_path)
    assert result['submission']==expected['submission'] and not result['releaseAllowed']
    with pytest.raises(Problem):inspect_archive(item,basis,dict(expected,candidate='1'*64),parent=tmp_path)

@pytest.mark.parametrize('name',['../extra','evidence/../extra','evidence/E:local','interface/foo\\bar','evidence/./x'])
def test_unsafe_member_rejected(tmp_path,expected,basis,name):
    item=tmp_path/'bad.zip'
    with zipfile.ZipFile(item,'w')as z:z.writestr(name,b'nothing')
    with pytest.raises(Problem,match='unsafe_member'):inspect_archive(item,basis,expected,parent=tmp_path)
    assert not (tmp_path/'extra').exists()


class Probe:
    """Deterministic offline provider, used only for transfer mechanics and access checks."""
    identity='test'
    calls=0
    def run(self,ledger,question,history,stats):
        self.calls+=1
        r=ledger.call('input_response',{'ohms':1500})
        return Answer(type='finding',message='限值检查',evidence=[r['receipt']],display=r['receipt'])

def test_isolated_browser_requests(package,tmp_path):
    fake=Probe()
    b=Bench(package,tmp_path,provider=fake)
    with spawn_http(b)as s:
        t=threading.Thread(target=s.serve_forever,daemon=True)
        t.start()
        def req(verb='GET',path='',obj=None,**headers):
            c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=15)
            c.request(verb,s.route+path,body=packed(obj).encode() if obj else None,headers=headers)
            r=c.getresponse()
            raw=r.read()
            c.close()
            return r.status,raw
        try:
            code,html=req()
            assert code==200 and s.nonce.encode()in html and not b.jobs and fake.calls==0
            msg=dict(op='start',mode='review',question='试算')
            headers={'Content-Type':'application/json','X-Nrts-Session':s.key,'Origin':'http://'+s.authority}
            assert req('POST','command',msg)[0]==403
            assert req('POST','command',msg,**dict(headers,Origin='null'))[0]==403
            assert req('POST','command',dict(msg,mode='publish'),**headers)[0]==400
            assert req('POST','command',dict(msg,file='ignored'),**headers)[0]==400
            assert not b.jobs
            status,raw=req('POST','command',msg,**headers)
            assert status==200
            b.worker.join(5)
            status,raw=req('POST','command',dict(op='status',id=decode(raw)['id']),**headers)
            answer=decode(raw)
            assert status==200 and answer['state']=='complete' and fake.calls==1
            assert answer['result']['display']=={'panel':'input','ohms':1500}
            assert req('GET','download/'+'a'*20+'/board')[0]==404
        finally:
            s.shutdown()
            b.close()
            t.join(6)

@pytest.mark.parametrize('margin,total,passed',[(0,6,6),(10,6,6),(20,6,6),(30,4,3)])
def test_model_gate_reassembled_from_search(package,d,baseline,native,margin,total,passed):
    from nrts.electronics.intent import preflight
    check=package/'supplement/preflight'/str(margin)
    report=read(check/'RoutingIntent.json')
    options=baseline.candidates(native['results'][0]['drc'],extra=margin/1000)
    model=preflight(baseline,options,[0,0],d['study']['source'])
    assert len(model.rules)==report['agreed']==report['verified']==total
    assert sum(int(r['ok'])for r in model.rules.values())==report['passed']==passed
    assert report['eligible']==(total==passed)
    assert report['hash']==digest((check/'RoutingIntent.sysml').read_bytes())
    assert report['binding']['search']==fingerprint(options)
    assert report['binding']['source']==d['study']['source']
    for row in report['rules']:
        assert all(row[k]==v for k,v in model.rules[row['id']].items())
        assert (row['toolkit']=='satisfied')==(row['receiver']=='holds')==row['ok']

def test_preflight_rejects_forged_or_partial_search(evidence,baseline,d,native):
    from nrts.electronics.intent import preflight,verify_screen
    assert verify_screen(evidence,d)['eligible']
    with pytest.raises(Problem,match='eda.intent'):
        verify_screen(evidence,dict(d,study=dict(d['study'],intent='0'*64)))
    with pytest.raises(Problem,match='no_candidate'):
        preflight(baseline,baseline.candidates(native['results'][0]['drc'],budget=20),[0,0],d['study']['source'])
    bad=copy.deepcopy(d['cases'])
    bad[1]['extraMm']=.04
    with pytest.raises(Problem,match='eda.margin'):
        preflight(baseline,bad,[0,0],d['study']['source'])

@pytest.mark.parametrize('name,n',[('first',9),('review',5),('hold',4),('build',8)])
def test_other_agent_runs(package,name,n):
    q=read(package/'supplement/sessions'/f'{name}.json')
    assert ledger_proof(q)==n and sorted(q['answer']['evidence'])==list(range(1,n+1))
    if name=='hold':
        assert [x['tool']for x in q['events']]==['native_baseline','rebuild_ground']+['explore_clearance']*2
        for key in ['3','4']:
            item=q['receipts'][key]
            assert [r['留量']for r in item['局部试算']]==[.03,.03]
            assert [r['通过局部筛选']for r in item['局部试算']]==[67,0]
            assert not item['首选项模型预检']['可试改']

def test_alt_version_has_distinct_artifacts_and_references(package,basis,expected):
    root=package/'supplement/margin20'
    q=read(root/'interface/pins.json')
    assert q['snapshot']==expected['snapshot'] and q['submission']!=expected['submission']
    assert q['candidate']!=expected['candidate']
    assert not Receiver().inspect(root,basis,q)['releaseAllowed']
    assert read(root/'evidence/confirmation.json')['counts']==[0,0,0,0]
    with pytest.raises(Problem):Receiver().inspect(root,basis,expected)

def test_read_all_19_archive_receipts(package):
    from nrts.electronics.portfolio import totals,validate_scan,verify_sources
    root=package/'supplement/inventory'
    samples=read(root/'samples.json')
    assert len(verify_sources(samples))==len(samples)==19
    for i,r in enumerate(samples,1):
        prefix=f'case-{i:02}.'
        item=read(root/(prefix+'receipt.json'))
        roster=read(root/(prefix+'roster.json'))
        assert roster['archiveHash']==r['sha256']
        scanned=validate_scan(r,item,roster['scope'])
        if 'projection'in item:
            proof=read(root/(prefix+'selection.json'))
            original=read(root/(prefix+'import.json'))
            assert original['archiveHash']==r['sha256']and item['projection']==fingerprint(proof)
            assert original['roster']==roster['scope']and scanned['removed']=={'pcbs':6,'pages':107}
            assert len(proof['files'])==r['sheets']+r['layouts']+len(item['schematics'])==160
            assert all(original['tree'][k]==item['source'][k]==v['sha256']for k,v in proof['files'].items())
            scanned['quality']='active'
        assert scanned==r['native']
    t=totals(samples)
    assert t==read(root/'totals.json')
    assert t['checkedLayouts']==t['layouts']==62 and t['pages']==t['pagesInCheckedSchematics']==375
    assert t['failedChecks']==0 and t['boardViolations']==51815
    assert (t['nonzero'],t['zero'],t['zeroWithCaveats'])==(52,10,9)
    assert t['checkMode']==dict(stable=12,converted=6,active=1)

@pytest.mark.parametrize('fault',['identity','edit','page'])
def test_reject_changed_sample_scope(package,fault):
    from nrts.electronics.portfolio import validate_scan
    root=package/'supplement/inventory'
    entry=read(root/'samples.json')[3]
    report=read(root/'case-04.receipt.json')
    scope=read(root/'case-04.roster.json')['scope']
    if fault=='identity':report['archiveHash']='0'*64
    if fault=='edit':report['runs'][-1]['readback']['unexpected.epcb2']='1'*64
    if fault=='page':scope['active']['pages'].append('unknown')
    with pytest.raises(Problem):validate_scan(entry,report,scope)

def test_readonly_manager_attachment_and_schemas(package,basis,packet,d,expected):
    from jsonschema import Draft202012Validator
    context=context_for(packet,d)
    seen=[]
    def head():
        seen.append(1)
        return context
    ack=inspect_for_manager(package/'study',basis,expected,head,runtime=None)
    assert len(seen)==2 and not ack.releaseAllowed and not ack.writeAllowed
    assert ack.linkCount==236 and ack.issueCount==6
    for name,value in [('context',context),('attachment',ack.model_dump(mode='json'))]:
        schema=read(package/'integration'/f'{name}.schema.json')
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(value)

def test_fault_injection_receipts(package,d):
    from nrts.electronics.lab_checks import injections
    lab=package/'supplement/controls'
    x=injections(lab/'injection',d)
    assert x==read(lab/'readback.json')['injections']
    assert x['clean']['lines']==752 and x['clean']['rats']==0
    assert x['open']['rules']=={'No Connection':2}and x['open']['rats']==1
    assert x['channel']['channelDelta']==1 and x['touch']['pinDelta']==0

def test_compare_document_receipts(package,d):
    from nrts.electronics.lab_checks import compared
    lab=package/'supplement/controls'
    q=compared(lab,d)
    assert q==read(lab/'readback.json')['compared'] and q['filesUnavailable']==15

def test_short_line_probes(package,d):
    from nrts.electronics.lab_checks import lengths
    lab=package/'supplement/controls'
    x=lengths([lab/'length',lab/'length-edge'],d)
    assert x==read(lab/'readback.json')['probes']and len(x['values'])==23
    assert all(o['violations']==0 for o in x['values'])
    assert all(v['separated'] for v in x['bounds'].values())
    assert not next(t for t in x['values'] if t['id']=='shift-5')['found']

@pytest.mark.parametrize('what',['missing','duplicate','execution','not-ready','changed'])
def test_fault_receipts_do_not_hide_failures(package,d,what):
    from nrts.electronics.lab_checks import validate_editor
    raw=read(package/'supplement/controls/injection/open.json')
    a=raw['results'][0]
    if what=='missing':a['drc']['violations'].pop()
    if what=='duplicate':a['listedIds'][0]=a['listedIds'][1]
    if what=='execution':a['drc']['failedItems']=1
    if what=='not-ready':raw['state']='notLoaded'
    if what=='changed':raw['readback']['unregistered.epcb2']='0'*64
    with pytest.raises(Problem):validate_editor(raw,d['study']['client'])

@pytest.mark.parametrize('extra',[10,20])
def test_unchanged_candidate_after_packaged_recalculation(package,basis,expected,tmp_path,extra):
    folder=package/'supplement/repeatability'/('packaged'if extra==10 else 'packaged20')
    if extra==20:expected=read(package/'supplement/margin20/interface/pins.json')
    frozen=read(folder/'pins.json')
    assert frozen['candidate']==expected['candidate']and frozen['submission']!=expected['submission']
    assert not inspect_archive(folder/'OpenSysML-review.zip',basis,frozen,parent=tmp_path)['releaseAllowed']

def test_editor_timeout_is_never_success():
    from nrts.electronics.server import explain
    import subprocess
    for err in [subprocess.TimeoutExpired('editor',30),Problem('eda.command','REQUEST_TIMEOUT')]:
        assert '超时'in explain(err)and '没有通过结论'in explain(err)

def test_demo_manager_context_matches_real_data(package,packet,d):
    ctx=read(package/'integration/DEMO-context.json')
    answer=bind(packet,d['mapping'],ctx)
    assert answer.receiver.projectId=='DEMO-local-only'and answer.linkCount==236
    assert not answer.releaseAllowed and not answer.writeAllowed
    assert read(package/'integration/DEMO-attachment.json')==answer.model_dump(mode='json')
    ctx['requirementVersion']='a'*64
    with pytest.raises(Problem,match='management_revision'):bind(packet,d['mapping'],ctx)
