"""Regression and tamper controls. No original design is opened or modified by these tests."""
from pathlib import Path
from collections import Counter
import copy,json,os,shutil,sys,math
import pytest
from pydantic import ValidationError
HERE=Path(__file__).resolve()
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'src/v2'))
from nrts.kernel import Problem
from nrts.unified_drc import model,exchange,geometry,roundtrip,stage,circuit,management
from nrts.unified_drc.model import read,LAW,Model
from nrts.electronics.evidence import fingerprint
T=ROOT/'suite'

def test_raw_roundtrip():
    values=[{'name':'中文·表面 "Q" \\ \\n','netName':'D+','quoted':'\u2028\u2029','a':[True,False,123,-.15,0,None,[],{}],
             's':{},'child':{'1':[None,{'选择器':-1.5e-11}]}},
             {'~':'@','-1':'X','1':True,'left':None,'x':1.0}]
    p=Model('Raw','0'*64,'native')
    for k,row in enumerate(values):exchange.raw_part(p,k,list(exchange.typed_fields(row)))
    assert fingerprint(exchange.recover(p.emit()))==fingerprint(values)
    assert 'attribute ' in p.emit() and 'assert constraint ' not in p.emit()

def test_duplicate_path_fails():
    p=Model('Raw','0'*64,'native')
    exchange.raw_part(p,0,list(exchange.typed_fields({'one':1})))
    line=next(t for t in p.emit().splitlines() if 'attribute' in t)
    with pytest.raises(Problem):exchange.recover(p.emit().replace(line,line+'\n'+line))

@pytest.mark.parametrize('v',[True,False,math.inf,-math.inf,math.nan,'5',None])
def test_reject_ambiguous_number(v):
    with pytest.raises(Problem):model.literal(v,'mm')

@pytest.mark.parametrize('k,u',[('mm','LengthValue'),('V','ElectricPotentialValue'),('s','TimeValue'),
                               ('ohm','ResistanceValue'),('F','CapacitanceValue')])
def test_unit(k,u):
    assert model.literal(1e-6,k)==(u,'0.000001 ['+k+']')

def test_model_hygiene():
    p=Model('Trial','0'*64,'testing')
    p.part('sample',dict(n=1))
    with pytest.raises(Problem):p.part('sample',dict(n=2))
    with pytest.raises(Problem):p.part('other',dict(x=(1,'ft')))
    with pytest.raises(Problem):p.check('bad','NoFinding',dict(reported='sample.n; }'),True)
    p.check('test','NoFinding',dict(reported='sample.n'),False)
    with pytest.raises(Problem):p.check('test','NoFinding',dict(reported='sample.n'),False)
    with pytest.raises(Problem):model.evaluate(None,'Trial',p.emit(),{},LAW.read_text('utf-8'))

def test_zero_contact_is_never_a_passing_comparison():
    q={'errorType':'Safe Spacing','minDistance':0,'clearance':0}
    assert exchange.issue_measures(q)=='nativeContact'
    assert exchange.issue_measures(dict(q,clearance=1))=='nativeDistance'
    assert exchange.issue_measures({'rule':'CHECKFLOATPIN'})=='nativeFinding'
    assert exchange.issue_measures(dict(q,errorType='Netlist Error'))=='nativeFinding'

@pytest.mark.parametrize('a,b,c,d,r',[
 ((0,0),(1,1),(1,0),(0,1),0),
 ((0,0),(1,1),(1,1),(2,1),0),
 ((0,0),(3,0),(1,0),(5,0),0),
 ((0,0),(2,0),(1,2),(3,2),2),
 ((0,0),(0,0),(1,0),(1,1),1),
 ((0,0),(0,0),(3,4),(3,4),5)])
def test_segments(a,b,c,d,r):
    assert geometry.seg_dist(a,b,c,d)==pytest.approx(r)
    assert geometry.seg_dist(d,c,b,a)==pytest.approx(r)

def test_conflicting_selector_and_defaults():
    e={'type':'RULE_SELECTOR','key':'["RULE_SELECTOR","x"]','value':{'ruleKeyValue':{'TRACK':'x'}}}
    with pytest.raises(Problem):geometry.resolve([e])
    r={'type':'RULE','key':'["RULE","TRACK","x"]','value':{'ruleState':'DEFAULT','ruleContext':{}},'line':1}
    with pytest.raises(Problem):geometry.resolve([r,r])

def rules():
    ref=read(T/'indices/roundtrip.json')
    raw=(T/'models'/ref['model']).read_text('utf8')
    return raw,exchange.recover(raw),exchange.recover((T/'data/roundtrip/proposed.sysml').read_text('utf8'))

def test_exact_one_rule_roundtrip():
    text,old,new=rules()
    idx=next(i for i,r in enumerate(old)if r['key']==roundtrip.KEY)
    revised,n=roundtrip.request(text,idx,6)
    assert exchange.recover(revised)==new
    assert n==read(T/'indices/roundtrip.json')['modelLine']
    assert len(text)==len(revised) and sum(a!=b for a,b in zip(text,revised))==1
    roundtrip.allowed_changes(old,new)
    with pytest.raises(Problem):roundtrip.request(text,idx,4)

@pytest.mark.parametrize('bad',[4,5,6.0,7,True,None])
def test_denied_minimum(bad):
    _,old,new=rules()
    value=next(q for q in new if q['key']==roundtrip.KEY)['value']
    value['ruleContext']['track']['content'][0]['stroMin']=bad
    with pytest.raises(Problem):roundtrip.allowed_changes(old,new)

def test_denied_second_field():
    _,old,new=rules()
    new[0]['line']+=1
    with pytest.raises(Problem):roundtrip.allowed_changes(old,new)

def test_tamper_model(tmp_path):
    ref=next(r for r in read(T/'indices/circuits.json')['models']if r['package']=='StepInterface')
    rel=Path(ref['file'])
    for p in [Path('models')/rel,Path('plans')/rel.with_suffix('.json'),Path('results')/rel.with_suffix('.json'),Path('models')/LAW.name]:
        (tmp_path/p).parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(T/p,tmp_path/p)
    assert len(stage.collect(tmp_path,[ref]))==77
    f=tmp_path/'results'/rel.with_suffix('.json');proof=read(f)
    proof['verdicts'][0]['receiver']='fails'
    f.write_text(json.dumps(proof),'utf8')
    with pytest.raises(Problem):stage.collect(tmp_path,[ref])
    k=tmp_path/'models'/rel
    k.write_bytes(k.read_bytes()+b'// stale\n')
    with pytest.raises(Problem):model.run_file(tmp_path,ref,None,save=False)

@pytest.mark.parametrize('name',['digital','analog','mixed'])
def test_circuit_ledger(name):
    data=read(T/'indices/circuits.json')
    x=data['records'][name]
    assert len(x)=={'digital':11,'analog':7,'mixed':20}[name]
    assert [q['ok'] for q in x]==[all(r['ok']for r in q['assertions'])for q in x]
    assert [q['failed']for q in x]==[[r['metric'] for r in q['assertions'] if not r['ok']]for q in x]
    assert len({v['name']for v in x})==len(x)
    circuit.expected_cases(data['records'])
    x[0]['ok']=False
    with pytest.raises(Problem):circuit.expected_cases(data['records'])

def test_rc_sweep_analytic():
    x=read(T/'data/circuit/spice.json')['soil']
    assert set(Counter(q['nominal'] for q in x).values())=={9} and len(x)==63
    for q in x:
        r,rp=q['series'],q['shunt']
        assert abs(q['voltage']-3.3*rp/(r+rp))<2e-7
        assert q['tau']==pytest.approx(r*rp/(r+rp)*q['cap'],rel=1e-4)
        assert q['tau']<=q['bound']*1.0001

def test_mixed_next_frame_and_early_sample():
    rows={r['name']:r for r in read(T/'indices/circuits.json')['records']['mixed']}
    assert rows['load']['observed']['readback']==2147484
    assert rows['reverse']['observed']['readback']==-2147484
    for n,c in [('nextB32',26),('nextA64',27)]:
        assert rows[n]['failed']==['NextGain']
        assert rows[n]['observed']['clocks']==c
        assert rows[n]['signed']==rows[n]['observed']['readback']
    assert rows['earlySample']['observed']['readback']==1073742
    assert set(rows['earlySample']['failed'])=={'Sample','Code'}

def test_read_only_contract():
    m=read(T/'indices/manager.json')
    assert m['testFixture'] and not m['liveProject'] and len(m['negative'])==9
    recv=m['accepted']
    for name in ['writeAllowed','releaseAllowed']:
        with pytest.raises(ValidationError):management.ModelReceipt.model_validate(dict(recv,**{name:True}))
    with pytest.raises(ValidationError):management.ModelReceipt.model_validate(dict(recv,status='approved'))
    assert recv['checkCount']==1523 and recv['linkCount']==236

def test_admission_sequence():
    trial=read(T/'indices/trial.json')
    assert not trial['remoteInference']
    assert trial['decision']=='local_review' and not trial['writeAllowed']
    assert all(v['reply']['ok']==v['expectedSuccess'] for v in trial['actions'])
    assert all(v['after']==v['before']for v in trial['actions']if not v['reply']['ok'])
    assert not read(T/'data/intent/attempt01.json')['eligible']
    assert read(T/'data/intent/attempt02.json')['eligible']
    assert read(T/'audit.json')['stages']==[127,4,1,0,0,0]

def test_mutated_constraint_two_evaluators(tmp_path,monkeypatch):
    """Use the identical observation with two model limits. No additional file in the sealed suite."""
    from nrts.electronics.__main__ import setup
    import tempfile
    for k in ['NRTS_STORAGE','SYSMLV2_CACHE_DIR','TEMP','TMP','NRTS_SYSML','NRTS_OPENSYSML','NRTS_LIB']:
        monkeypatch.setenv(k,os.environ.get(k,''))
    monkeypatch.setattr(tempfile,'tempdir',tempfile.tempdir)
    rt=setup(ROOT,tmp_path)
    p=Model('LimitControl','5'*64,'test')
    p.part('trial',dict(stimulus='fixed 4 microseconds',achieved=(.000004,'s')))
    p.check('frequency','MinimumTime',dict(observed='trial.achieved',minimum='envelope.stepPeriodMin'),True)
    orig=LAW.read_text('utf8')
    assert 'stepPeriodMin : TimeValue = 0.000004 [s]' in orig
    changed=orig.replace('stepPeriodMin : TimeValue = 0.000004 [s]','stepPeriodMin : TimeValue = 0.0000041 [s]')
    yes=model.evaluate(rt,p.name,p.emit(),p.expected,orig)
    no=model.evaluate(rt,p.name,p.emit(),p.expected,changed,strict=False)
    assert (yes['passed'],yes['agreed'])==(1,1)
    assert (no['passed'],no['agreed'])==(0,0)
    assert (no['verdicts'][0]['receiver'],no['verdicts'][0]['toolkit'])==('fails','violated')

@pytest.mark.parametrize('q,ok,rule',[
    ('TighterWidths00::line0000Lo',False,'Clearance'),
    ('BeforeWidths00::line0000Lo',True,'Clearance'),
    ('ProbeInput::resistor1000Upper',True,'TimeConstantBound'),
    ('P17B01F0001::space00106',False,'NativeDistance'),
    ('BridgeReadout02::frame19Sample',False,'MinimumTime')])
def test_bounded_explanation(q,ok,rule):
    from nrts.unified_drc.explain import describe_subject
    value=describe_subject(T,q)
    assert value['rule']==rule and value['satisfied']==ok
    assert all(k['line']>0 for k in value['inputs'])
    assert value['line']>0 and not value['writeAllowed']and not value['releaseAllowed']

@pytest.mark.parametrize('q',['../StepInterface::vector00High','a::b::c','a::b','x/../../v','',None])
def test_subject_fail_closed(q):
    from nrts.unified_drc.explain import describe_subject
    with pytest.raises(Problem):describe_subject(T,q)

@pytest.mark.parametrize('operation',['unit','missing','unknown','nested'])
def test_untrusted_expression(operation):
    from nrts.unified_drc.explain import library,attributes,applied
    lib=LAW.read_text('utf8')
    src=(T/'models/circuit/StepInterface.sysml').read_text('utf8')
    if operation=='unit':src=src.replace('[s]','[mm]',1)
    if operation=='missing':src=src.replace('vector00.high','vector00.other',1)
    if operation=='unknown':lib=lib.replace('observed >= minimum','observed / 1 >= minimum')
    if operation=='nested':lib=lib.replace('observed >= minimum','abs(observed) >= minimum')
    with pytest.raises(Problem):list(applied(src,library(lib),attributes(lib)))

def test_all_negative_observations():
    records=read(T/'indices/circuits.json')['records']
    expected={
      'digital':{'frequency':['Period'],'high':['High'],'low':['Low'],'setup':['Setup'],'hold':['Hold'],
          'wake':['Wake'],'enable':['Enable']},
      'mixed':{'negativeOverload':['Range'],'overload':['Range'],'commonLow':['CommonLow'],'commonHigh':['CommonHigh'],
          'shortFrame':['ClockMin','NextGain'],'longFrame':['ClockMax','NextGain'],'nextB32':['NextGain'],'nextA64':['NextGain'],
          'clockTooLong':['HighMax'],'clockTooShort':['HighMin'],'lowTooShort':['Low'],'earlyClock':['Ready'],
          'earlySample':['Sample','Code']}}
    for k,targets in expected.items():
        assert {t['name']:t['failed']for t in records[k]if not t['ok']}==targets
    for c in records['analog']:
        points=[v for v in read(T/'data/circuit/spice.json')['soil']if v['nominal']==c['nominal']]
        r=c['nominal']*1.01;required=[]
        if r/(990000+r)>.0015:required.append('Loss')
        if r*12e-9>15e-6:required.append('Upper')
        for v in points:
            x,y,z=v['series'],v['shunt'],v['cap']
            if x/(x+y)>.0015:required.append('PointLoss')
            if (x*y/(x+y))*z>15e-6:required.append('PointTime')
        if 'PointTime'in required:required.append('Simulated')
        assert Counter(required)==Counter(c['failed'])

def test_full_model_source_subset():
    from nrts.unified_drc.explain import evaluate_set,report
    r=report(evaluate_set(T))
    assert (r['definitions'],r['filesWithAssertions'],r['evaluated'],r['satisfied'])==(13,735,84471,10619)

def test_independent_model_producers(tmp_path):
    from nrts.unified_drc.regenerate import regenerate
    r=regenerate(ROOT,tmp_path/'rebuild',groups=['roundtrip','stages','circuit'])
    assert r['groups']=={'roundtrip':48,'stages':45,'circuit':7}
