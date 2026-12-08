"""Executable Workflow Studio UI acceptance: Chromium + actual API/SQLite via TestClient bridge.
The relay is only a transport workaround for sandbox localhost isolation.
"""
from __future__ import annotations
import base64
import os
import sys
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'backend'))


def run(dest:Path):
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='statobr_workflow24_') as tmp:
        os.environ['STOBR_DATA_DIR']=str(Path(tmp)/'projects')
        from api.server import app
        with TestClient(app) as client,sync_playwright() as p:
            def good(r):
                assert r.status_code in (200,201),r.text
                return r.json()
            pid=good(client.post('/api/projects',json={'name':'Workflow Studio — общий пример'}))['id']
            raw='id,group,score,recheck\n001,A,10,12\n002,A,11,13\n003,A,9,10\n004,B,15,19\n005,B,14,17\n006,B,16,18\n007,B,,20\n'.encode()
            ds=good(client.post(f'/api/projects/{pid}/datasets',files={'file':('general.csv',raw,'text/csv')}))
            def bridge(req):
                uri=req.get('url','')
                if not uri.startswith('/api/'):
                    return {'status':404,'body':'{}','headers':{'content-type':'application/json'}}
                data=req.get('data') or {}
                if data.get('kind')=='form':
                    r=client.request(req.get('method','GET'),uri,files={'file':(data['name'],base64.b64decode(data['base64']))})
                else:
                    r=client.request(req.get('method','GET'),uri,content=data.get('text') if data else None,headers=req.get('headers') or {})
                return {'status':r.status_code,'body':r.text,'headers':{'content-type':r.headers.get('content-type','application/json')}}
            browser=p.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1440,'height':960},device_scale_factor=1)
            page.set_default_timeout(15000)
            errors=[]
            page.on('pageerror',lambda err:errors.append(str(err)))
            page.on('console',lambda msg:errors.append(msg.text) if msg.type=='error' else None)
            page.on('dialog',lambda d:d.accept())
            page.expose_function('backendBridge',bridge)
            page.set_content('<!doctype html><html lang="ru"><head></head><body><div id="root"></div></body></html>')
            page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
            for lib in ['react.production.min.js','react-dom.production.min.js']:
                page.add_script_tag(content=(ROOT/'dist/vendor'/lib).read_text())
            page.add_script_tag(content='''
                window.fetch=async function(url,opts){opts=opts||{};let data=null;
                 if(opts.body instanceof FormData){const f=opts.body.get('file');const b=await f.arrayBuffer();let bin='';for(const x of new Uint8Array(b))bin+=String.fromCharCode(x);data={kind:'form',name:f.name,base64:btoa(bin)}}
                 else if(opts.body){data={kind:'text',text:opts.body}}
                 const r=await window.backendBridge({url:String(url),method:opts.method||'GET',headers:opts.headers||{},data});
                 return new Response(r.body,{status:r.status,headers:r.headers});
                }''')
            page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
            page.get_by_role('heading',name='Ваши исследования').wait_for(timeout=30000)
            page.locator('.project-card').filter(has_text='Workflow Studio — общий пример').click()
            if page.get_by_role('button',name='Показать дополнительные инструменты').count():
                page.get_by_role('button',name='Показать дополнительные инструменты').click()
            page.get_by_role('button',name='Workflow Studio').click()
            page.get_by_role('heading',name='Исполняемые исследовательские процессы').wait_for()
            page.screenshot(path=str(dest/'01_empty.png'),full_page=True)
            page.get_by_role('button',name='+ Источник').click()
            page.get_by_role('button',name='+ Удалить пропуски').click()
            page.locator('.wf-node').filter(has_text='Удалить пропуски').click()
            page.get_by_label('Поля для проверки').fill('score')
            page.get_by_role('button',name='+ Вычислить показатель').click()
            page.locator('.wf-node').filter(has_text='Вычислить показатель').click()
            page.get_by_label('Новый столбец').fill('delta')
            page.get_by_label('Формула').fill('col("recheck") - col("score")')
            page.get_by_role('button',name='+ Описательная статистика').click()
            page.locator('.wf-node').filter(has_text='Описательная статистика').click()
            page.get_by_label('Числовые показатели').fill('score, delta')
            page.get_by_role('button',name='Проверить и вычислить').click()
            page.get_by_text('Граф проверен: вычисления выполнены без сохранения').wait_for()
            page.screenshot(path=str(dest/'02_preview.png'),full_page=True)
            page.get_by_role('button',name='Сохранить схему').click()
            page.get_by_text('Схема сохранена с новой ревизией').wait_for()
            page.get_by_role('button',name='Запустить и записать в историю').click()
            page.get_by_text('Запуск сохранён в истории').wait_for()
            assert 'История запусков: 1' in page.locator('.wf-history').inner_text()
            page.get_by_label('Результат узла').select_option('n3')
            page.get_by_label('Опубликовать как отдельную таблицу').fill('Обработанный результат')
            page.screenshot(path=str(dest/'03_run.png'),full_page=True)
            page.get_by_role('button',name='Сохранить новую таблицу').click()
            page.get_by_text('Результат сохранён отдельной таблицей').wait_for()
            out=good(client.get(f'/api/projects/{pid}/datasets'))['datasets']
            assert len(out)==2 and any(x['name']=='Обработанный результат.csv' for x in out)
            page.screenshot(path=str(dest/'04_published.png'),full_page=True)
            page.set_viewport_size({'width':390,'height':844})
            page.get_by_role('button',name='Открыть меню').click()
            page.screenshot(path=str(dest/'05_mobile.png'),full_page=True)
            assert not page.evaluate('document.documentElement.scrollWidth > window.innerWidth'),'mobile horizontal overflow'
            assert not errors,errors
            browser.close()
            print('PASS workflow browser create/preview/save/run/publish/mobile')

if __name__=='__main__':
    run(Path(sys.argv[1]) if len(sys.argv)>1 else Path('/mnt/data/statobr_24_screens'))
