"""Real React/Chromium + real FastAPI/SQLite/Scipy via TestClient bridge.
This runner isolates all data in a disposable temporary workspace.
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

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'backend'))


def run(dest:Path):
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='statobr_statistical_design_') as tmp:
        os.environ['STOBR_DATA_DIR']=str(Path(tmp)/'db')
        from api.server import app,storage
        with TestClient(app) as api, sync_playwright() as playwright:
            def good(r):
                assert r.status_code in (200,201),r.text
                return r.json()
            pid=good(api.post('/api/projects',json={'name':'Тест статистического дизайна'}))['id']
            content=('patient,condition,balance\n'+''.join(f'{i:03d},{"A" if i<=6 else "B"},{10+i+((i%4)-1)*1.3}\n' for i in range(1,13))).encode()
            ds=good(api.post(f'/api/projects/{pid}/datasets',files={'file':('balance.csv',content,'text/csv')}))['id']
            rid=good(api.post(f'/api/projects/{pid}/research',json={'name':'Постуральная устойчивость','question':'Есть ли различия средних?'}))['program']['id']
            good(api.post(f'/api/projects/{pid}/research/{rid}/hypotheses',json={'code':'H1','statement':'Сравнение двух условий'}))
            def bridge(req):
                path=req.get('url','')
                if not path.startswith('/api/'):
                    return {'status':404,'body':'{}','headers':{'content-type':'application/json'}}
                d=req.get('data') or {}
                if d.get('kind')=='form':
                    response=api.request(req.get('method','GET'),path,files={'file':(d['name'],base64.b64decode(d['base64']))})
                else:
                    response=api.request(req.get('method','GET'),path,content=d.get('text') if d else None,headers=req.get('headers') or {})
                return {'status':response.status_code,'body':response.text,'headers':{'content-type':response.headers.get('content-type','application/json')}}
            browser=playwright.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1440,'height':950},device_scale_factor=1)
            page.set_default_timeout(12000)
            errors=[]
            page.on('pageerror',lambda exc:errors.append(str(exc)))
            page.on('console',lambda msg:errors.append(msg.text) if msg.type=='error' else None)
            page.expose_function('backendBridge',bridge)
            page.set_content('<!doctype html><html lang="ru"><head></head><body><div id="root"></div></body></html>')
            page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
            for name in ['react.production.min.js','react-dom.production.min.js']:
                page.add_script_tag(content=(ROOT/'dist/vendor'/name).read_text())
            page.add_script_tag(content='''
            window.fetch=async function(url,opts){opts=opts||{};let data=null;
             if(opts.body instanceof FormData){const f=opts.body.get('file');const b=await f.arrayBuffer();let bin='';for(const x of new Uint8Array(b))bin+=String.fromCharCode(x);data={kind:'form',name:f.name,base64:btoa(bin)}}
             else if(opts.body){data={kind:'text',text:opts.body}}
             const r=await window.backendBridge({url:String(url),method:opts.method||'GET',headers:opts.headers||{},data});
             return new Response(r.body,{status:r.status,headers:r.headers});
            }''')
            page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
            page.get_by_role('heading',name='Ваши исследования').wait_for(timeout=30000)
            page.locator('.project-card').filter(has_text='Тест статистического дизайна').click()
            if page.get_by_role('button',name='Показать дополнительные инструменты').count():
                page.get_by_role('button',name='Показать дополнительные инструменты').click()
            page.get_by_role('button',name='Дизайн анализа').click()
            try:
                page.get_by_role('heading',name='Конструктор статистического дизайна').wait_for()
            except Exception:
                page.screenshot(path=str(dest/'debug_failed.png'),full_page=True)
                print('DEBUG ERRORS',errors, 'TEXT',page.locator('body').inner_text()[:2500])
                raise
            page.get_by_label('Дизайн наблюдений').select_option('independent')
            page.get_by_label('Показатель дизайна').select_option('balance')
            page.get_by_label('Фактор дизайна').select_option('condition')
            page.get_by_label('Ключ пациента').select_option('patient')
            page.get_by_label('Уровень A').select_option('A')
            page.get_by_label('Уровень B').select_option('B')
            page.get_by_role('button',name='Проверить применимость').click()
            page.get_by_text('Можно сохранить план').wait_for()
            page.screenshot(path=str(dest/'01_design_diagnostics.png'),full_page=True)
            page.get_by_role('button',name='Сохранить проверенный план').click()
            page.get_by_text('План сохранён, расчёт ещё не выполнен').wait_for()
            page.get_by_role('button',name='Запустить').click()
            page.get_by_text('Расчёт выполнен по зафиксированной версии').wait_for()
            page.get_by_text('Разность B − A').first.wait_for()
            page.screenshot(path=str(dest/'02_saved_result.png'),full_page=True)
            old=storage.load_dataset(pid,ds)
            old.loc[0,'balance']=50.0
            storage.commit_dataset(pid,ds,old,'Синтетическая правка',1)
            page.get_by_role('button',name='Наборы данных').click()
            if page.get_by_role('button',name='Показать дополнительные инструменты').count():
                page.get_by_role('button',name='Показать дополнительные инструменты').click()
            page.get_by_role('button',name='Дизайн анализа').click()
            page.get_by_text('Источник изменён',exact=False).wait_for()
            page.screenshot(path=str(dest/'03_stale_result.png'),full_page=True)
            page.get_by_role('button',name='Пересмотреть v2').click()
            page.get_by_role('heading',name='Проверка новой версии источника').wait_for()
            page.get_by_role('button',name='Подтвердить новую ревизию').click()
            page.get_by_text('Новая ревизия утверждена',exact=False).wait_for()
            page.get_by_text('Требует проверки').count()==0
            page.get_by_role('button',name='Запустить').click()
            page.get_by_text('Расчёт выполнен по зафиксированной версии').wait_for()
            page.screenshot(path=str(dest/'04_revised_result.png'),full_page=True)
            page.set_viewport_size({'width':390,'height':844})
            page.get_by_role('button',name='Открыть меню').click()
            page.screenshot(path=str(dest/'05_mobile.png'),full_page=True)
            assert not page.evaluate('document.documentElement.scrollWidth > window.innerWidth'),'horizontal overflow'
            assert not errors,errors
            browser.close()
            print('PASS browser: real project, design, diagnostics, plan, result, staleness, mobile')


if __name__=='__main__':
    run(Path(sys.argv[1]) if len(sys.argv)>1 else Path('/mnt/data/statobr_design22_screens'))
