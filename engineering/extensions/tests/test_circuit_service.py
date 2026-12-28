"""Local service contract checks. No editor, network provider, files outside a temporary directory or public listener."""
import json
from pathlib import Path
from http.client import HTTPConnection
import threading
import time
import pytest
from nrts.circuit_design.server import create_server
from nrts.circuit_design.workflow import generate
from nrts.circuit_design.input import Halt

@pytest.fixture()
def host(tmp_path):
 sample=tmp_path/'cases/A02'
 sample.mkdir(parents=True)
 (sample/'Circuit.sysml').write_bytes(b'local-only')
 (tmp_path/'bundle.json').write_text(json.dumps({'A02':{'revision':'abc'}}))
 with create_server(tmp_path,tmp_path)as s:
  th=threading.Thread(target=s.serve_forever,kwargs={'poll_interval':.04},daemon=True);th.start()
  yield s
  s.shutdown()
  th.join(3)

def request(host,path,method='GET',data=None,**headers):
 con=HTTPConnection('127.0.0.1',host.server_port,timeout=12)
 h={'X-NRTS-Key':host.projects.token,'Content-Type':'application/json','Origin':'http://127.0.0.1:'+str(host.server_port)}
 h.update(headers)
 try:
  con.request(method,path,body=None if data is None else json.dumps(data),headers=h)
  res=con.getresponse()
  assert res.getheader('Access-Control-Allow-Origin')is None
  assert res.getheader('X-Frame-Options')=='DENY'
  return res.status,res.read()
 finally:con.close()

def test_separate_static_and_session(host):
 status,response=request(host,'/')
 assert status==200 and host.projects.token.encode()in response
 assert request(host,'/cases/A02/Circuit.sysml')==(200,b'local-only')
 for path in ['/cases/A02/../bundle.json','/cases/A02/%2e%2e%2fbundle.json','/cases/xxx/source.py','/cases/A02/none.txt']:
  assert request(host,path)[0]==400
 for h in [{'X-NRTS-Key':''},{'Origin':'null'},{'Sec-Fetch-Site':'cross-site'},{'Host':'ignored.invalid'}]:
  assert request(host,'/api/job/V01',**h)[0]==403
 assert not host.projects.jobs

@pytest.mark.parametrize('payload',[
 {'mode':'model','model':'test','base':'A02','revision':'stale'},
 {'mode':'online','prompt':'abc','consent':False},
 {'mode':'online','prompt':'abc','consent':True,'model':'private'},
 {'mode':'online','prompt':'abc','consent':True,'base':'F01'},
 {'mode':'repair','base':'A02','expected':'abc','revision':'abc','confirm':False},
 {'mode':'repair','base':'A02','expected':'abc','revision':'abc','confirm':True},
 {'mode':'model','model':'a','base':'A02','revision':'abc','online':True},
 {'mode':'local','path':'private'},
 {'mode':'online','prompt':'q'*1801,'consent':True}])
def test_reject_without_job(host,payload):
 status,_=request(host,'/api/preview','POST',payload)
 assert status==400 and not host.projects.jobs

def test_no_online_fallback_or_accidental_data(tmp_path):
 with pytest.raises(Halt,match='consent'):generate(dest=tmp_path/'new',mode='online',prompt='do not send',online_consent=False)
 with pytest.raises(Halt,match='consent'):generate(dest=tmp_path/'new',mode='online',prompt='do not send',online_consent=True,source='private')
 with pytest.raises(Halt,match='exists'):generate(dest=tmp_path,mode='online',prompt='do not send',online_consent=True)
 assert not (tmp_path/'new').exists()
