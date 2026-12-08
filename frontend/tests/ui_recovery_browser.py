from pathlib import Path
import os,sys,tempfile,base64
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))
with tempfile.TemporaryDirectory() as td:
 os.environ['STOBR_DATA_DIR']=str(Path(td)/'projects')
 from api.server import app
 with TestClient(app) as client,sync_playwright() as pw:
  p=client.post('/api/projects',json={'name':'UI crash recovery'}).json()['id']
  raw='id,group,x,y\n'+''.join(f'{i},{"A" if i%2 else "B"},{i*2},{i*3}\n' for i in range(1,20))
  assert client.post(f'/api/projects/{p}/datasets',files={'file':('probe.csv',raw.encode(),'text/csv')}).status_code==201
  def relay(req):
   url=req.get('url');data=req.get('data') or {};headers=req.get('headers') or {}
   if data.get('kind')=='form':res=client.request(req.get('method','GET'),url,files={'file':(data['name'],base64.b64decode(data['base64']))})
   else:res=client.request(req.get('method','GET'),url,content=data.get('text') if data else None,headers=headers)
   return {'status':res.status_code,'body':res.text,'headers':{'content-type':res.headers.get('content-type','application/json')}}
  browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
  page=browser.new_page(viewport={'width':1240,'height':900})
  page.set_default_timeout(15000)
  page.expose_function('backendBridge',relay)
  page.set_content('<!doctype html><html lang="ru"><body><div id="root"></div></body></html>')
  page.add_style_tag(content=(ROOT/'frontend/dist/style.css').read_text())
  for file in ('react.production.min.js','react-dom.production.min.js'):page.add_script_tag(content=(ROOT/'frontend/dist/vendor'/file).read_text())
  page.evaluate('''window.fetch=async function(url,opt={}){let data={};if(opt.body instanceof FormData){const f=opt.body.get('file');const a=await f.arrayBuffer();let raw='';for(const n of new Uint8Array(a))raw+=String.fromCharCode(n);data={kind:'form',name:f.name,base64:btoa(raw)}}else if(opt.body){data={kind:'text',text:opt.body}}const r=await window.backendBridge({url:String(url),method:opt.method||'GET',headers:opt.headers||{},data});return new Response(r.body,{status:r.status,headers:r.headers})}''')
  page.add_script_tag(content=(ROOT/'frontend/dist/app.js').read_text())
  page.locator('.project-card').first.click()
  page.get_by_role('heading',name='Обзор проекта').wait_for()
  page.evaluate('''App.prototype.__oldQuality=App.prototype.renderQuality;App.prototype.renderQuality=function(){throw new Error('Simulated data renderer fault')};void 0''')
  page.get_by_role('button',name='Качество данных',exact=True).click()
  page.get_by_test_id('ui-screen-recovery').wait_for()
  assert page.get_by_role('heading',name='Не удалось отобразить этот раздел').count()==1
  assert page.locator('aside .nav-item').count()>0,'Navigation must remain on screen'
  assert page.locator('#root').inner_text().strip(), 'Root should not be blank'
  out=Path(sys.argv[1] if len(sys.argv)>1 else '/mnt/data/Stat_obr_2.8.1_Recovery_Preview.png')
  out.parent.mkdir(parents=True,exist_ok=True)
  page.screenshot(path=str(out),full_page=True)
  page.get_by_role('button',name='Вернуться к обзору').click()
  page.get_by_role('heading',name='Обзор проекта').wait_for()
  page.evaluate('App.prototype.renderQuality=App.prototype.__oldQuality;void 0')
  page.get_by_role('button',name='Качество данных',exact=True).click()
  page.get_by_role('heading',name='Качество данных').wait_for()
  assert page.get_by_test_id('ui-screen-recovery').count()==0
  page.evaluate('''App.prototype.__oldRender=App.prototype.render;App.prototype.render=function(){throw new Error('Simulated root fault')};void 0''')
  page.get_by_role('button',name='Обзор проекта',exact=True).click()
  page.get_by_test_id('ui-root-recovery').wait_for()
  assert page.get_by_role('heading',name='Stat_obr столкнулась с ошибкой интерфейса').count()==1
  print('RECOVERY PASS: section exception guarded, navigation preserved, section reset, root exception guarded; preview:',out)
  browser.close()
