"""End-to-end Research Core interface acceptance using real React + real FastAPI.

Runs in Chromium. Browser traffic goes through Python TestClient because direct
Chromium localhost networking can be restricted by the build environment.
The API/SQLite/analysis code are NOT mocked.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'backend'))


def screenshot(page,destination:Path):
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(destination),full_page=True)


def run(destination:Path):
    destination.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='statobr_browser_research_') as tmp:
        os.environ['STOBR_DATA_DIR']=str(Path(tmp)/'workspace')
        from api.server import app
        with TestClient(app) as client, sync_playwright() as playwright:
            def bridge(req):
                path=req.get('url','')
                if not path.startswith('/api/'):
                    return {'status':404,'body':'{"detail":"Not found"}','headers':{'content-type':'application/json'}}
                data=req.get('data');method=req.get('method','GET'); headers=req.get('headers') or {}
                if data and data.get('kind')=='form':
                    response=client.request(method,path,files={'file':(data['name'],base64.b64decode(data['base64']))})
                else:
                    response=client.request(method,path,content=data.get('text') if data else None,headers=headers)
                return {'status':response.status_code,'body':response.text,'headers':{'content-type':response.headers.get('content-type','application/json')}}
            browser=playwright.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1440,'height':950},device_scale_factor=1)
            page.set_default_timeout(12000)
            js_errors=[]
            page.on('pageerror',lambda exc: js_errors.append(str(exc)))
            page.on('console',lambda msg:js_errors.append(msg.text) if msg.type=='error' else None)
            page.expose_function('backendBridge',bridge)
            page.set_content('<!doctype html><html lang="ru"><head></head><body><div id="root"></div></body></html>')
            page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
            for js in ['react.production.min.js','react-dom.production.min.js']:
                page.add_script_tag(content=(ROOT/'dist/vendor'/js).read_text())
            page.add_script_tag(content='''
            window.fetch=async function(url,opts){opts=opts||{};let data=null;
              if(opts.body instanceof FormData){const file=opts.body.get('file');const b=await file.arrayBuffer();let bin='';for(const x of new Uint8Array(b))bin+=String.fromCharCode(x);data={kind:'form',name:file.name,base64:btoa(bin)}}
              else if(opts.body){data={kind:'text',text:opts.body}}
              const out=await window.backendBridge({url:String(url),method:opts.method||'GET',headers:opts.headers||{},data});
              return new Response(out.body,{status:out.status,headers:out.headers});
            }''')
            page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
            page.get_by_role('heading',name='Ваши исследования').wait_for(timeout=30000)
            page.get_by_role('button',name='Новый проект').click()
            page.get_by_placeholder('Например, Исследование постурального баланса').fill('Нейромоторная устойчивость')
            page.get_by_placeholder('Цель и краткое описание исследования').fill('Синтетическая модель 2.1')
            page.locator('.modal').get_by_role('button',name='Создать проект').click()
            page.get_by_role('heading',name='Обзор проекта').wait_for(timeout=30000)
            if page.get_by_role('button',name='Показать дополнительные инструменты').count():
                page.get_by_role('button',name='Показать дополнительные инструменты').click()
            page.get_by_role('button',name='Исследовательская среда').click()
            page.get_by_role('heading',name='Исследовательские программы').wait_for(timeout=30000)
            screenshot(page,destination/'01_research_empty.png')
            new=page.locator('.research-create')
            new.get_by_label('Название').fill('Постуральная устойчивость: пилот')
            new.get_by_label('Научный вопрос').fill('Изменяется ли устойчивость при повторном измерении?')
            new.get_by_role('button',name='Создать исследование').click()
            page.locator('.research-summary').get_by_text('Постуральная устойчивость: пилот').wait_for()
            # Protocol details before hypotheses
            page.locator('.research-main').get_by_label('Цель',exact=True).fill('Описать динамику стабилометрии')
            page.locator('.research-main').get_by_label('Критерии включения').fill('Проверенный идентификатор')
            page.get_by_role('button',name='Сохранить новую ревизию').click()
            page.locator('.research-summary').get_by_text('Постуральная устойчивость: пилот').wait_for()
            screenshot(page,destination/'02_protocol.png')
            page.get_by_role('tab',name='Гипотезы').click()
            page.get_by_label('Проверяемое утверждение').fill('Показатель меняется между визитами')
            page.get_by_label('Первичный показатель').fill('value')
            page.get_by_label('Правило интерпретации').fill('Предварительно заданный тест; оценить эффект и ДИ')
            page.get_by_role('button',name='Добавить гипотезу').click()
            page.get_by_text('H1 · Показатель меняется между визитами').wait_for()
            screenshot(page,destination/'03_hypotheses.png')
            page.get_by_role('button',name='Наборы данных').click()
            csv=b'id,value,visit\n001,12.5,first\n002,15,first\n003,14,second\n004,16,second\n'
            page.locator('input[type="file"]').first.set_input_files({'name':'synthetic_stabilometry.csv','mimeType':'text/csv','buffer':csv})
            page.get_by_role('button',name='Подтвердить импорт').click()
            page.get_by_text('Таблица данных').first.wait_for(timeout=30000)
            if page.get_by_role('button',name='Показать дополнительные инструменты').count():
                page.get_by_role('button',name='Показать дополнительные инструменты').click()
            page.get_by_role('button',name='Исследовательская среда').click()
            page.get_by_role('tab',name='Материалы').click()
            page.get_by_label('Исходная таблица').select_option(label='synthetic_stabilometry.csv · v1')
            page.get_by_label('Связать с гипотезой').select_option(label='H1')
            page.get_by_label('Описание').fill('Синтетические измерения')
            page.get_by_role('button',name='Добавить связь').click()
            page.get_by_text('Синтетические измерения').first.wait_for(timeout=30000)
            screenshot(page,destination/'04_evidence.png')
            page.get_by_role('tab',name='Карта исследования').click()
            page.get_by_role('heading',name='Карта зависимостей исследования').wait_for()
            screenshot(page,destination/'05_graph.png')
            page.get_by_role('tab',name='История').click()
            page.get_by_role('button',name='Зафиксировать паспорт плана').click()
            page.get_by_text('Контрольная версия протокола').first.wait_for()
            screenshot(page,destination/'06_manifest.png')
            # A real data edit must make previous evidence and frozen manifest stale.
            page.get_by_role('button',name='Наборы данных').click()
            page.locator('.data-table tbody tr').first.locator('td').nth(2).locator('button').click()
            page.get_by_role('heading',name='Изменить значение').wait_for()
            page.get_by_label('Новое значение').fill('19')
            page.get_by_role('button',name='Добавить в очередь').click()
            page.get_by_role('button',name='Проверить изменения').click()
            page.get_by_role('button',name='Подтвердить и сохранить').click()
            page.get_by_text('Версия 2').first.wait_for(timeout=30000)
            if page.get_by_role('button',name='Показать дополнительные инструменты').count():
                page.get_by_role('button',name='Показать дополнительные инструменты').click()
            page.get_by_role('button',name='Исследовательская среда').click()
            page.get_by_text('Связи требуют проверки: 1').wait_for(timeout=30000)
            page.get_by_role('tab',name='Материалы').click()
            page.get_by_text('Таблица обновлена до v2').wait_for()
            screenshot(page,destination/'07_stale_evidence.png')
            page.get_by_role('tab',name='История').click()
            page.get_by_text('Изменён').first.wait_for()
            screenshot(page,destination/'08_stale_manifest.png')
            # mobile viewport must remain usable.
            page.set_viewport_size({'width':390,'height':844})
            page.get_by_role('button',name='Открыть меню').click()
            screenshot(page,destination/'09_mobile.png')
            overflow=page.evaluate('document.documentElement.scrollWidth > window.innerWidth')
            assert not overflow,'Horizontal viewport overflow in Research Core'
            assert not js_errors,js_errors
            browser.close()
            print('PASS browser: create program, revise protocol, hypothesis, upload, link, graph, manifest, stale evidence, mobile')

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--screenshots',default='/mnt/data/statobr_research21_screens')
    args=parser.parse_args();run(Path(args.screenshots))
