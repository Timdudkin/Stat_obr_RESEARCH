"""Acceptance: one place for fill/remove, safe previews, compact route, map and mobile."""
import os, sys, tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'backend'))

def main(out:Path):
 out.mkdir(parents=True, exist_ok=True)
 with tempfile.TemporaryDirectory() as td:
  os.environ['STOBR_DATA_DIR']=str(Path(td)/'projects')
  from api.server import app
  with TestClient(app) as client,sync_playwright() as pw:
   pid=client.post('/api/projects',json={'name':'Проверка общего блока пропусков'}).json()['id']
   csv='id,group,score,note\n1,A,1,ok\n2,B,,ok\n3,B,4,\n4,A,5,ok\n5,B,6,ok\n'
   r=client.post(f'/api/projects/{pid}/datasets',files={'file':('unified.csv',csv.encode(),'text/csv')});assert r.status_code==201,r.text
   did=r.json()['id'];base=f'/api/projects/{pid}/datasets/{did}'
   def relay(req):
    res=client.request(req.get('method','GET'),req['url'],content=(req.get('data') or {}).get('text'),headers=req.get('headers') or {})
    return {'status':res.status_code,'body':res.text,'headers':{'content-type':res.headers.get('content-type','application/json')}}
   browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1500,'height':980},accept_downloads=True)
   page.set_default_timeout(15000)
   errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
   page.on('dialog',lambda d:d.accept())
   page.expose_function('backendBridge',relay)
   page.set_content('<!doctype html><html lang="ru"><body><div id="root"></div></body></html>')
   page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
   for name in ('react.production.min.js','react-dom.production.min.js'):page.add_script_tag(content=(ROOT/'dist/vendor'/name).read_text())
   page.add_script_tag(content="""window.fetch=async(url,opt={})=>{const r=await window.backendBridge({url:String(url),method:opt.method||'GET',headers:opt.headers||{},data:{text:opt.body||null}});return new Response(r.body,{status:r.status,headers:r.headers})};""")
   page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
   page.locator('.project-card').first.click()
   page.get_by_role('button',name='Простой анализ',exact=True).click()
   page.get_by_role('heading',name='Проверьте качество данных').wait_for()
   assert page.locator('.quick-step').count()==5
   assert page.locator('.quick-quality-summary').count()==1
   assert page.locator('.quick-type-details').evaluate('(el)=>!el.open')
   page.screenshot(path=str(out/'00_desktop_overview.png'),full_page=True)
   assert page.get_by_role('heading',name='Что сделать с пропусками?').count()==1
   assert page.locator('.missing-action-tab').count()==2
   assert page.get_by_label('Метод заполнения пропусков').is_visible()
   assert page.locator('.quality-extra-tools').evaluate('(el)=>!el.open')
   page.get_by_role('button',name='Удалить строки').click()
   assert page.get_by_label('Проверить несколько столбцов').is_visible()
   assert page.get_by_label('Показатель с пропусками').count()==1
   page.get_by_label('Проверить несколько столбцов').check()
   page.get_by_role('button',name='Очистить выбор').click()
   page.locator('.missing-checklist label').filter(has_text='note').locator('input').check()
   page.get_by_role('button',name='Проверить результат').click()
   page.locator('.missing-action-body .preview-box .metric').first.wait_for()
   assert page.locator('.missing-action-body .preview-box .metric').count()==2
   assert '1' in page.locator('.missing-action-body .preview-box .metric').first.inner_text()
   page.get_by_role('button',name='Заполнить пропуски').click()
   assert page.get_by_label('Метод заполнения пропусков').is_visible()
   assert page.locator('.missing-action-body .preview-box').count()==0,'stale deletion preview was retained'
   page.get_by_label('Показатель с пропусками').select_option('score')
   page.get_by_role('button',name='Проверить результат').click()
   page.locator('.missing-action-body .preview-box').first.wait_for()
   assert page.locator('.missing-action-body .preview-box').count()==1
   page.get_by_role('button',name='Удалить строки').click()
   assert page.locator('.missing-action-body .preview-box').count()==0,'stale fill preview was retained'
   assert page.get_by_label('Показатель с пропусками').input_value()=='score'
   # In-flight preview must not re-appear when the user switches to deletion.
   page.get_by_role('button',name='Заполнить пропуски').click()
   page.evaluate('''() => {window.__statOriginalFetch=window.fetch;window.fetch=(url,opts)=>String(url).includes('/imputation/preview')?new Promise(resolve=>setTimeout(()=>resolve(window.__statOriginalFetch(url,opts)),500)):window.__statOriginalFetch(url,opts)}''')
   page.get_by_label('Показатель с пропусками').select_option('score')
   page.get_by_role('button',name='Проверить результат').click()
   page.get_by_role('button',name='Удалить строки').click()
   page.get_by_role('button',name='Заполнить пропуски').click()
   page.wait_for_timeout(850)
   assert page.locator('.missing-action-body .preview-box').count()==0,'late preview leaked across action mode'
   page.evaluate('''() => {window.fetch=window.__statOriginalFetch}''')
   page.get_by_label('Показатель с пропусками').select_option('score')
   page.get_by_role('button',name='Проверить результат').click()
   page.get_by_role('button',name='Заполнить ячейки (1) · новая версия').click()
   assert client.get(base+'/table').json()['total']==5
   assert client.get(base+'/table').json()['dataset']['current_version']==2
   page.get_by_role('heading',name='Проверьте качество данных').wait_for()
   page.get_by_role('button',name='Удалить строки').click()
   page.get_by_label('Показатель с пропусками').select_option('note')
   page.get_by_role('button',name='Проверить результат').click()
   page.get_by_role('button',name='Исключить строки (1) · новая версия').click()
   page.get_by_text('Пустых ячеек нет.',exact=False).wait_for()
   assert client.get(base+'/table').json()['total']==4
   assert client.get(base+'/table').json()['dataset']['current_version']==3
   page.get_by_role('link',name='Описание показателей').click()
   assert page.evaluate("location.hash")=='#quick-step-describe'
   page.screenshot(path=str(out/'01_desktop_after_fill.png'),full_page=True)
   page.set_viewport_size({'width':390,'height':844})
   page.screenshot(path=str(out/'02_mobile.png'),full_page=True)
   assert not page.evaluate('document.documentElement.scrollWidth>window.innerWidth'),'mobile horizontal overflow'
   assert not errors,errors
   assert page.get_by_test_id('ui-screen-recovery').count()==0
   browser.close()
   print('PASS 2.8.6: fill/delete toggling, previews cleared, mutation revision, 5 stages, map anchors, mobile, no JS exception')

if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else Path('/mnt/data/stat286_unified'))
