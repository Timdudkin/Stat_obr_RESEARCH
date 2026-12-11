"""Browser acceptance test on GitHub Ubuntu runner, real HTTPS + real research API."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'backend')]
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
host=f'127.0.0.1:{port}'
url='https://'+host
os.environ.update(STOBR_CLOUD_MODE='1', STOBR_CLOUD_HOST=host, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
from api import server
from cloud_web import create_app

with tempfile.TemporaryDirectory(prefix='statobr-browser-') as tmp:
    tmp=Path(tmp)
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(tmp/'key.pem'),'-out',str(tmp/'cert.pem'),'-days','1','-subj','/CN=localhost'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    invite='browser-test-invite-code-0123456789';password='synthetic-browser-password'
    app=create_app(tmp/'data',host,'a'*40,invite,server)
    config=uvicorn.Config(app,host='127.0.0.1',port=port,ssl_keyfile=str(tmp/'key.pem'),ssl_certfile=str(tmp/'cert.pem'),log_level='warning')
    runner=uvicorn.Server(config); thread=threading.Thread(target=runner.run,daemon=True);thread.start()
    try:
        for _ in range(100):
            if runner.started:break
            time.sleep(.1)
        assert runner.started,'HTTPS test server did not start'
        with sync_playwright() as p:
            # Ubuntu CI installs Chromium via Playwright; optional executable for local checks.
            kw={'headless':True,'args':['--no-sandbox','--no-proxy-server']}
            if os.environ.get('STOBR_TEST_CHROMIUM'):kw['executable_path']=os.environ['STOBR_TEST_CHROMIUM']
            browser=p.chromium.launch(**kw)
            context=browser.new_context(ignore_https_errors=True)
            page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            initial=page.goto(url+'/',wait_until='domcontentloaded',timeout=15000)
            assert initial and initial.headers.get('referrer-policy')=='same-origin'
            form=page.locator('form[action="/auth/register"]')
            form.locator('[name=login]').fill('alice');form.locator('[name=password]').fill(password);form.locator('[name=invite_code]').fill(invite)
            with page.expect_response(lambda r:r.url==url+'/auth/register') as registration:
                form.locator('button').click()
            response=registration.value
            assert response.status==200 and response.request.all_headers().get('origin')==url, response.status
            page.get_by_role('heading',name='Аккаунт создан').wait_for(timeout=10000)
            page.get_by_role('link',name='Перейти ко входу').click()
            form=page.locator('form[action="/auth/login"]');form.locator('[name=login]').fill('alice');form.locator('[name=password]').fill(password);form.locator('button').click()
            page.get_by_role('button',name='Выбрать эту сборку').click()
            page.wait_for_url('**/workspace',timeout=10000)
            page.get_by_role('heading',name='Ваши исследования').wait_for(timeout=15000)
            assert page.locator('meta[name="statobr-cloud-binding"]').count()==1
            assert page.get_by_test_id('cloud-storage-notice').is_visible()
            assert page.get_by_text('Данные на сервере',exact=True).is_visible()
            assert not page.get_by_text('Данные локально',exact=True).count()
            page.get_by_role('button',name='Новый проект').click()
            page.get_by_placeholder('Например, Исследование постурального баланса').fill('Synthetic cloud check')
            page.locator('.modal').get_by_role('button',name='Создать проект').click()
            page.get_by_role('heading',name='Обзор проекта').wait_for(timeout=15000)
            page.get_by_role('button',name='Наборы данных').click()
            page.locator('input[type="file"]').first.set_input_files({'name':'synthetic.csv','mimeType':'text/csv','buffer':b'x,y\n1,2\n3,4\n'})
            page.get_by_role('button',name='Подтвердить импорт').click()
            page.get_by_role('dialog').wait_for(state='hidden',timeout=15000)
            page.get_by_text('Таблица данных',exact=True).first.wait_for(timeout=15000)
            assert not page.locator('[data-testid="ui-root-recovery"]').count()
            assert not page.locator('[data-testid="ui-screen-recovery"]').count()
            assert not errors,errors
            browser.close()
        print('CLOUD_BROWSER_OK')
    finally:
        runner.should_exit=True;thread.join(5)
