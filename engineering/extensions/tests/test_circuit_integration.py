"""Local-only checks for the integrating workbench. No online calls or GUI."""
import json,os,io,hashlib,zipfile,shutil
from pathlib import Path
import pytest
from nrts.circuit_design.input import Halt
from nrts.circuit_design.native_verify import replay_native
from nrts.circuit_design.integration import (parse_request,INPUT,OUTPUT,recovery_archive,new_report,check_summary,
    search_info,adc_summary,main)
CASES=Path(os.environ.get('NRTS_DESIGN_CASES',Path(__file__).resolve().parents[3]/'cases'))
def request(op='rainlily.route',**kw):
    return json.dumps(dict(contract=INPUT,operation=op,**kw)).encode()
@pytest.mark.parametrize('payload',[
  request(extraUm=-1),request(extraUm=101),request(extraUm=True),request(extraUm=15.5),
  request(extraUm='10'),request(extraUm=1,extra=20),request(extraUm=1,expectedSource='hello'),
  request(extraUm=10,source='/tmp/circuit'),request(extraUm=10,script='ls'),
  request('adc.verify',loadPf=0),request('adc.verify',loadPf=1001),request('adc.verify',loadPf=True),
  request('adc.verify',loadPf=100,adjustPullups='false'),request('adc.verify',loadPf=float('inf')),
  request('unknown'),b'[]',b'{}',b'{"contract":1,"contract":1}',b'{"contract":"nrts.circuit-run/2.0.0"}'
])
def test_reject(payload):
    with pytest.raises(Halt):parse_request(payload)

@pytest.mark.parametrize('n',[0,1,10,20,99,100])
def test_margin(n):
    assert parse_request(request(extraUm=n,expectedSource='0'*64))['extraUm']==n
@pytest.mark.parametrize('n',[1,65,70.2,100,1000])
def test_load(n):
    assert parse_request(request('adc.verify',loadPf=n,adjustPullups=True))['loadPf']==n

def packet(name,wrong=False):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w')as z:
        z.writestr(name,b'circuit')
        z.writestr('SHA256SUMS.json',json.dumps({name:hashlib.sha256(b'circuit'if not wrong else b'bad').hexdigest()}))
    return buf.getvalue()
@pytest.mark.parametrize('name',['../outside','C:/outside','foo\\x','/root','left//right','folder/./file','directory/'])
def test_paths(name):
    with pytest.raises(Halt):recovery_archive(packet(name))
def test_inventory():
    assert recovery_archive(packet('dir/main'))['dir/main']==b'circuit'
    with pytest.raises(Halt):recovery_archive(packet('dir/main',True))

def test_protect_destination(tmp_path,capsys):
    path=tmp_path/'request'
    path.write_bytes(request(extraUm=10))
    assert main(['--request',str(path),'--out',str(tmp_path)])==2
    result=json.loads(capsys.readouterr().out)
    assert result['contract']==OUTPUT and result['status']=='error'
    assert not result['writeAllowed']and not result['releaseAllowed'] and not result['hashes']
    assert set(tmp_path.iterdir())=={path}
def test_missing_candidate():
    g=dict(net='SIGNAL',requiredMm=.1,initialMm=.05,extraMm=.01,tested=300,feasible=0,exhaustive=True,options=[])
    assert search_info([g])[0]['choice']is None

@pytest.mark.parametrize('key',['parameters','rules','changes','checks','management','openIssues','toleranceChecks','beforeRepair'])
def test_summary(key):
    a=new_report();b=new_report()
    b[key]={'substituted':0}
    with pytest.raises(Halt):check_summary(a,b)

def read(path):return json.loads(path.read_bytes())
@pytest.mark.parametrize('name',['M01','A01','F01','D06','M01R'])
def test_rebuild(name):
    p=CASES/name
    v=replay_native(p,read(p/'proposal.json'),read(p/'layout.json'),read(p/'editor.json'))
    assert v['archive']==read(p/'handoff.json')['candidate']
def test_rebuild_changed_footprint(tmp_path):
    src=CASES/'M01';p=tmp_path/'case'
    shutil.copytree(src,p)
    fn=p/'physical-netlist.json'
    net=read(fn);next(iter(net['components'].values()))['props']['FootprintName']='other'
    fn.write_text(json.dumps(net),'utf8')
    with pytest.raises(Halt):replay_native(p,read(p/'proposal.json'),read(p/'layout.json'),read(p/'editor.json'))
def test_rebuild_changed_board():
    p=CASES/'M01';placement=read(p/'layout.json')
    placement['placed']['R2'][0]+=.1
    with pytest.raises(Halt):replay_native(p,read(p/'proposal.json'),placement,read(p/'editor.json'))
def test_failed_design_is_not_zero():
    q=new_report();p=CASES/'M01X'
    adc_summary(q,read(p/'checks.json'),read(p/'simulation.json'),None)
    assert q['checks']['boardCounts']==[] and q['checks']['pinDelta']is None and q['checks']['blockingFailed']==2
