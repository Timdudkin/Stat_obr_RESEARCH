"""Real Chromium, React UI, FastAPI/SQLite, synthetic education/sales/ecology.
No medical records and no fake server responses. The local bridge only avoids
unavailable loopback HTTP between browser and the isolated Python app.
"""
from __future__ import annotations
import base64, os, sys, tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'backend'))

DATA={
 'education.csv':'student,group,math,reading,extra\n'+''.join(f'{i:03d},{"A" if i<=16 else "B"},{40+2*i+(i%4)},{38+2*i+(i%5)*3},{"" if i%5==0 else 1}\n' for i in range(1,33)),
 'commerce.csv':'order_id,region,revenue,cost\n'+''.join(f'O{i:03d},{"North" if i<=18 else "South"},{102+i*12+(i%4)},{40+i*4+(i%3)}\n' for i in range(1,37)),
 'environment.csv':'station,period,pm25,temp\n'+''.join(f'Q{i:02d},{period},{16+i+(6+i%3 if period=="after" else 0)},{17+i/3:.2f}\n' for i in range(1,17) for period in ('before','after')),
}

def run(output:Path):
 output.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='statobr26_e2e_') as td:
  os.environ['STOBR_DATA_DIR']=str(Path(td)/'projects')
  from api.server import app
  with TestClient(app) as client, sync_playwright() as pw:
   def ok(r):
    assert r.status_code in (200,201),r.text
    return r.json()
   projects={}
   for filename,raw in DATA.items():
    pid=ok(client.post('/api/projects',json={'name':filename.removesuffix('.csv').capitalize()}))['id']
    did=ok(client.post(f'/api/projects/{pid}/datasets',files={'file':(filename,raw.encode(),'text/csv')}))['id']
    projects[filename]=(pid,did)
   def relay(req):
    url=req.get('url','')
    if not url.startswith('/api/'):
     return {'status':404,'body':'{}','headers':{'content-type':'application/json'}}
    data=req.get('data') or {}
    if data.get('kind')=='form':
     response=client.request(req.get('method','GET'),url,files={'file':(data['name'],base64.b64decode(data['base64']))})
    else:
     response=client.request(req.get('method','GET'),url,content=data.get('text') if data else None,headers=req.get('headers') or {})
    return {'status':response.status_code,'body':response.text,'headers':{'content-type':response.headers.get('content-type','application/json')}}
   browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1460,'height':1000},device_scale_factor=1)
   page.set_default_timeout(20000)
   errors=[]
   page.on('pageerror',lambda e:errors.append(str(e)))
   page.on('console',lambda m: errors.append(m.text) if m.type=='error' else None)
   page.expose_function('backendBridge',relay)
   page.set_content('<!doctype html><html lang="ru"><head></head><body><div id="root"></div></body></html>')
   page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
   for js in ('react.production.min.js','react-dom.production.min.js'):
    page.add_script_tag(content=(ROOT/'dist/vendor'/js).read_text())
   page.add_script_tag(content='''window.fetch=async function(url,opt){opt=opt||{};let data=null;if(opt.body instanceof FormData){const f=opt.body.get('file');const a=await f.arrayBuffer();let raw='';for(const n of new Uint8Array(a))raw+=String.fromCharCode(n);data={kind:'form',name:f.name,base64:btoa(raw)}}else if(opt.body){data={kind:'text',text:opt.body}}const r=await window.backendBridge({url:String(url),method:opt.method||'GET',headers:opt.headers||{},data});return new Response(r.body,{status:r.status,headers:r.headers})}''')
   page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
   page.get_by_role('heading',name='Ваши исследования').wait_for(timeout=30000)
   def open_project(filename):
    page.locator('.project-card').filter(has_text=filename.removesuffix('.csv').capitalize()).click()
    page.get_by_role('button',name='Простой анализ',exact=True).click()
    page.get_by_role('heading',name='От таблицы до понятного вывода').wait_for()
    page.get_by_label('Показатель быстрого анализа').wait_for()
   def calculate():
    page.get_by_role('button',name='Рассчитать',exact=True).click()
    page.locator('[data-testid="quick-result"]').wait_for(timeout=30000)
   open_project('education.csv')
   page.get_by_role('button',name='Проверить связь').click()
   page.get_by_label('Показатель быстрого анализа').select_option('math')
   page.get_by_label('Второй показатель').select_option('reading')
   page.screenshot(path=str(output/'01_education_guided_setup.png'),full_page=True)
   calculate()
   assert 'Корреляция' in page.locator('[data-testid="quick-result"]').inner_text()
   page.screenshot(path=str(output/'02_education_correlation_result.png'),full_page=True)
   page.locator('.quick-optional input').check()
   calculate()
   page.get_by_text('Сравнение сценариев:').wait_for()
   page.screenshot(path=str(output/'03_education_comparison.png'),full_page=True)
   page.get_by_role('button',name='Сохранить расчёт и схему').click()
   page.get_by_text('Результат и схема сохранены').wait_for()
   page.screenshot(path=str(output/'04_education_saved.png'),full_page=True)
   page.get_by_role('button',name='Открыть расширенный редактор').click()
   page.get_by_role('heading',name='Исполняемые исследовательские процессы').wait_for()
   assert page.get_by_role('button',name='Показать дополнительные инструменты').count()==0
   page.get_by_label('Сохранённые workflows').select_option(index=1)
   page.get_by_role('button',name='Проверить и вычислить').click()
   page.get_by_text('Граф проверен: вычисления выполнены без сохранения').wait_for()
   page.get_by_text('Сравнение аналитических ветвей').wait_for()
   page.screenshot(path=str(output/'05_advanced_comparison.png'),full_page=True)
   page.get_by_role('button',name='Запустить и записать в историю').click()
   page.get_by_text('Запуск сохранён в истории').wait_for()
   page.locator('.wf-run-link').first.click()
   page.get_by_text('Сравнение аналитических ветвей').wait_for()
   page.screenshot(path=str(output/'05a_historical_result.png'),full_page=True)
   # Switch from the global project selector, not from a removed fake UI.
   page.get_by_label('Выбрать проект').select_option(projects['commerce.csv'][0])
   page.get_by_role('button',name='Простой анализ',exact=True).click()
   page.get_by_role('button',name='Сравнить две группы').click()
   page.get_by_label('Показатель быстрого анализа').select_option('revenue')
   page.get_by_label('Столбец групп быстрого анализа').select_option('region')
   page.get_by_label('Группа A быстрого анализа').select_option('North')
   page.get_by_label('Группа B быстрого анализа').select_option('South')
   calculate()
   page.get_by_text('Разница B − A').wait_for()
   page.screenshot(path=str(output/'06_commerce_welch.png'),full_page=True)
   page.get_by_label('Выбрать проект').select_option(projects['environment.csv'][0])
   page.get_by_role('button',name='Простой анализ',exact=True).click()
   page.get_by_role('button',name='Сравнить до и после').click()
   page.get_by_label('Показатель быстрого анализа').select_option('pm25')
   page.get_by_label('Столбец групп быстрого анализа').select_option('period')
   page.get_by_label('Идентификатор быстрого анализа').select_option('')
   page.get_by_role('button',name='Рассчитать',exact=True).click()
   page.get_by_role('alert').filter(has_text='Для парного сравнения').wait_for()
   page.screenshot(path=str(output/'07a_paired_validation_error.png'),full_page=True)
   page.get_by_label('Идентификатор быстрого анализа').select_option('station')
   calculate()
   page.get_by_text('Разница B − A').wait_for()
   page.screenshot(path=str(output/'07_environment_paired.png'),full_page=True)
   # Explanation must be available but not overwhelm default result.
   page.locator('.quick-explain summary').click()
   page.get_by_text('p-value не является вероятностью').wait_for()
   page.screenshot(path=str(output/'08_explained_result.png'),full_page=True)
   page.set_viewport_size({'width':390,'height':844})
   page.screenshot(path=str(output/'09_mobile_guided.png'),full_page=True)
   page.get_by_role('button',name='Открыть меню').click()
   page.screenshot(path=str(output/'10_mobile_menu.png'),full_page=True)
   overflow=page.evaluate('document.documentElement.scrollWidth > window.innerWidth + 4')
   assert not overflow,'Horizontal overflow at mobile width'
   assert not errors,'JavaScript browser errors: '+repr(errors)
   browser.close()
   print('12 screenshots, 3 independent synthetic datasets, guided and expert path OK')

if __name__=='__main__':
 run(Path(sys.argv[1]) if len(sys.argv)>1 else Path('/mnt/data/statobr_26_screens'))
