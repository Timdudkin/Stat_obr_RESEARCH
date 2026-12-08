"""Audit regression: numeric coded 0/1 groups and robust quick calculation."""
import base64, os, sys, tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'backend'))

def main(out:Path):
 out.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory() as td:
  os.environ['STOBR_DATA_DIR']=str(Path(td)/'projects')
  from api.server import app
  with TestClient(app) as client, sync_playwright() as pw:
   r=client.post('/api/projects',json={'name':'Аудит данных'})
   assert r.status_code==201,r.text
   pid=r.json()['id']
   values='student_id,flag,score,bonus,pair\n'+''.join(f'{i},{i%2},{i*2+3+(i%3)},{i%4},{(i-1)//2}\n' for i in range(1,31))
   r=client.post(f'/api/projects/{pid}/datasets',files={'file':('numeric_groups.csv',values.encode(),'text/csv')})
   assert r.status_code==201,r.text
   def relay(req):
    data=req.get('data') or {}
    res=client.request(req.get('method','GET'),req['url'],content=data.get('text') if data else None,headers=req.get('headers') or {})
    return {'status':res.status_code,'body':res.text,'headers':{'content-type':res.headers.get('content-type','application/json')}}
   browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1400,'height':900})
   page.set_default_timeout(25000)
   page_errors=[];page.on('pageerror',lambda error:page_errors.append(str(error)))
   page.expose_function('backendBridge',relay)
   page.set_content('<html><body><div id="root"></div></body></html>')
   page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
   for name in ('react.production.min.js','react-dom.production.min.js'):
    page.add_script_tag(content=(ROOT/'dist/vendor'/name).read_text())
   page.add_script_tag(content="""window.fetch=async (url,opts={})=>{const r=await window.backendBridge({url:String(url),method:opts.method||'GET',headers:opts.headers||{},data:{text:opts.body||null}});return new Response(r.body,{status:r.status,headers:r.headers})};""")
   page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
   page.locator('.project-card').first.click()
   page.get_by_role('button',name='Простой анализ',exact=True).click()
   page.get_by_role('heading',name='Проверьте качество данных').wait_for()
   page.get_by_role('link',name='Дополнительный анализ').click()
   page.get_by_role('button',name='Сравнить две группы').click()
   page.locator('[aria-label="Столбец групп быстрого анализа"]').select_option('flag')
   opts=page.locator('[aria-label="Группа A быстрого анализа"] option').all_text_contents()
   assert {'0','1'} <= set(opts),opts
   page.get_by_label('Показатель быстрого анализа').select_option('score')
   page.get_by_label('Группа A быстрого анализа').select_option('0')
   page.get_by_label('Группа B быстрого анализа').select_option('1')
   page.screenshot(path=str(out/'01_numeric_group_options.png'),full_page=True)
   page.get_by_role('link',name='Результат и отчёт').click()
   page.get_by_role('button',name='Рассчитать',exact=True).click()
   page.get_by_test_id('quick-result').wait_for()
   assert 'Разница B' in page.get_by_test_id('quick-result').inner_text()
   page.screenshot(path=str(out/'02_numeric_group_result.png'),full_page=True)
   # A calculation started for a previous goal may finish after the researcher
   # chooses a new goal. Its result must not reappear in the new task.
   page.evaluate("""window.__delayQuick=true;const oldFetch=window.fetch;window.fetch=async(url,opt)=>{const res=await oldFetch(url,opt);if(window.__delayQuick&&String(url).endsWith('/workflows/preview'))await new Promise(resolve=>setTimeout(resolve,550));return res};""")
   page.get_by_role('link',name='Дополнительный анализ').click()
   page.get_by_role('button',name='Построить график').click()
   page.get_by_role('link',name='Результат и отчёт').click()
   page.get_by_role('button',name='Рассчитать',exact=True).click()
   page.get_by_role('link',name='Дополнительный анализ').click()
   page.get_by_role('button',name='Проверить связь').click()
   page.wait_for_timeout(900)
   page.get_by_role('link',name='Результат и отчёт').click()
   assert page.get_by_test_id('quick-result').count()==0,'Stale chart result reappeared after goal change'
   assert page.get_by_role('alert').count()==0,'Stale chart error surfaced after switching goal'
   page.get_by_role('link',name='Дополнительный анализ').click()
   page.get_by_role('button',name='Сравнить до и после').click()
   page.get_by_label('Идентификатор быстрого анализа').select_option('')
   page.get_by_role('button',name='Рассчитать и посмотреть результат').click()
   page.get_by_role('alert').filter(has_text='Для парного сравнения').wait_for()
   page.get_by_role('link',name='Дополнительный анализ').click()
   page.get_by_label('Идентификатор быстрого анализа').select_option('pair')
   page.get_by_role('button',name='Рассчитать и посмотреть результат').click()
   page.get_by_test_id('quick-result').wait_for()
   assert 'Пар: 15' in page.get_by_test_id('quick-result').inner_text()
   assert not page_errors,page_errors
   assert page.get_by_test_id('ui-root-recovery').count()==0
   page.screenshot(path=str(out/'05_old_calculation_does_not_override_new_goal.png'),full_page=True)
   print('PASS: numeric groups, Welch, stale quick result discarded; no JS errors')
   browser.close()

if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else Path('/mnt/data/statobr_283_audit/browser'))
