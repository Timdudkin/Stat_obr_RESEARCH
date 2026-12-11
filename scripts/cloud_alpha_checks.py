"""HTTP integration checks against the real statistical API, not mocked routes."""
import io
import re
import sqlite3
import sys
from pathlib import Path
import asyncio
import httpx
import zipfile
from fastapi.testclient import TestClient
from api import server
from cloud_web import create_app, COOKIE

root=Path(sys.argv[1]); host='alpha.example.test'; url='https://'+host
build='a'*40; other='b'*40; invite='test-invite-secret-0123456789'; password='long-testing-password'
app=create_app(root,host,build,invite,server)

def client(app=app): return TestClient(app,base_url=url,headers={'origin':url},follow_redirects=False)
def ok(r, status=200):
    assert r.status_code == status, (r.status_code,r.text[:500]); return r.json()
def bind(c):
    r=c.get('/workspace');assert r.status_code==200
    token=re.search(r'name="statobr-cloud-binding" content="([0-9a-f]{64})"',r.text).group(1)
    c.headers['X-Statobr-Page']=token
    return token

def register(c,name):
    assert c.post('/auth/register',data={'login':name,'password':password,'invite_code':invite}).status_code==200
    assert c.post('/auth/login',data={'login':name,'password':password}).status_code==303
    assert c.get('/api/projects').status_code==409
    assert c.post('/versions/select',data={'build_id':build}).status_code==303
    bind(c)

with client() as a, client() as b:
    assert ok(a.get('/health'))['mode']=='server-alpha'
    assert a.get('/').headers['referrer-policy']=='same-origin'
    assert a.get('/health').headers['referrer-policy']=='no-referrer'
    assert a.post('/auth/register',headers={'origin':'null'},data={'login':'null-origin','password':password,'invite_code':invite}).status_code==403
    assert a.post('/auth/register',headers={'sec-fetch-site':'cross-site'},data={'login':'cross-site','password':password,'invite_code':invite}).status_code==403
    assert a.get('/health',headers={'host':'healthcheck.railway.app'}).status_code==200
    assert a.get('/',headers={'host':'evil.test'}).status_code==400
    assert a.get('/api/projects').status_code==401
    assert a.get('/api/backup.zip').status_code==401
    assert a.get('/workspace').status_code==303
    assert a.get('/api/docs').status_code==404
    assert a.post('/auth/register',headers={'origin':'https://evil.test'},data={'login':'alice','password':password,'invite_code':invite}).status_code==403
    assert a.post('/auth/register',data={'login':'alice','password':password,'invite_code':'wrong'}).status_code==403
    register(a,'alice'); register(b,'bob')
    assert a.get('/api/projects',headers={'X-Statobr-Page':b.headers['X-Statobr-Page']}).status_code==409
    assert a.post('/api/projects',headers={'X-Statobr-Page':b.headers['X-Statobr-Page']},json={'name':'stale tab'}).status_code==409
    assert a.get('/workspace').status_code==200
    assert 'Личный кабинет' in a.get('/workspace').text
    assert a.get('/workspace').headers['referrer-policy']=='same-origin'
    assert a.get('/api/updates/status').json()['enabled'] is False
    assert a.post('/api/updates/switch',json={'action':'stop'}).status_code==404
    assert a.get('/api/doctor').status_code==404
    assert a.post('/versions/select',data={'build_id':other}).status_code==404
    assert a.post('/api/projects',headers={'origin':'https://evil.test'},json={'name':'bad'}).status_code==403
    pa=ok(a.post('/api/projects',json={'name':'ALICE_PRIVATE'}),201)['id']
    pb=ok(b.post('/api/projects',json={'name':'BOB_PRIVATE'}),201)['id']
    da=ok(a.post(f'/api/projects/{pa}/datasets',files={'file':('a.csv',b'x;y\n1;2\n3;4\n','text/csv')}),201)['id']
    db=ok(b.post(f'/api/projects/{pb}/datasets',files={'file':('b.csv',b'x;y\n11;12\n13;14\n','text/csv')}),201)['id']
    assert b.get(f'/api/projects/{pa}').status_code==404
    assert b.get(f'/api/projects/{pa}/datasets/{da}/table').status_code==404
    assert b.post(f'/api/projects/{pa}/rename',json={'name':'hacked'}).status_code==404
    assert a.get(f'/api/projects/{pb}/datasets/{db}/export.csv').status_code==404
    assert a.post(f'/api/projects/{pa}/datasets/{da}/table-analysis',json={'columns':['x'],'numeric':['x'],'mode':'summary','version':1}).status_code==200
    async def concurrent_checks():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=url) as ac:
            async def check(token,binding,pid):
                for _ in range(5):
                    r=await ac.get('/api/projects',headers={'cookie':COOKIE+'='+token,'X-Statobr-Page':binding})
                    assert [p['id'] for p in ok(r)['projects']]==[pid]
            await asyncio.wait_for(asyncio.gather(check(a.cookies.get(COOKIE),a.headers['X-Statobr-Page'],pa),check(b.cookies.get(COOKIE),b.headers['X-Statobr-Page'],pb)),timeout=20)
    asyncio.run(concurrent_checks())
    r=a.get('/api/backup.zip');assert r.status_code==200,r.text[:500] if r.status_code!=200 else ''
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert any(pa in name for name in z.namelist())
        assert not any(pb in name for name in z.namelist())
    token=a.cookies.get(COOKIE); assert token
    assert a.post('/auth/logout',content=b'',headers={'content-length':'0'}).status_code==303
    assert a.get('/api/projects').status_code==401
    a.cookies.set(COOKIE,token,domain=host,path='/')
    assert a.get('/api/projects').status_code==401
    assert b.get('/api/projects').status_code==200
# Reopen persistent database and workspace, preserve selection.
with client(create_app(root,host,build,invite,server)) as c:
    assert c.post('/auth/login',data={'login':'alice','password':password}).status_code==303
    bind(c)
    assert [p['id'] for p in ok(c.get('/api/projects'))['projects']]==[pa]
# A different build must never silently read or migrate previous workspace.
with client(create_app(root,host,other,invite,server)) as c:
    assert c.post('/auth/login',data={'login':'alice','password':password}).status_code==303
    assert c.get('/api/projects').status_code==409
    assert c.post('/versions/select',data={'build_id':other}).status_code==303
    bind(c)
    assert ok(c.get('/api/projects'))['projects']==[]
with sqlite3.connect(root/'accounts.sqlite3') as con:
    assert con.execute('select count(*) from users').fetchone()[0]==2
    assert con.execute('select digest from users where login=?',('alice',)).fetchone()[0] != password.encode()
assert len(list(root.glob('workspaces/*/*/workspace.sqlite3')))==3
print('CLOUD_ALPHA_OK')
