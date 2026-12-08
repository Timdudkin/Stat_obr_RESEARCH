"""3 independent domains through real React/Chromium + FastAPI/SQLite (sandbox HTTP bridge).
Each screenshot is rendered by actual Chromium, not a generated design mockup.
"""
from __future__ import annotations
import base64
import json
import os
import sys
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent/'backend'))


def csvs():
    edu='student,group,math,reading\n'+''.join(f'{i:03d},{"A" if i<=16 else "B"},{46+2*i+(i%4)*2},{43+2*i+(i%5)*4}\n' for i in range(1,33))
    sales='order_id,region,revenue,cost\n'+''.join(f'O{i:03d},{["North","South","West"][i%3]},{100+i*13+(i%3)*8},{32+i*4+(i%2)*6}\n' for i in range(1,37))
    env='station,period,pm25,temp\n'+''.join(f'Q{i:02d},{period},{13+i*1.4+(4+(i%4)*1.5 if period=="after" else 0):.2f},{19+i*.2+(period=="after")*.3:.2f}\n' for i in range(1,17) for period in ['before','after'])
    return {'education.csv':edu,'commerce.csv':sales,'environment.csv':env}


def run(output:Path):
    output.mkdir(parents=True,exist_ok=True)
    (output/'synthetic_inputs').mkdir(exist_ok=True)
    for filename,raw in csvs().items():
        (output/'synthetic_inputs'/filename).write_text(raw,encoding='utf-8')
    with tempfile.TemporaryDirectory(prefix='statobr25_browser_') as folder:
        os.environ['STOBR_DATA_DIR']=str(Path(folder)/'projects')
        from api.server import app
        with TestClient(app) as client, sync_playwright() as pw:
            def ok(r):
                assert r.status_code in (200,201),r.text
                return r.json()
            projects=[]
            for project,filename in [('Образование — результаты тестов','education.csv'),('Коммерция — структура выручки','commerce.csv'),('Экология — повторные наблюдения','environment.csv')]:
                pid=ok(client.post('/api/projects',json={'name':project}))['id']
                did=ok(client.post(f'/api/projects/{pid}/datasets',files={'file':(filename,csvs()[filename].encode(),'text/csv')}))['id']
                projects.append((pid,did,project))
            edu_id=projects[0][0]
            program=ok(client.post(f'/api/projects/{edu_id}/research',json={
                'name':'Исследование образовательных результатов',
                'question':'Как соотносятся результаты двух экзаменов?',
                'objective':'Оценить корреляцию', 'design':'observational','protocol':{}}))['program']
            hyp=ok(client.post(f'/api/projects/{edu_id}/research/{program["id"]}/hypotheses',json={
                'code':'H1','statement':'Математика и чтение положительно связаны'}))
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
            page=browser.new_page(viewport={'width':1500,'height':1000},device_scale_factor=1)
            page.set_default_timeout(16000)
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
            page.expose_function('backendBridge',relay)
            page.set_content('<!doctype html><html lang="ru"><head></head><body><div id="root"></div></body></html>')
            page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
            for js in ('react.production.min.js','react-dom.production.min.js'):
                page.add_script_tag(content=(ROOT/'dist/vendor'/js).read_text())
            page.add_script_tag(content='''window.fetch=async function(url,opt){opt=opt||{};let data=null;if(opt.body instanceof FormData){const f=opt.body.get('file');const a=await f.arrayBuffer();let raw='';for(const n of new Uint8Array(a))raw+=String.fromCharCode(n);data={kind:'form',name:f.name,base64:btoa(raw)}}else if(opt.body){data={kind:'text',text:opt.body}}const r=await window.backendBridge({url:String(url),method:opt.method||'GET',headers:opt.headers||{},data});return new Response(r.body,{status:r.status,headers:r.headers})}''')
            page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
            page.get_by_role('heading',name='Ваши исследования').wait_for(timeout=30000)

            def open_project(name):
                # Existing app has project switch in header and projects list; use overview navigation.
                page.locator('.project-card').filter(has_text=name).click()
                if page.get_by_role('button',name='Показать дополнительные инструменты').count():
                    page.get_by_role('button',name='Показать дополнительные инструменты').click()
                page.get_by_role('button',name='Workflow Studio').click()
                page.get_by_role('heading',name='Исполняемые исследовательские процессы').wait_for()
                page.get_by_role('button',name='Новая схема').click()
                page.get_by_role('button',name='+ Источник').click()

            def choose_node(title):
                page.locator('.wf-node').filter(has_text=title).last.click()

            def preview():
                page.get_by_role('button',name='Проверить и вычислить').click()
                page.get_by_text('Граф проверен: вычисления выполнены без сохранения').wait_for()

            open_project(projects[0][2])
            page.get_by_role('button',name='+ Корреляция').click()
            choose_node('Корреляция')
            page.get_by_label('Показатель X').fill('math')
            page.get_by_label('Показатель Y').fill('reading')
            page.get_by_label('Уникальный ID наблюдения').fill('student')
            preview()
            page.get_by_label('Результат узла').select_option('n2')
            page.get_by_text('Корреляция Пирсона:').wait_for()
            page.screenshot(path=str(output/'01_education_correlation.png'),full_page=True)
            page.get_by_role('button',name='+ График').click()
            choose_node('График')
            page.get_by_label('Числовой показатель').fill('math')
            page.get_by_label('Количество интервалов').fill('8')
            preview()
            page.get_by_label('Результат узла').select_option('n3')
            page.locator('.wf-chart').wait_for()
            page.screenshot(path=str(output/'02_education_histogram.png'),full_page=True)
            page.get_by_role('button',name='Сохранить схему').click()
            page.get_by_text('Схема сохранена с новой ревизией').wait_for()
            page.get_by_role('button',name='Запустить и записать в историю').click()
            page.get_by_text('Запуск сохранён в истории').wait_for()
            page.get_by_label('Программа Workflow').select_option(program['id'])
            page.get_by_label('Гипотеза Workflow').select_option(hyp['id'])
            page.get_by_role('button',name='Привязать к исследованию').click()
            page.get_by_text('Схема привязана к исследовательской программе').wait_for()
            page.screenshot(path=str(output/'03_education_research_link.png'),full_page=True)
            if page.get_by_role('button',name='Показать дополнительные инструменты').count():
                page.get_by_role('button',name='Показать дополнительные инструменты').click()
            page.get_by_role('button',name='Исследовательская среда').click()
            page.get_by_role('tab',name='Карта исследования').click()
            page.screenshot(path=str(output/'04_education_research_graph.png'),full_page=True)
            if not page.get_by_text('WORKFLOW · ревизия 1').count(): print('GRAPH_DEBUG',page.locator('.research-graph').inner_text()[-2500:])
            page.get_by_text('WORKFLOW · ревизия 1').wait_for()
            # switch via the top project selection to avoid client resetting when overview page absent
            page.get_by_label('Выбрать проект').select_option(projects[1][0])
            if page.get_by_role('button',name='Показать дополнительные инструменты').count():
                page.get_by_role('button',name='Показать дополнительные инструменты').click()
            page.get_by_role('button',name='Workflow Studio').click()
            page.get_by_role('button',name='Новая схема').click()
            page.get_by_role('button',name='+ Источник').click()
            page.get_by_role('button',name='+ Вычислить показатель').click()
            choose_node('Вычислить показатель')
            page.get_by_label('Новый столбец').fill('profit')
            page.get_by_label('Формула').fill('col("revenue") - col("cost")')
            page.get_by_role('button',name='+ График').click()
            choose_node('График')
            page.get_by_label('Тип графика').select_option('group_mean')
            page.get_by_label('Числовой показатель').fill('profit')
            page.get_by_label('Категория / группа').fill('region')
            preview()
            page.get_by_label('Результат узла').select_option('n3')
            page.locator('.wf-chart .wf-chart-row').first.wait_for()
            assert page.locator('.wf-chart .wf-chart-row').count()==3
            page.screenshot(path=str(output/'05_commerce_group_means.png'),full_page=True)
            page.get_by_label('Выбрать проект').select_option(projects[2][0])
            if page.get_by_role('button',name='Показать дополнительные инструменты').count():
                page.get_by_role('button',name='Показать дополнительные инструменты').click()
            page.get_by_role('button',name='Workflow Studio').click()
            page.get_by_role('button',name='Новая схема').click()
            page.get_by_role('button',name='+ Источник').click()
            page.get_by_role('button',name='+ Парный t-критерий').click()
            choose_node('Парный t-критерий')
            for label,value in [('Измеряемый показатель','pm25'),('Столбец групп','period'),('Группа A','before'),('Группа B','after'),('Ключ участника (рекомендуется)','station')]:
                page.get_by_label(label).fill(value)
            preview()
            page.get_by_label('Результат узла').select_option('n2')
            page.get_by_text('Разница средних B − A:').wait_for()
            page.screenshot(path=str(output/'06_environment_paired.png'),full_page=True)
            page.get_by_role('button',name='+ График').click()
            choose_node('График')
            page.get_by_label('Числовой показатель').fill('pm25')
            page.get_by_label('Количество интервалов').fill('7')
            preview()
            page.get_by_label('Результат узла').select_option('n3')
            page.screenshot(path=str(output/'07_environment_histogram.png'),full_page=True)
            page.set_viewport_size({'width':390,'height':844})
            page.get_by_role('button',name='Открыть меню').click()
            page.screenshot(path=str(output/'08_mobile_navigation.png'),full_page=True)
            assert not page.evaluate('document.documentElement.scrollWidth > window.innerWidth'),'horizontal overflow'
            assert not errors,errors
            browser.close()
            result={'status':'passed','scenarios':['education correlation and histogram','research link and provenance graph','commerce derived profit and group means','environment paired comparison and histogram','mobile 390px'],'screenshots':8,'projects':3,'synthetic_only':True}
            (output/'BROWSER_REPORT.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    run(Path(sys.argv[1]) if len(sys.argv)>1 else Path('/mnt/data/statobr_25_browser'))
