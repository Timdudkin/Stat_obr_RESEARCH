"""Browser integration for quality -> descriptive -> analysis -> printable protocol."""
import os,sys,tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'backend'))

def main(out):
 out.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory() as td:
  os.environ['STOBR_DATA_DIR']=str(Path(td)/'projects')
  from api.server import app
  with TestClient(app) as client,sync_playwright() as pw:
   r=client.post('/api/projects',json={'name':'Проверка качества и маршрута'});assert r.status_code==201,r.text
   pid=r.json()['id']
   raw='id,group,score,note\n001,A,1,same\n001,A,1,same\n002,B,3,other\n003,B,,other\n004,C,5,final\n'
   r=client.post(f'/api/projects/{pid}/datasets',files={'file':('quality.csv',raw.encode(),'text/csv')})
   assert r.status_code==201,r.text
   did=r.json()['id'];base=f'/api/projects/{pid}/datasets/{did}'
   def relay(req):
    data=req.get('data') or {}
    res=client.request(req.get('method','GET'),req['url'],content=data.get('text') if data else None,headers=req.get('headers') or {})
    return {'status':res.status_code,'body':res.text,'headers':{'content-type':res.headers.get('content-type','application/json')}}
   browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1650,'height':1000},accept_downloads=True)
   page.set_default_timeout(20000)
   errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
   page.on('dialog',lambda d:d.accept())
   page.expose_function('backendBridge',relay)
   page.set_content('<!doctype html><html lang="ru"><body><div id="root"></div></body></html>')
   page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
   for name in ('react.production.min.js','react-dom.production.min.js'):
    page.add_script_tag(content=(ROOT/'dist/vendor'/name).read_text())
   page.add_script_tag(content="""window.fetch=async (url,opts={})=>{const r=await window.backendBridge({url:String(url),method:opts.method||'GET',headers:opts.headers||{},data:{text:opts.body||null}});return new Response(r.body,{status:r.status,headers:r.headers})};""")
   page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
   page.locator('.project-card').first.click()
   page.get_by_role('button',name='Простой анализ',exact=True).click()
   page.get_by_role('heading',name='Проверьте качество данных').wait_for()
   # Global presentation density is user-controlled and persists between steps.
   brief=page.get_by_role('button',name='Кратко',exact=True)
   full=page.get_by_role('button',name='Подробно',exact=True)
   assert brief.get_attribute('aria-pressed')=='true'
   assert full.get_attribute('aria-pressed')=='false'
   page.screenshot(path=str(out/'01_quality_brief.png'),full_page=True)
   full.click()
   assert full.get_attribute('aria-pressed')=='true'
   assert page.locator('.quick-type-details').evaluate('(el)=>el.open')
   page.screenshot(path=str(out/'02_quality_full.png'),full_page=True)
   brief.click()
   assert brief.get_attribute('aria-pressed')=='true'
   assert not page.locator('.quick-type-details').evaluate('(el)=>el.open')
   assert page.get_by_text('Качественный · категориальный',exact=False).count()>0
   assert 'Пропуски: 1' in page.locator('.quick-step').nth(1).inner_text()
   page.get_by_role('button',name='Скрыть боковую панель').click()
   assert page.locator('.sidebar').is_hidden()
   page.get_by_role('button',name='Открыть боковую панель').click()
   assert page.locator('.sidebar').is_visible()
   page.locator('.quality-extra-tools > summary').click()
   page.get_by_role('button',name='Найти кандидатов').click()
   page.get_by_label('Решение по паре 1 и 2').wait_for()
   assert page.locator('.duplicate-pair .data-table tbody tr').count()==2
   page.get_by_label('Решение по паре 1 и 2').select_option('first')
   page.get_by_role('button',name='Исключить выбранные записи (1)').click()
   assert client.get(base+'/table').json()['total']==4
   page.wait_for_function("() => Array.from(document.querySelectorAll('option:checked')).some(x => (x.textContent || '').includes('quality.csv · версия 2'))")
   page.get_by_label('Показатель с пропусками').select_option('score')
   page.get_by_role('button',name='Проверить результат').click()
   page.get_by_role('button',name='Заполнить ячейки (1) · новая версия').click()
   assert client.get(base+'/table').json()['rows'][2]['score']==3.0
   page.wait_for_function("() => Array.from(document.querySelectorAll('option:checked')).some(x => (x.textContent || '').includes('quality.csv · версия 3'))")
   if not page.locator('.quality-extra-tools').evaluate('(el)=>el.open'):
    page.locator('.quality-extra-tools > summary').click()
   replacement=page.locator('.quick-quality-tools section.panel').filter(has=page.get_by_role('heading',name='Массовая замена',exact=True))
   replacement.locator('select').select_option('group')
   replacement.locator('input[list="replace-values-old"]').fill('B')
   page.wait_for_function("() => !!document.querySelector('#replace-values-old option[value=B]')")
   replacement.locator('input[list="replace-values-new"]').fill('C')
   page.wait_for_function("() => !!document.querySelector('#replace-values-new option[value=C]')")
   replacement.get_by_role('button',name='Предпросмотр').click()
   replacement.get_by_text('Будет изменено ячеек:',exact=False).wait_for()
   assert 'Будет изменено ячеек:' in replacement.inner_text()
   replacement.get_by_role('button',name='Применить',exact=True).click()
   page.wait_for_function("() => Array.from(document.querySelectorAll('option:checked')).some(x => (x.textContent || '').includes('quality.csv · версия 4'))")
   assert [x['group'] for x in client.get(base+'/table').json()['rows']].count('B')==0
   page.get_by_role('button',name='Проверено · к описанию').click()
   page.get_by_role('link',name='Описание показателей').click()
   assert page.locator('#quick-step-describe').is_visible() and not page.locator('#quick-step-quality').is_visible()
   page.get_by_role('button',name='Рассчитать описательную статистику').click()
   page.get_by_test_id('descriptive-results').wait_for()
   summary=page.locator('#quick-step-describe .ds-summary')
   assert summary.locator('thead th').count()==7,summary.locator('thead').inner_text()
   assert page.get_by_role('button',name='Распределения',exact=True).count()==0
   before=summary.locator('tbody').inner_text()
   page.screenshot(path=str(out/'03_descriptive_brief.png'),full_page=True)
   full.click()
   assert full.get_attribute('aria-pressed')=='true'
   assert summary.locator('thead th').count()>7
   assert page.get_by_role('button',name='Распределения',exact=True).count()==1
   assert summary.locator('tbody').inner_text()!=before
   page.screenshot(path=str(out/'04_descriptive_full.png'),full_page=True)
   brief.click()
   assert summary.locator('thead th').count()==7
   assert summary.locator('tbody').inner_text()==before
   # Clicking a variable from brief summary must open its detailed distribution.
   summary.locator('tbody tr').first.locator('button').click()
   assert full.get_attribute('aria-pressed')=='true'
   assert page.locator('#quick-step-describe .ds-distribution').is_visible()
   brief.click()
   assert summary.is_visible() and summary.locator('tbody').inner_text()==before
   assert 'Описание показателей' in page.locator('.quick-research-map').inner_text()
   page.screenshot(path=str(out/'guided_descriptive.png'),full_page=True)
   page.get_by_role('link',name='Дополнительный анализ').click()
   assert page.locator('#quick-step-question').is_visible()
   page.screenshot(path=str(out/'guided_question.png'),full_page=True)
   page.get_by_role('link',name='Результат и отчёт').click()
   assert page.locator('#quick-step-result').is_visible() and not page.locator('#quick-step-question').is_visible()
   page.get_by_role('button',name='Рассчитать',exact=True).click()
   page.get_by_test_id('quick-result').wait_for()
   with page.expect_download() as ev:
    page.get_by_role('button',name='Краткий отчёт (HTML)').click()
   brief_path=ev.value.path()
   short_text=Path(brief_path).read_text('utf-8')
   assert 'Краткий отчёт' in short_text and 'История изменений' in short_text
   assert 'Подробные характеристики и распределения' not in short_text
   page.screenshot(path=str(out/'05_result_brief.png'),full_page=True)
   full.click()
   page.screenshot(path=str(out/'06_result_full.png'),full_page=True)
   # Returning to an earlier stage should not reset calculation or density.
   page.get_by_role('link',name='Описание показателей').click()
   assert page.get_by_test_id('descriptive-results').count()==1
   page.get_by_role('link',name='Результат и отчёт').click()
   assert page.get_by_test_id('quick-result').count()==1
   page.screenshot(path=str(out/'guided_result.png'),full_page=True)
   with page.expect_download() as ev:
    page.get_by_role('button',name='Скачать итоговый протокол всех этапов (HTML)').click()
   path=ev.value.path()
   content=Path(path).read_text('utf-8')
   assert 'Полный протокол' in content and len(content)>len(short_text)
   assert 'История изменений' in content and 'Описательная статистика' in content and 'Заполнение' in content and 'Массовые замены' in content and 'Ход работы' in content and 'Создана новая версия' in content
   page.get_by_role('link',name='Проверка качества').click()
   page.set_viewport_size({'width':390,'height':840})
   page.screenshot(path=str(out/'07_mobile_quality.png'),full_page=True)
   assert page.evaluate('document.documentElement.scrollWidth <= 392'),page.evaluate('document.documentElement.scrollWidth')
   assert page.locator('.quick-detail-switch').is_visible()
   assert page.locator('.quick-step:visible').count()==1
   assert not errors,errors
   assert page.get_by_test_id('ui-screen-recovery').count()==0
   browser.close()
   print('PASS: 2 presentation levels, reversible with preserved statistics, 2 report types, full regression and no browser errors')

if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else Path('/mnt/data/stat285_browser'))
