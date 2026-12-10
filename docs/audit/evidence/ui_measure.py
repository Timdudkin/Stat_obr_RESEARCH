"""Time desktop startup to a real table in Chromium; localhost only, private temporary workspace."""
import os,sys,tempfile,time,json,subprocess
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
url='http://127.0.0.1:8765'
with tempfile.TemporaryDirectory() as tmp:
    proc=subprocess.Popen([sys.executable,'run.py','--serve-only','--data-dir',tmp],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        with httpx.Client(base_url=url,trust_env=False,timeout=120) as client, sync_playwright() as p:
            for step in range(150):
                try:
                    if client.get('/api/health').status_code==200:break
                except httpx.TransportError:pass
                time.sleep(.1)
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox'])
            for n in (100,1000,10000,100000):
                pid=client.post('/api/projects',json={'name':f'Synthetic {n}'}).json()['id']
                upload=lambda name,data:client.post('/api/projects/'+pid+'/datasets',files={'file':(name,data,'text/csv')})
                raw=('x,y,g\n'+''.join(f'{i%97},{(i*7+i//9)%113},{"B" if i%2 else "A"}\n' for i in range(n))).encode()
                did=upload('measure.csv',raw).json()['id']
                ctx=browser.new_context(viewport={'width':1400,'height':900});pg=ctx.new_page()
                pg.set_default_timeout(90000)
                pg.add_init_script('localStorage.setItem("statobr_project",'+json.dumps(pid)+')')
                t=time.perf_counter();pg.goto(url);pg.get_by_role('button',name='Наборы данных',exact=True).click()
                pg.locator('.data-table tbody tr').first.wait_for()
                print(json.dumps({'n':n,'navigation_to_first_visible_row_s':round(time.perf_counter()-t,4),'rendered_rows':pg.locator('.data-table tbody tr').count()}),flush=True)
                if n==100:
                    first=pg.locator('.data-table tbody tr').first
                    first.locator('td').nth(2).locator('button').click()
                    pg.get_by_label('Новое значение').fill('13');pg.get_by_role('button',name='Добавить в очередь').click()
                    pg.get_by_text('Очередь исправлений',exact=True).wait_for()
                    pg.reload();pg.get_by_role('button',name='Наборы данных',exact=True).click();pg.locator('.data-table tbody tr').first.wait_for()
                    print(json.dumps({'reload_after_queue':pg.get_by_text('Очередь исправлений',exact=True).count(),'dataset_version':client.get('/api/projects/'+pid+'/datasets/'+did+'/table').json()['dataset']['current_version']}),flush=True)
                ctx.close()
            browser.close()
    finally:
        proc.terminate();proc.wait(15)
