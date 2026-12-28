from pathlib import Path
import os,sys,json,re,math,argparse
from playwright.sync_api import sync_playwright
u=Path(__file__).resolve().parent
SECTIONS={'board':'00-整板复核','width':'01-线宽规则回写','digital':'02-数字步进时序','analog':'03-模拟探头滤波','mixed':'04-混合信号测力采集','route':'05-定位孔避让','native':'06-原生记录溯源','probe':'07-临界值试验','inspect':'08-几何差异','inventory':'09-工程清单','review':'10-工程交接'}
SECTIONS.update(summary='18-三类电路总览',proof='19-模型断言')
def make(browser,source,directory,section,W,H,scale=1,*,samples=False):
    context=browser.new_context(viewport={'width':W,'height':H},device_scale_factor=scale,
                    locale='zh-CN',color_scheme='light',reduced_motion='reduce',accept_downloads=True)
    context.set_offline(True)
    page=context.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('requestfailed',lambda r:errors.append('unexpected request '+r.url[:94]))
    page.set_default_timeout(6000)
    base=source.resolve().as_uri()
    page.goto(base+'#'+section[0])
    def wait(k):
        try:page.wait_for_function("k=>document.body.dataset.page===k && !!document.querySelector('#doc h1')",arg=k,timeout=5000)
        except Exception:
            print('page failure',k,errors,str(page.locator('#doc').text_content())[:120])
            raise
        page.evaluate("document.fonts.ready")
    def screen(k,name):
        wait(k)
        report=page.evaluate("""()=>{
        const rect=el=>el.getBoundingClientRect(), test=el=>[el.className,el.clientWidth,el.scrollWidth,el.clientHeight,el.scrollHeight];
        const all=Array.from(document.querySelectorAll('.center,.inspector,.tableWrap,.graph,#rail,.canvas,.head,header,body,.benchCard,.summaryPage,.benchNum,.benchCopy,.proofsheet'));
        const crops=all.filter(el=>el.scrollWidth-el.clientWidth>3||el.scrollHeight-el.clientHeight>3).map(test)
        const bad=Array.from(document.querySelectorAll('.svgtxt text')).filter(t=>{const b=t.getBoundingClientRect(),v=rect(t.closest('svg'));return b.left<v.left-1||b.right>v.right+1||b.bottom>v.bottom+2||b.top<v.top-1}).map(x=>x.textContent);
        return {title:document.querySelector('h1').innerText,overflow:crops,bad,rootWidth:document.documentElement.scrollWidth,clientWidth:window.innerWidth}}""")
        print(k,'overflow',str(report['overflow'])[:215],'outside',str(report['bad'])[:115],flush=True)
        if report['rootWidth']>W+1:raise ValueError('page width')
        if errors:raise ValueError(errors[:3])
        if directory:
            directory.mkdir(parents=True,exist_ok=True)
            page.screenshot(path=str(directory/(name+'.png')),animations='disabled',full_page=W<851)
        return report
    reports=[]
    for k in section:
        if k!=section[0]:page.evaluate("k=>location.hash=k",k)
        reports.append(screen(k,SECTIONS[k]))
        if samples and k=='proof':
            for button,n in zip(['定位孔','步进周期','探头滤波','读出采样'],['20-定位孔间距断言','21-步进周期断言','22-滤波上界断言','23-采样提前断言']):
                before=page.locator('body').get_attribute('data-rendered')
                page.get_by_role('button',name=button,exact=True).first.click()
                page.wait_for_function('r=>document.body.dataset.rendered!==r',arg=before)
                reports.append(screen(k,n))
        if samples and k=='analog':
            for v in ('1','0'):
                before=page.locator('body').get_attribute('data-rendered')
                page.locator('[data-action="frequency"][data-value="'+v+'"]').click()
                page.wait_for_function('r=>document.body.dataset.rendered!==r',arg=before)
                if v=='1':reports.append(screen(k,'24-模拟幅频响应'))
        if samples and k in ('digital','analog','mixed','width','route','probe','inspect'):
            key,v,label={'digital':('digital',2,'11-数字周期过短'),'analog':('analog',4,'12-模拟参数越限'),'mixed':('mixed',19,'13-混合采样过早'),
            'width':('width',0,'14-线宽原值对照'),'route':('hole',1,'15-配置线避让'),'probe':('probe',1,'16-线宽临界试验'),'inspect':('diff',1,'17-额外检出')}[k]
            before=page.locator('body').get_attribute('data-rendered')
            if k in ('digital','analog','mixed'):page.locator('select[data-change='+key+']').select_option(str(v))
            else:page.locator('[data-action="'+key+'"][data-value="'+str(v)+'"]').first.click()
            page.wait_for_function('r=>document.body.dataset.rendered!==r',arg=before)
            reports.append(screen(k,label))
    context.close()
    return reports

def run():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=u/'preview/统一规则工作台.html')
    p.add_argument('--dir',type=Path,default=u/'renders')
    p.add_argument('--width',type=int,default=1600);p.add_argument('--height',type=int,default=1000)
    p.add_argument('--scale',type=float,default=1);p.add_argument('--samples',action='store_true')
    p.add_argument('--layout-report',type=Path)
    p.add_argument('keys',nargs='*')
    a=p.parse_args()
    with sync_playwright()as driver:
        browser=driver.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True,
            args=['--disable-background-networking','--no-default-browser-check'])
        reports=make(browser,a.source,a.dir,a.keys or list(SECTIONS.keys()),a.width,a.height,a.scale,samples=a.samples)
        browser.close()
        if a.layout_report:a.layout_report.write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf8')
if __name__=='__main__':run()
