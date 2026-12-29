"""Headless workbench acceptance with a fresh, synthetic local library."""
import json
import os
import secrets
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright
from nrts.engineering.__main__ import configure
from nrts.engineering.desk import Desk
from nrts.engineering.host import Host
from nrts.engineering import host

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get("TOOL_UI_RESULTS",ROOT/"test-results"))
OUT.mkdir(parents=True,exist_ok=True)
if os.getenv("TOOL_UI_WEB"):
    host.WEB = Path(os.environ["TOOL_UI_WEB"])


def sample(n):
    ports = ''.join(f'port DATA{i} : Pixel;\n' for i in range(n))
    target = ''.join(f'port RX{i} : Pixel;\n' for i in range(n))
    wires = ''.join(f'connection Wire{i} connect Camera.DATA{i} to Receiver.RX{i};\n' for i in range(n))
    return ('package Imaging { port def Pixel; part Camera {\n'+ports+
            '} part Receiver {\n'+target+'}\n'+wires+'}').encode()


def browser(server, account, password, base, branch):
    with sync_playwright() as p:
        errors=[]
        app=p.chromium.launch(channel=os.getenv('TOOL_BROWSER','msedge'),headless=True)
        page=app.new_page(viewport={'width':1366,'height':880})
        page.set_default_timeout(20000)
        page.on('pageerror', lambda err:errors.append(str(err)))
        def click(s):page.locator(s).first.click()
        def hit(op):click(f'[data-inspector="{op}"]')
        def obj(name):
            click(f'[data-tool="{name}"]')
            page.wait_for_selector(f'[data-tool="{name}"][aria-pressed="true"]')
        def show():
            click('[data-do=profile]');click('[data-do=tool-settings]')
            page.wait_for_selector('#tool-desk')
        def close():
            click('#modal [data-do=close]')
            page.wait_for_selector('#tool-desk',state='detached')
        def run(op='run'):
            with page.expect_response(lambda r:r.url.endswith('/api') and r.request.post_data_json.get('op')=='toolDebug',timeout=90000) as info:
                hit(op)
            assert info.value.ok, info.value.status
            page.wait_for_selector('#td-result pre',state='attached',timeout=30000)
            return json.loads(page.locator('#td-result pre').text_content())
        try:
            page.goto(server.url())
            page.fill('#user',account);page.fill('#password',password)
            click('#login button[type=submit]')
            show()
            hit('evaluate')
            page.wait_for_selector('.td-case')
            assert page.locator('.td-case .fail').count()==0
            count=page.locator('.td-case').count()
            with page.expect_download() as dl:
                hit('download')
            assert json.loads(Path(dl.value.path()).read_text('utf-8'))['passed']==count>=20
            page.screenshot(path=str(OUT/'evaluation.png'))
            close()
            click('[data-do=open]')
            page.wait_for_selector('[data-do=branch-picker]')
            show()
            obj('locate')
            page.fill('#td-args','{"query":"DATA6"}')
            assert run()['data']['total']==1
            hit('use')
            assert run()['data']['connections'][0]['target']=='Imaging::Receiver::RX6'
            page.fill('#td-args','{"key":"Imaging::Camera"}')
            data=run()['data']
            assert data['partial'] and data['total']==25
            assert run('next')['data']['connections'][-1]['target'].endswith('RX24')
            hit('ports')
            assert run()['data']['coverage']['connected']==25
            assert run('next')['data']['ports'][-1]['key'].endswith('DATA24')
            page.fill('#td-args','{"key":"Imaging::Missing"}')
            error=run()
            assert error['error']=='model.object_missing' and error['hint']
            page.fill('#td-args','{"key":"Imaging::Camera","unknown":true}')
            error=run()
            assert error['error']=='agent.arguments' and error['hint']
            obj('preview')
            assert page.locator('[data-inspector=run]').is_disabled()
            close()
            click('[data-do=branch-picker]')
            click(f'[data-do=switch][data-b="{branch}"]')
            page.wait_for_selector('#busy',state='hidden')
            show()
            page.wait_for_selector('[data-tool=overview]')
            assert page.locator('[data-tool=difference]').count()==0
            page.select_option('#td-base',base)
            obj('difference')
            assert run()['data']['counts']['connectionsRemoved']==21
            obj('topology')
            page.fill('#td-args','{"key":"Imaging::Camera","section":"ports"}')
            data=run()['data']
            assert data['coverage']['connected']==4
            page.screenshot(path=str(OUT/'debug.png'))
            page.set_viewport_size({'width':390,'height':800})
            page.screenshot(path=str(OUT/'narrow.png'))
            assert page.locator('#dialog-body').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
            assert not errors, errors
            print('PASS settings, offline tests, report download, locate, topology, paging, errors, preview restriction, scope, compare, small screen',flush=True)
        except Exception:
            page.screenshot(path=str(OUT/'failure.png'))
            print('Browser errors',errors,flush=True)
            raise
        finally:
            app.close()


def verify():
    runtime=Path(os.environ['NRTS_RUNTIME'])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root=Path(tmp)
        configure(runtime,root)
        d=Desk(root,runtime,flexo=False)
        try:
            user='Tester'
            password=secrets.token_urlsafe(30)
            d.access.setup(user,password)
            a=d.access.lookup(d.access.login(user,password))
            f='Camera.sysml'
            data=d.create(a,'相机接口验证',{f:sample(25)},shared=False)
            p,r=data['project'],data['revision']
            b=d.fork(a,p,r,'四路方案')['branch']
            pt=d.preview(a,p,b,r,'source',dict(name=f,sha=d.source(a,p,r,f)['sha'],text=sample(4).decode()))
            saved=d.save(a,pt['token'],'保留前四路',pt['confirmSeal'])['revision']
            with Host(d) as server:
                t=threading.Thread(target=server.serve_forever,daemon=True)
                t.start()
                try:browser(server,user,password,r,b)
                finally:server.shutdown();t.join()
            assert d.info(a,p)['revision']['id']==r and d.info(a,p,b)['revision']['id']==saved
            history=d.events(a,p)
            debug=[x for x in history['events'] if x['action']=='toolDebug']
            assert history['intact'] and len(debug)>=9
            assert 'Imaging::Missing' not in json.dumps(debug)
        finally:d.close()


if __name__=='__main__':
    verify()

