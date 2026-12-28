"""Read-only offline testing of the local page. Only a temporary export is written."""
from pathlib import Path
import os,re,json,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from urllib.parse import unquote
from playwright.sync_api import sync_playwright
from render import SECTIONS
DEFAULT=Path(__file__).resolve().parents[1]/'统一规则工作台.html'
def verify(source):
    source=source.resolve()
    root=source.parent
    issues=[];refs=set();exported=set()
    with sync_playwright() as driver,tempfile.TemporaryDirectory()as dest:
        browser=driver.chromium.launch(headless=True,executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',
            args=['--disable-background-networking','--no-default-browser-check'])
        ctx=browser.new_context(viewport=dict(width=1570,height=1020),accept_downloads=True,locale='zh-CN',reduced_motion='reduce')
        ctx.set_offline(True)
        p=ctx.new_page()
        p.on('pageerror',lambda e:issues.append(str(e)))
        p.on('requestfailed',lambda r:issues.append(r.url[:115]))
        p.set_default_timeout(9500)
        p.goto(source.as_uri()+'#board')
        def stable(k=None,prev=None):
            p.wait_for_function("""([k,v])=>!!document.querySelector('#doc h1')&&
                (!k||document.body.dataset.page===k)&&(!v||document.body.dataset.rendered!==v)""",arg=[k,prev])
            assert not issues,issues
            trouble=p.evaluate("""()=>{const doc=document.querySelector('#doc');
            let b=/NaN|undefined|Infinity|\\[object Object\\]/.exec(doc.innerText);
            return b?doc.innerText.slice(Math.max(0,b.index-40),b.index+45):''}""")
            assert not trouble,(k,trouble)
            links=p.eval_on_selector_all('#doc a[href]',"anchors=>anchors.map(a=>a.getAttribute('href'))")
            for f in links:
                if f.startswith('#'):
                    assert f[1:] in SECTIONS,f
                elif not f.startswith('https://'):
                    refs.add(f)
            assert p.evaluate('document.documentElement.scrollWidth<=window.innerWidth+1')
        def navigate(page):
            if p.get_attribute('body','data-page')!=page:
                p.locator('#nav a[href="#'+page+'"]').click()
            stable(page)
        def action(key,value=None,target=None):
            selector='[data-action="'+key+'"]'+('' if value is None else '[data-value="'+str(value)+'"]')
            last=p.get_attribute('body','data-rendered')
            p.locator(selector).first.click()
            stable(target,last)
        def choose(key,value):
            base=p.get_attribute('body','data-rendered')
            p.locator('[data-change="'+key+'"]').select_option(str(value))
            stable(None,base)
        def search(key,value):
            base=p.get_attribute('body','data-rendered')
            el=p.locator('#'+key);el.fill(value);el.press('Enter')
            stable(None,base)
        def download(page):
            with p.expect_download()as info:p.locator('#export').click()
            path=Path(dest)/(page+'.json')
            info.value.save_as(path)
            reading=json.loads(path.read_bytes())
            assert reading['scope']==page and reading['releaseAllowed'] is False and reading['payload']and len(reading['source'])==64,page
            exported.add(page)
        stable('board')
        for page in SECTIONS:
            navigate(page);download(page)
        print('offline navigation and exports',len(exported),flush=True)
        p.locator('#guide').click()
        assert p.locator('#manual').is_visible() and 'Systems Modeling Language Version 2' in p.locator('#text').inner_text()
        p.locator('#quit').click()
        assert not p.locator('#manual').is_visible()
        for key,page,count in [('stage','board',4),('width','width',3),('hole','route',2),('probe','probe',2)]:
            navigate(page)
            for i in range(count):action(key,i)
        cases=0
        for group,n in [('digital',11),('analog',7),('mixed',20)]:
            navigate(group)
            for i in range(n):
                choose(group,i)
                assert p.evaluate('([g,i])=>sel[g]===i',[group,i])
                if group=='analog':action('frequency',1);action('frequency',0)
                a=p.locator('button[data-action=proofFocus]').first.get_attribute('data-value')
                assert a and p.evaluate('async a=>(await ledger()).index.has(a)',a),a
                assert p.evaluate("""([g,i])=>{const row=D.measure[g][i],main=document.querySelector('h1');
                    return !!main&&row.ok===(!row.failed.length)&&document.querySelector('select[data-change="'+g+'"]').selectedIndex===i}""",[group,i])
                if i==n-1:
                    action('proofFocus',a,'proof')
                    assert p.locator('.rowcap b').inner_text()==a
                cases+=1
        print('digital, analog, mixed vectors',cases,flush=True)
        for ui,i in [('digital',2),('analog',4),('mixed',19)]:
            navigate('summary')
            action('benchCase',ui+':'+str(i),ui)
            assert p.evaluate('key=>!D.measure[key][sel[key]].ok',ui)
        navigate('proof');action('proofClear')
        assert p.evaluate('lastFilter.length')==84471
        choose('proofScope','circuit')
        assert p.evaluate('lastFilter.length')==480
        choose('proofQuality','no')
        assert p.evaluate('lastFilter.length')==74
        choose('proofLaw','MaximumTime')
        assert p.evaluate("lastFilter.every(id=>D.rollup.definitions===13)") and p.evaluate('lastFilter.length')>0
        action('proofClear')
        search('proofText','TighterWidths00::line0000Lo')
        assert p.evaluate('lastFilter.length')==1 and '0.1524' in p.locator('.substitute').inner_text()
        search('proofText','z__does_not_exist__z')
        assert p.evaluate('lastFilter.length')==0
        action('proofFocus','P17B01F0001::space00106')
        action('lookup',None,'native')
        assert p.evaluate("sel.row===106&&sel.doc==='P17B01'")
        search('query','err106')
        assert p.locator('tbody tr').count()==1
        action('proofFocus',None,'proof')
        assert p.locator('.rowcap b').inner_text()=='P17B01F0001::space00106'
        navigate('native')
        action('resetSearch')
        action('mode',1)
        assert p.locator('tbody tr').count()==4
        choose('pack',12);choose('doc','P12B02');action('mode',0);choose('filter','Track Error')
        assert '走线宽度' in p.locator('aside.inspector').inner_text()
        action('proofFocus',None,'proof')
        assert 'Selected' in p.locator('.rowcap b').inner_text()
        navigate('native');choose('pack',1);choose('doc','P01B01');search('query','e1592')
        choose('filter','Differential Pair Error')
        assert '差分间距' in p.locator('aside.inspector').inner_text()
        choose('pack',3);choose('doc','P03S01');action('mode',1)
        assert '原理图关联配置' in p.locator('aside.inspector').inner_text()
        navigate('inspect');action('diff',1);action('diffRow',14);action('diff',0);action('diffRow',303)
        action('lookup',None,'native')
        assert p.evaluate('sel.row===D.investigations[303][1]&&sel.doc===D.investigations[303][0]')
        navigate('inventory');action('project',17);action('gotoDoc','P17S01','native')
        assert p.evaluate("sel.doc==='P17S01'&&sel.pack===17")
        print('proof and native filters, traceability and sparse cases verified',flush=True)
        result=p.evaluate(r"""async()=>{
          const a=await ledger(),broken=[],paths=new Set(),k=new Set();let count=0,models=0,dimensions=0,geo=0;
          const expect=x=>{if(!a.index.has(x))broken.push(x)};
          for(const file of a.files){
            paths.add('suite/models/'+file[0]);paths.add('suite/results/'+file[0].replace(/\.sysml$/,'.json'));
            paths.add('suite/plans/'+file[0].replace(/\.sysml$/,'.json'))
          }
          for(const d of Object.values(D.docs)){
             const raw=await records(d.id);
             if(raw.issues.length!==d.count||raw.rules.length!==d.definitions+d.selectors+d.sheetCount)broken.push(d.id);
             paths.add('suite/models/'+d.path+'/'+d.id+'Index.sysml')
             if(d.sheetRule)paths.add('suite/models/'+d.sheetRule)
             for(const [first,last,file] of [...d.files.Rule,...d.files.Finding])paths.add('suite/models/'+d.path+'/'+file+'.sysml')
             for(let i=0;i<raw.rules.length;i++){
                const item=raw.rules[i];let src=nativeRule(d,item,i);
                if(src.includes('undefined')||!src.includes('suite/models/'))broken.push(d.id+'/rule/'+i)
                models++;
             }
             for(let i=0;i<raw.issues.length;i++){
               const q=raw.issues[i],num=(v,w)=>String(v).padStart(w,'0'),dim=raw.dimensions[i]||[];
               const group=d.groups.find(g=>g.category===(d.kind==='pcb'?q.errorType:'Schematic')&&g.nativeRule===(d.kind==='pcb'?q.ruleName||'':q.rule)&&g.severity===(d.kind==='pcb'?'violation':q.type));
               if(!group) broken.push(d.id+':'+i);
               else expect(d.id+'Index::'+group.id+'Clear');
               if(dim.length)for(const row of dim){expect(d.id+'Selected'+num(Math.floor(row[4]/115),4)+'::tested'+num(row[4],5)+'Min');dimensions++}
               else if(q.clearance>0&&typeof q.minDistance==='number')expect(d.files.Finding.find(v=>v[0]<=i&&i<=v[1])[2]+'::space'+num(i,5));
               if(raw.geometry[i]){
                 let n=raw.geometry[i][5];let key=d.id+'Geometry'+num(Math.floor(n/185),4)+'::pair'+num(n,5)+'Clear';expect(key);
                 if(a.index.has(key)&&a.rows[a.index.get(key)][7].row!==i)broken.push('misbound '+key);geo++;
               }
               if(i===0||i===raw.issues.length-1||q.clearance===0||dim.length>0){
                  let html=nativeIssue(d,q,i,raw);
                  for(const b of html.matchAll(/data-action="proofFocus" data-value="([^"]+)"/g))expect(b[1])
               }
               count++;
             }
          }
          return {rows:count,models,dimensions,geo,paths:[...paths],fail:broken.slice(0,6),miss:broken.length}
        }""")
        refs.update(result.pop('paths'))
        print('mapping',result,flush=True)
        assert result==dict(rows=55290,models=15272,dimensions=1014,geo=30128,fail=[],miss=0)
        missing=[f for f in refs if not (root/unquote(f)).is_file()]
        assert not missing,(len(missing),sorted(missing)[:12])
        print('relative model and evidence paths',len(refs),flush=True)
        for w,h in [(1366,768),(1024,768),(390,844)]:
            p.set_viewport_size({'width':w,'height':h})
            for k in SECTIONS:
                if w<1100:p.locator('#menu').click()
                navigate(k)
                assert p.evaluate('document.documentElement.scrollWidth<=window.innerWidth+1'),(w,k)
                assert p.evaluate("document.querySelector('h1').getBoundingClientRect().height>1")
            print('responsive',w,h,'views',len(SECTIONS),flush=True)
        assert not issues,issues
        browser.close()
if __name__=='__main__':
    verify(Path(sys.argv[1]) if len(sys.argv)>1 else DEFAULT)
