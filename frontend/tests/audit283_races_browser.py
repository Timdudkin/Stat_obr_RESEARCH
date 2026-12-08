"""Adversarial async browser test: stale project & table HTTP responses."""
import os,sys,tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'backend'))

def main(out):
 out=Path(out);out.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory() as td:
  os.environ['STOBR_DATA_DIR']=str(Path(td)/'projects')
  from api.server import app
  with TestClient(app) as c,sync_playwright() as pw:
   A=c.post('/api/projects',json={'name':'Slow Alpha'}).json()['id']
   B=c.post('/api/projects',json={'name':'Fast Beta'}).json()['id']
   C=c.post('/api/projects',json={'name':'Empty Gamma'}).json()['id']
   def dataset(pid,name,body):
    r=c.post(f'/api/projects/{pid}/datasets',files={'file':(name+'.csv',body.encode(),'text/csv')})
    assert r.status_code==201,r.text
    return r.json()['id']
   a=dataset(A,'alpha','name,score\nALPHA,1\n')
   b=dataset(B,'beta','name,score\nBETA,2\n')
   b2=dataset(B,'second','name,score\nSECOND,3\n')
   def relay(req):
    data=req.get('data') or {};r=c.request(req.get('method','GET'),req['url'],content=data.get('text') if data else None,headers=req.get('headers') or {})
    return {'status':r.status_code,'body':r.text,'headers':{'content-type':r.headers.get('content-type','application/json')}}
   browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1370,'height':880});page.set_default_timeout(15000)
   errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.expose_function('backendBridge',relay)
   page.set_content('<html><body><div id="root"></div></body></html>')
   page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
   for name in ('react.production.min.js','react-dom.production.min.js'):
    page.add_script_tag(content=(ROOT/'dist/vendor'/name).read_text())
   page.add_script_tag(content=f'''window.fetch=async function(url,opts={{}}){{const r=await window.backendBridge({{url:String(url),method:opts.method||'GET',headers:opts.headers||{{}},data:{{text:opts.body||null}}}});if(String(url)==='/api/projects/{A}/datasets')await new Promise(ok=>setTimeout(ok,450));if(String(url).includes('/datasets/{b}/table')&&String(url).includes('search='))await new Promise(ok=>setTimeout(ok,450));return new Response(r.body,{{status:r.status,headers:r.headers}})}}''')
   page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
   page.locator('.project-card').filter(has_text='Slow Alpha').click()
   page.locator('select[aria-label="Выбрать проект"]').select_option(B)
   page.wait_for_timeout(800)
   assert page.locator('select[aria-label="Выбрать проект"]').input_value()==B
   assert page.locator('.crumb-current').first.inner_text()=='Fast Beta'
   # B's data remains active, Alpha's late response must not replace it.
   page.get_by_role('button',name='Наборы данных',exact=True).click()
   page.get_by_label('Активная таблица').select_option(b)
   page.get_by_label('Поиск по таблице').fill('BETA')
   page.get_by_label('Активная таблица').select_option(b2)
   page.wait_for_timeout(850)
   assert page.get_by_label('Активная таблица').input_value()==b2
   assert page.get_by_text('SECOND',exact=True).count()>0
   assert page.get_by_text('BETA',exact=True).count()==0
   assert not errors,errors
   assert page.get_by_test_id('ui-root-recovery').count()==0
   page.screenshot(path=str(out/'03_async_race_stays_on_new_dataset.png'),full_page=True)
   page.locator('select[aria-label="Выбрать проект"]').select_option(C)
   page.get_by_role('button',name='Простой анализ',exact=True).click()
   page.get_by_text('Пока нет таблиц',exact=True).wait_for(timeout=12000)
   page.wait_for_timeout(150)
   assert page.get_by_test_id('ui-root-recovery').count()==0
   assert not errors,errors
   page.screenshot(path=str(out/'04_empty_project_quick_mode.png'),full_page=True)
   print('PASS: late project/table responses discarded; empty project quick mode remains stable')
   browser.close()

if __name__=='__main__':main(sys.argv[1] if len(sys.argv)>1 else '/mnt/data/statobr_283_audit/browser')
