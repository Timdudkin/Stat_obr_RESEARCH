"""Real Chromium + compiled React + real FastAPI/SQLite, temporary workspace.
Uses TestClient relay because sandbox Chromium cannot reach localhost directly.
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
    with tempfile.TemporaryDirectory(prefix='statobr_intelligence23_') as tmp:
        os.environ['STOBR_DATA_DIR']=str(Path(tmp)/'projects')
        from api.server import app
        with TestClient(app) as client, sync_playwright() as p:
            def good(r):
                assert r.status_code in (200,201),r.text
                return r.json()
            pid=good(client.post('/api/projects',json={'name':'Приёмка качества данных'}))['id']
            sample='patient,x,y,comment\n001,2,4,ok\n002,,5,\n003,3,6,   \n004,4,8,ok\n'.encode()
            did=good(client.post(f'/api/projects/{pid}/datasets',files={'file':('quality.csv',sample,'text/csv')}))['id']
            base=f'/api/projects/{pid}/datasets/{did}'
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
            page=browser.new_page(viewport={'width':1440,'height':980},device_scale_factor=1)
            page.set_default_timeout(12000)
            errors=[]
            page.on('pageerror',lambda err:errors.append(str(err)))
            page.on('console',lambda msg:errors.append(msg.text) if msg.type=='error' else None)
            page.on('dialog',lambda dialog:dialog.accept())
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
            page.locator('.project-card').filter(has_text='Приёмка качества данных').click()
            page.get_by_role('button',name='Качество данных').click()
            page.get_by_role('button',name='Удалить строки').click()
            page.get_by_label('Проверить несколько столбцов').wait_for()
            page.get_by_label('Проверить несколько столбцов').check()
            page.get_by_role('button',name='Очистить выбор').click()
            page.locator('.missing-checklist label').filter(has_text='comment').locator('input').check()
            page.get_by_role('button',name='Проверить результат').click()
            page.get_by_text('Строка 2').wait_for()
            page.get_by_text('Строка 3').wait_for()
            page.screenshot(path=str(dest/'01_missing_preview.png'),full_page=True)
            page.get_by_role('button',name='Исключить строки (2) · новая версия').click()
            assert good(client.get(base+'/table'))['total']==2
            page.screenshot(path=str(dest/'02_missing_applied.png'),full_page=True)
            page.get_by_role('button',name='Паспорт переменных').click()
            page.get_by_role('heading',name='Паспорт переменной').wait_for()
            page.get_by_label('Переменная словаря').select_option('x')
            page.get_by_label('Роль переменной').select_option('outcome')
            page.get_by_label('Единица измерения').fill('мм')
            page.get_by_label('Описание переменной').fill('Измерение при первом условии')
            page.get_by_role('button',name='Сохранить описание').click()
            page.get_by_text('Паспорт переменной сохранён').wait_for()
            page.screenshot(path=str(dest/'03_dictionary.png'),full_page=True)
            doc=good(client.get(base+'/dictionary'))
            assert doc['fields']['x']['unit']=='мм'
            page.get_by_label('Новый показатель').fill('delta')
            page.get_by_label('Формула показателя').fill('col("y") - col("x")')
            page.get_by_role('button',name='Проверить формулу').click()
            page.get_by_text('Предпросмотр: delta').wait_for()
            page.screenshot(path=str(dest/'04_derived_preview.png'),full_page=True)
            page.get_by_role('button',name='Создать столбец · новая версия').click()
            page.get_by_text('Показатель создан и сохранён в истории').wait_for()
            page.wait_for_function("!!document.querySelector('select[aria-label=\"Переменная словаря\"] option[value=\"delta\"]')")
            tab=good(client.get(base+'/table'))
            assert tab['total']==2 and 'delta' in tab['columns']
            assert tab['dataset']['current_version']==3
            page.screenshot(path=str(dest/'05_derived_created.png'),full_page=True)
            page.set_viewport_size({'width':390,'height':844})
            page.get_by_role('button',name='Открыть меню').click()
            page.screenshot(path=str(dest/'06_mobile.png'),full_page=True)
            assert not page.evaluate('document.documentElement.scrollWidth>window.innerWidth'),'horizontal overflow'
            if errors:
                raise AssertionError(errors)
            browser.close()
            print('PASS 2.3 browser: missing preview & remove, dictionary, safe formula, mobile')


if __name__=='__main__':
    run(Path(sys.argv[1]) if len(sys.argv)>1 else Path('/mnt/data/statobr_23_browser'))
