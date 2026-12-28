"""Run with pytest, NRTS_DESIGN_CASES points at the unpacked cases/ folder.
No tests here send an online request or require an interactive editor.
"""
from pathlib import Path
from copy import deepcopy
from collections import Counter
from hashlib import sha256
import os,json,sys,tempfile,threading,urllib.request,urllib.error,http.client
import pytest
from nrts.circuit_design.input import Halt,amount,unique_json,validate
from nrts.circuit_design.system import parse,emit
from nrts.circuit_design.sheet_layout import plan
from nrts.circuit_design.parts import actual_pads,networks
from nrts.circuit_design.audit import audit
from nrts.circuit_design.language import propose
from nrts.circuit_design.engine import synthesis
from nrts.circuit_design.handoff import bind,inspect_packet
from nrts.circuit_design.bench import simulation
from nrts.circuit_design.presentation import page
from nrts.circuit_design.server import create_server
from nrts.circuit_design.export import csvdata
from nrts.circuit_design.origin import read_original
from nrts.electronics.evidence import fingerprint
from nrts.electronics.archive import grouped_nets
from nrts.electronics.manager import ManagementContext
from nrts.kernel import Problem
from pydantic import ValidationError

CASES=Path(os.environ.get('NRTS_DESIGN_CASES',Path(__file__).resolve().parents[3]/'cases'))
KEYS='A01 A01G A02 A03 A04 A05 D01 D06 M01 M01X M01R M02 F01'.split()
def read(k,n):return json.loads((CASES/k/n).read_bytes())
def circ(k='M01'):return read(k,'proposal.json')
def src(k='M01'):return (CASES/k/'Circuit.sysml').read_bytes().decode()
def context(k='M01'):
 p=read(k,'handoff.json')
 return dict(contract='nrts.circuit-context/1.0.0',projectId='mock-project-1',branchId='test',
    commitId='test-41',rootElementId='root',
    elementsByQualifiedName={q['qualifiedName']:dict(elementId='mock-'+str(i),endpointHash=q['endpointHash'])for i,q in enumerate(p['bindings'])},
    **{f:p[f] for f in ('snapshot','submission','requirementVersion','sourceGraph','configuration','revision','condition')})

@pytest.mark.parametrize('k',KEYS)
def test_sealed_design_and_bind(k):
 d=circ(k);original=read_original()if k=='F01'else None
 assert parse(src(k),basis=original)==d and emit(d)==src(k)
 q=read(k,'handoff.json');inspect_packet(q,CASES/k)
 assert q['snapshot']==sha256(src(k).encode()).hexdigest()
 assert q['candidate'] is not None if k!='M01X' else q['candidate'] is None
 assert read(k,'netlist.json')==networks(d['parts'])
 assert len(plan(d)['pins'])==sum(len(p['pins'])for p in d['parts'])
 v=read(k,'checks.json')
 assert v['agreed']==v['checked']==len(v['verdicts'])
 assert v['blockingFailed']==(2 if k=='M01X'else 0)
 assert v['diagnosticFailed']==(0 if k=='M01X'else 1)
 assert all(t['key'] in (CASES/k/'CircuitEvidence.sysml').read_text(encoding='utf8').splitlines()[t['line']-1]for t in v['verdicts'])
 if k!='M01X':
  b=read(k,'layout.json');m=audit(d,b)
  assert m['ok']and m['connected']==len(read(k,'netlist.json'))
  assert read(k,'editor.json')['pins']==m['pads']
  for which in ('physical','schematic'):
   blocks=grouped_nets((CASES/k/(which+'-groups.net')).read_text(encoding='utf8'),{'networks':networks(d['parts'])})
   assert blocks['assignments']==m['ends']and blocks['nets']==m['totalNets']
 else:
  assert not any((CASES/k/n).exists() for n in ('Board.epro2','layout.json','editor.json','Board.svg'))
 seen=[]
 def current():
  seen.append(1);return context(k)
 res=bind(CASES/k,current)
 assert len(seen)==2 and res['links']==sum(sum(bool(n)for n in p['pins'])for p in d['parts'])
 assert res['releaseAllowed']is False and res['writeAllowed']is False

@pytest.mark.parametrize('field',['snapshot','sourceGraph','submission','requirementVersion','revision','condition','configuration'])
def test_outdated_context(field):
 data=context();data[field]='1'*64
 with pytest.raises(Halt,match='revision'):bind(CASES/'M01',lambda:data)

@pytest.mark.parametrize('fault',['race','wrong-order','extra','missing','duplicate','alias'])
def test_bad_manager(fault):
 data=context();lut=data['elementsByQualifiedName'];keys=list(lut)
 if fault=='wrong-order':lut[keys[0]]['endpointHash']=fingerprint(list(reversed(read('M01','handoff.json')['bindings'][0]['endpoints'])))
 if fault=='missing':lut.pop(keys[-1])
 if fault=='extra':lut['Circuit::wire_missing_1']=dict(elementId='new-link',endpointHash='0'*64)
 if fault=='duplicate':lut[keys[1]]['elementId']=lut[keys[0]]['elementId']
 if fault=='alias':lut[keys[0]]['elementId']=data['rootElementId']
 order=iter([data,{**data,'commitId':'test-42'} if fault=='race' else data])
 with pytest.raises((Halt,ValidationError,Problem)):bind(CASES/'M01',lambda:next(order))
def test_changed_local_packet(tmp_path):
 import shutil
 copy=tmp_path/'trial';shutil.copytree(CASES/'M01',copy)
 ctx=context();calls=[]
 def current():
  if calls:
   with (copy/'Circuit.sysml').open('ab')as f:f.write(b'\n')
  calls.append(1);return ctx
 with pytest.raises(Halt,match='file'):bind(copy,current)
 assert len(calls)==2
def test_rehashed_order_fails():
 p=read('M01','handoff.json')
 row=p['bindings'][0];row['endpoints'].reverse();row['endpointHash']=fingerprint(row['endpoints'])
 p['submission']=fingerprint({k:v for k,v in p.items()if k!='submission'})
 with pytest.raises(Halt,match='binding'):inspect_packet(p,CASES/'M01')

@pytest.mark.parametrize('defect',['open','short','keepout','missing','narrow','locked','bad-layer','via-pad','body','unknown'])
def test_injected_physical_defects(defect):
 d=circ();b=read('M01','layout.json')
 if defect=='open':b['tracks']=[t for t in b['tracks']if t['net']!='AIN0']
 if defect=='short':b['tracks'].append({**b['tracks'][0],'net':'GND'if b['tracks'][0]['net']!='GND'else'SDA'})
 if defect=='keepout':
  x,y,_=b['placed']['U1'];d['keepouts']=[dict(x=x-1,y=y-1,width=2,height=2)]
 if defect=='missing':
  del b['placed']['U1']
  with pytest.raises(Halt):audit(d,b)
  return
 if defect=='narrow':b['tracks'][0]['width']=.06
 if defect=='locked':d['locks']=[dict(ref='U1',x=5,y=5,angle=0)]
 if defect=='bad-layer':b['tracks'][0]['layer']=3
 if defect=='body':b['placed']['R1']=b['placed']['R2']
 if defect=='unknown':b['tracks'][0]['net']='NOT_REAL'
 if defect=='via-pad':
  pad=actual_pads(d['parts'],b['placed'])[0]
  b['vias'].append(dict(net=pad['net'],x=pad['x'],y=pad['y'],diameter=.65,drill=.3))
 out=audit(d,b)
 assert not out['ok'] and out['errors']>0
@pytest.mark.parametrize('defect',['missing','short','precision','reuse','ground','catalog','name','duplicateBus','wrongUnit','denied','open','extra'])
def test_bad_inputs(defect):
 d=circ();parts={p['ref']:p for p in d['parts']};u=parts['U1']
 if defect=='missing':u['pins'].pop()
 if defect=='short':u['pins'][8]=u['pins'][9]
 if defect=='precision':d['trace']=.12
 if defect=='reuse':d['parts'].append(deepcopy(u))
 if defect=='ground':u['pins'][7]='GND'
 if defect=='catalog':u['kind']='A-NOT-IN-CATALOG'
 if defect=='name':parts['R1']['pins'][0]='X);.end'
 if defect=='duplicateBus':
  d['parts'].append({**u,'ref':'U2'});d['buses'].append({**d['buses'][0],'ref':'U2'})
 if defect=='wrongUnit':parts['R1']['value']='47nF'
 if defect=='denied':parts['R1']['value']='4k7; exec'
 if defect=='open':u['pins'][6]=''
 if defect=='extra':d['approval']=True
 with pytest.raises(Halt):validate(d)
@pytest.mark.parametrize('old,new',[('connection wire_U1_4','connection wire_U1_3'),('connect U1.p4','connect U1.p5'),(' : Contact;',' : Contact; predefined;'),('0.22 [mm]','0.22 [m]'),('="','="')])
def test_strict_model(old,new):
 a=src();bad=a.replace(old,new,1)
 if bad==a:bad+='assert constraint ignored { true }\n'
 with pytest.raises(Halt):parse(bad)
def test_protected_archive():
 with pytest.raises(Halt):parse(src('F01'))
 with pytest.raises(Halt):validate(circ('F01'))
def test_synthetic_retry_no_network():
 calls=[];d=circ('A02');d.pop('identity')
 def fixture(payload):
  calls.append(payload)
  p=deepcopy(d)
  if len(calls)==1:p['gap']=.1
  return dict(status='design',message='试验',design=p),dict(tools=0)
 q,receipt=propose('试验一\n　双针接口',engine=fixture)
 assert len(calls)==2 and q['gap']==d['gap'] and receipt['attempts'][0]['correction']['code']=='range'
 assert 'Rainlily'not in calls[0] and 'F:/' not in calls[0] and 'VCC3V3' not in calls[0]
def test_local_edit_negative():
 a=src();b=a.replace('itemLoadpf : Real = 70;','itemLoadpf : Real = 100;')
 assert a!=b and emit(parse(b))==src('M01X')
 for text,expected in [(a,278.761),(b,398.23)]:
  sim,files=simulation(parse(text))
  assert sim['checks'][0]['measured']==pytest.approx(expected,abs=.001)
  assert len([q for q in sim['checks'] if not q['ok']])==(0 if text==a else 2)
  assert any(k.endswith('test.cir')for k in files)
def test_supply_and_gain():
 d=circ('A04')
 d['goals']+=[dict(kind='current',source='VCC3V3',target='VCC3V3',at=3.3,low=.109,high=.111)]
 z,_=simulation(validate(d));assert z['status']=='passed'and z['facts']['supply'][0]['milliWatts']<.5
 d=circ('A01G');z,_=simulation(d)
 seq=z['facts']['stages'][0]['outputs']
 assert 3.98<seq[0]['value']<4.02 and 15.9<seq[1]['value']<16.1
 next(q for q in d['parts']if q['ref']=='R8')['value']='10k'
 assert simulation(validate(d))[0]['status']=='failed'
def test_raw_boundaries():
 assert amount('4k7','resistor')==4700
 assert amount('1M','resistor')==1e6
 assert amount('100 μF','capacitor')==pytest.approx(1e-4)
 for bad in ('{"a":1,"a":2}','{"q":NaN}','{"q":Infinity}'):
  with pytest.raises(Halt):unique_json(bad)
 assert "'=cmd" in csvdata(['A'],[['=cmd']]).decode('utf-8-sig')
 injection='</script><script>bad()</script>'
 raw=page({'field':injection})
 assert injection not in raw and raw.count('</script>')==2

def tune_input(k='M01X'):
 return dict(host=read(k,'host.json'),design=circ(k),source=src(k),revision=read(k,'handoff.json')['snapshot'],
             simulate=read(k,'simulation.json'))

def test_repair_proof():
 from nrts.circuit_design.repair import recheck,plan_repair
 negative=tune_input();copy=deepcopy(negative)
 hint,points=recheck(negative)
 assert negative==copy and hint['source']==src('M01R')
 assert {q['ref'] for q in hint['changes']}=={'R1','R2'}
 assert all(q['new']=='3k3' and q['worstNs']<300 and q['worstMa']<3 for q in hint['changes'])
 assert max(p['statuses'][0]['measured']for p in points)==pytest.approx(293.588,abs=.001)
 assert plan_repair(tune_input('M01'))is None
 assert plan_repair(tune_input('M01R'))is None
 assert read('M01R','handoff.json')['predecessor']==negative['revision']
 assert read('M01R','netlist.json')==read('M01X','netlist.json')
def test_tuning_fails_closed():
 from nrts.circuit_design.repair import plan_repair
 negative=tune_input()
 negative['source']+='\n'
 with pytest.raises(Halt):plan_repair(negative)
 negative=tune_input();negative['design']['buses'][0]['loadPf']=1000
 negative['source']=emit(negative['design']);negative['revision']=sha256(negative['source'].encode()).hexdigest()
 assert plan_repair(negative)is None
def test_goal_responses():
 d=circ('A02');g=d['goals'][0]
 g.update(kind='lowpass',low=960,high=1040)
 z,_=simulation(validate(d));assert z['status']=='passed'and z['checks'][0]['measured']==pytest.approx(994.7,abs=.1)
 # Swap the positions of the passive elements. A deliberate topology change.
 res,cap=[next(p for p in d['parts']if p['ref']==r)for r in ('R1','C1')]
 res['pins'],cap['pins']=cap['pins'],res['pins']
 g['kind']='highpass'
 z,_=simulation(validate(d));assert z['status']=='passed'and z['checks'][0]['measured']==pytest.approx(994.7,abs=.1)
