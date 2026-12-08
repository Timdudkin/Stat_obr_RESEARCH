"""Regression for white-page report after 'Простой анализ' -> 'Рассчитать'.

Real FastAPI SQLite datasets for valid calls. On a *single* HTTP 200 response
we inject a corrupt payload, exercising the previously unguarded render path.
Only synthetic, non-sensitive data. Browser communicates through the same
local TestClient bridge as the other E2E suites.
"""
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
   assert (r:=client.post('/api/projects',json={'name':'Проверка кнопки Рассчитать'})).status_code==201,r.text
   pid=r.json()['id']
   raw='subject,group,measurement_a,measurement_b,extra\n'+''.join(
    f'{i},{"A" if i<=12 else "B"},{8+2*i},{12+3*i+(i%3)},{"" if i%9==0 else 1}\n'
    for i in range(1,25))
   response=client.post(f'/api/projects/{pid}/datasets',files={'file':('synthetic.csv',raw.encode(),'text/csv')})
   assert response.status_code==201,response.text
   mode={'value':''}
   def relay(req):
    url=req['url']; data=req.get('data') or {}
    if mode['value'] and url.endswith('/workflows/preview'):
     kind=mode['value'];mode['value']=''
     invalid = {
      'describe':{'nodes':[{'node_id':'main','kind':'describe','rows':24,'columns':5,'statistics':{'mean':123}}]},
      'correlation':{'nodes':[{'node_id':'main','kind':'correlation','rows':24,'columns':5,'statistics':None}]},
      'chart':{'nodes':[{'node_id':'main','kind':'chart','rows':24,'columns':5,'chart':{'title':'Тест','items':{'one':12}}}]},
      'empty':{'nodes':[]},
     }[kind]
     import json
     return {'status':200,'body':json.dumps(invalid),'headers':{'content-type':'application/json'}}
    if data.get('kind')=='form':
     res=client.request(req.get('method','GET'),url,files={'file':(data['name'],base64.b64decode(data['base64']))})
    else:
     res=client.request(req.get('method','GET'),url,content=data.get('text') if data else None,headers=req.get('headers') or {})
    return {'status':res.status_code,'body':res.text,'headers':{'content-type':res.headers.get('content-type','application/json')}}
   browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1390,'height':900})
   page.set_default_timeout(18000)
   errors=[]
   page.on('pageerror',lambda error:errors.append(str(error)))
   page.expose_function('backendBridge',relay)
   page.set_content('<!doctype html><html lang="ru"><body><div id="root"></div></body></html>')
   page.add_style_tag(content=(ROOT/'dist/style.css').read_text())
   for f in ('react.production.min.js','react-dom.production.min.js'):
    page.add_script_tag(content=(ROOT/'dist/vendor'/f).read_text())
   page.add_script_tag(content='''window.fetch=async function(url,opt={}){const data=opt.body?{kind:'text',text:opt.body}:{};const r=await window.backendBridge({url:String(url),method:opt.method||'GET',headers:opt.headers||{},data});return new Response(r.body,{status:r.status,headers:r.headers})}''')
   page.add_script_tag(content=(ROOT/'dist/app.js').read_text())
   page.locator('.project-card').first.click()
   page.get_by_role('button',name='Простой анализ',exact=True).click()
   page.get_by_role('link',name='Дополнительный анализ').click()
   page.get_by_label('Показатель быстрого анализа').select_option('measurement_a')
   # Wrong analysis shape must be treated as a recoverable contract error.
   for kind,goal in [('describe','Быстрая сводка'),('correlation','Проверить связь'),('chart','Построить график'),('empty','Быстрая сводка')]:
    page.get_by_role('link',name='Дополнительный анализ').click()
    page.get_by_role('button',name=goal).click()
    if kind=='correlation':page.get_by_label('Второй показатель').select_option('measurement_b')
    mode['value']=kind
    page.get_by_role('button',name='Рассчитать и посмотреть результат').click()
    page.get_by_role('alert').filter(has_text='неожиданном формате').wait_for()
    assert page.locator('#root').inner_text().strip()
    assert page.get_by_test_id('ui-root-recovery').count()==0
    assert page.get_by_test_id('ui-screen-recovery').count()==0
    if kind=='describe':page.screenshot(path=str(out/'01_invalid_result_not_blank.png'),full_page=True)
    # Same view must recover without refresh, using a real computation.
    page.get_by_role('button',name='Рассчитать',exact=True).click()
    page.get_by_test_id('quick-result').wait_for()
    assert page.locator('[role="alert"]').filter(has_text='неожиданном формате').count()==0
    if kind=='describe':page.screenshot(path=str(out/'02_real_result_after_error.png'),full_page=True)
   assert not errors,errors
   print('PASS: corrupt describe/correlation/chart/empty responses -> readable error; retry real calculation -> result; no JS exceptions')
   browser.close()

if __name__=='__main__':
 main(Path(sys.argv[1]) if len(sys.argv)>1 else Path('/mnt/data/statobr282_regression'))
