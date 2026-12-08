"""Studio 2.8: real React/Chromium with TestClient bridge to full FastAPI/SQLite.
No mocked statistical results; synthetic education, commerce and environmental data.
"""
from __future__ import annotations
import base64, os, sys, tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'backend'))
DATA={
 'education.csv':'student,group,math,reading,completed\n'+''.join(f'{i:03d},{"A" if i<=18 else "B"},{45+2*i+(i%5) if i%7 else ""},{44+2*i+(i%4)*2},{"yes" if i%3 else "no"}\n' for i in range(1,37)),
 'commerce.csv':'order_id,region,revenue,cost,channel\n'+''.join(f'O{i:03d},{["North","South","West"][i%3]},{100+i*13+(i%3)},{60+i*6 if i%8 else ""},{"online" if i%2 else "store"}\n' for i in range(1,43)),
 'environment.csv':'station,period,pm25,temperature,alert\n'+''.join(f'Q{i:03d},{period},{15+i+(6+i%3 if period=="after" else 0)},{17+i/4+(1 if period=="after" else 0):.2f},{"yes" if i%4==0 else "no"}\n' for i in range(1,17) for period in ('before','after')),
}

def run(out:Path):
 out.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='statobr27_browser_') as td:
  os.environ['STOBR_DATA_DIR']=str(Path(td)/'projects')
  from api.server import app
  with TestClient(app) as client, sync_playwright() as pw:
   def good(r):
    assert r.status_code in (200,201),r.text
    return r.json()
   ids={}
   for filename,csv in DATA.items():
    pid=good(client.post('/api/projects',json={'name':filename[:-4].capitalize()}))['id']
    did=good(client.post(f'/api/projects/{pid}/datasets',files={'file':(filename,csv.encode(),'text/csv')}))['id']
    ids[filename]=(pid,did)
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
   page=browser.new_page(viewport={'width':1480,'height':1040},device_scale_factor=1)
   page.set_default_timeout(16000)
   errors=[]
   page.on('pageerror',lambda e: errors.append(str(e)))
   page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
   page.expose_function('backendBridge',relay)
   page.set_content('<!doctype html><html lang="ru"><head></head><body><div id="root"></div></body></html>')
   page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
   for js in ('react.production.min.js','react-dom.production.min.js'):
    page.add_script_tag(content=(ROOT/'dist/vendor'/js).read_text())
   page.evaluate('''window.fetch=async function(url,opt={}){let data={};if(opt.body instanceof FormData){const f=opt.body.get('file');const a=await f.arrayBuffer();let raw='';for(const n of new Uint8Array(a))raw+=String.fromCharCode(n);data={kind:'form',name:f.name,base64:btoa(raw)}}else if(opt.body){data={kind:'text',text:opt.body}}const r=await window.backendBridge({url:String(url),method:opt.method||'GET',headers:opt.headers||{},data});return new Response(r.body,{status:r.status,headers:r.headers})}''')
   page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
   page.get_by_role('heading',name='Ваши исследования').wait_for()
   page.locator('.project-card').filter(has_text='Education').click()
   page.get_by_role('button',name='Описать данные',exact=True).click()
   page.get_by_role('heading',name='Описать всю таблицу за один расчёт').wait_for()
   page.locator('.ds-select-top strong').wait_for()
   page.screenshot(path=str(out/'01_education_all_indicators.png'),full_page=True)
   page.get_by_role('button',name='Рассчитать описательную статистику').click()
   page.locator('[data-testid="descriptive-results"]').wait_for()
   assert page.get_by_text('показателей описаны').count() or 'показателей описаны' in page.locator('[data-testid="descriptive-results"]').inner_text()
   page.screenshot(path=str(out/'02_education_summary.png'),full_page=True)
   with page.expect_download() as download_info:
    page.get_by_role('button',name='CSV').click()
   download=download_info.value
   download.save_as(str(out/'descriptive_summary_export.csv'))
   csv=(out/'descriptive_summary_export.csv').read_text(encoding='utf-8-sig')
   assert 'math' in csv and 'Среднее' in csv, csv[:300]
   for extension,label in (('docx','Отчёт Word'),('pdf','Отчёт PDF')):
    with page.expect_download() as item:
     page.get_by_role('button',name=label).click()
    item.value.save_as(str(out/('education_report.'+extension)))
    assert (out/('education_report.'+extension)).stat().st_size>5000
   from docx import Document
   assert 'Описательная статистика' in ' '.join(x.text for x in Document(out/'education_report.docx').paragraphs)
   import fitz
   with fitz.open(out/'education_report.pdf') as pdf:
    assert 'Описательная статистика' in pdf[0].get_text()
   page.get_by_role('button',name='Распределения').click()
   page.get_by_label('Показатель для распределения').select_option('math')
   page.get_by_text('Распределение по интервалам').wait_for()
   page.screenshot(path=str(out/'03_education_histogram.png'),full_page=True)
   page.get_by_label('Вид распределения').select_option('box')
   page.locator('.ds-shape svg[aria-label^="Boxplot"]').wait_for()
   page.screenshot(path=str(out/'03a_education_boxplot.png'),full_page=True)
   page.get_by_label('Вид распределения').select_option('violin')
   page.locator('.ds-shape svg[aria-label^="Violin"]').wait_for()
   page.screenshot(path=str(out/'03b_education_violin.png'),full_page=True)
   page.get_by_label('Вид распределения').select_option('hist')
   page.get_by_label('Показатель для распределения').select_option('group')
   page.get_by_text('Таблица частот').wait_for()
   page.screenshot(path=str(out/'04_education_frequencies.png'),full_page=True)
   page.get_by_label('Группировать описательную статистику').select_option('group')
   page.get_by_label('Дополнительный признак группировки').select_option('completed')
   page.get_by_role('button',name='Рассчитать описательную статистику').click()
   page.get_by_role('button',name='По группам').click()
   page.get_by_text('Статистическая значимость различий здесь не оценивается.').wait_for()
   assert 'group: A' in page.locator('.ds-results').inner_text()
   assert 'completed: yes' in page.locator('.ds-results').inner_text()
   page.screenshot(path=str(out/'05_education_groups.png'),full_page=True)
   page.get_by_role('button',name='Только количественные').click()
   page.get_by_role('button',name='Рассчитать описательную статистику').click()
   page.get_by_label('Название набора показателей').fill('Учебные количественные показатели')
   page.get_by_role('button',name='Сохранить набор').click()
   page.get_by_text('Набор показателей сохранён.').wait_for()
   page.screenshot(path=str(out/'06_saved_indicator_set.png'),full_page=True)
   page.get_by_role('button',name='Только категории').click()
   page.get_by_label('Набор показателей').select_option(label='Учебные количественные показатели')
   assert page.locator('.ds-select-top strong').inner_text().startswith('Показатели: 2'),page.locator('.ds-select-top strong').inner_text()
   page.get_by_label('Выбрать проект').select_option(ids['commerce.csv'][0])
   page.get_by_role('button',name='Описать данные',exact=True).click()
   page.get_by_role('heading',name='Описать всю таблицу за один расчёт').wait_for()
   page.get_by_role('button',name='Рассчитать описательную статистику').click()
   page.locator('[data-testid="descriptive-results"]').wait_for()
   page.screenshot(path=str(out/'07_commerce_summary.png'),full_page=True)
   page.get_by_label('Выбрать проект').select_option(ids['environment.csv'][0])
   page.get_by_role('button',name='Описать данные',exact=True).click()
   page.get_by_role('heading',name='Описать всю таблицу за один расчёт').wait_for()
   assert 'Показатели: 4 из 5' in page.locator('.ds-select-top strong').inner_text()  # station ID excluded
   page.get_by_label('Группировать описательную статистику').select_option('period')
   page.get_by_role('button',name='Рассчитать описательную статистику').click()
   page.get_by_role('button',name='По группам').click()
   page.screenshot(path=str(out/'08_environment_by_period.png'),full_page=True)
   page.get_by_label('Шкала period').select_option('ordinal')
   page.get_by_label('Порядок категорий period').fill('before, after')
   page.get_by_role('button',name='Рассчитать описательную статистику').click()
   page.get_by_role('button',name='Распределения').click()
   page.get_by_label('Показатель для распределения').select_option('period')
   assert '100' in page.locator('.ds-frequency').inner_text()
   page.screenshot(path=str(out/'08a_ordered_categories.png'),full_page=True)
   page.set_viewport_size({'width':390,'height':844})
   page.get_by_role('heading',name='Описать всю таблицу за один расчёт').wait_for()
   page.screenshot(path=str(out/'09_mobile_390px.png'),full_page=True)
   if errors:raise AssertionError('Browser errors: '+str(errors))
   print('DESCRIPTIVE STUDIO 2.8 BROWSER PASS: education, commerce, environment, presets, grouping, mobile')
   browser.close()

if __name__=='__main__':
 run(Path(sys.argv[1] if len(sys.argv)>1 else '/mnt/data/statobr_28_browser'))
