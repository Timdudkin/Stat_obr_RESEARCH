"""Run with PR #7 worktree on PYTHONPATH. Two ordinary synthetic users on one ASGI loop."""
import asyncio,httpx,json,os,tempfile,re,time
from pathlib import Path
from contextlib import AsyncExitStack
async def run(root):
    host='alpha.example.test';origin='https://'+host;version='a'*40
    os.environ.update(STOBR_CLOUD_MODE='1',STOBR_CLOUD_HOST=host,STOBR_DATA_DIR=str(root/'unused'))
    from api import server
    from cloud_web import create_app
    invite='synthetic-local-invite-only';app=create_app(root,host,version,invite,server)
    async with AsyncExitStack() as stack:
        contexts=[]
        for name in ('researcher_a','researcher_b'):
            c=await stack.enter_async_context(httpx.AsyncClient(base_url=origin,transport=httpx.ASGITransport(app=app),headers={'origin':origin}))
            cred={'login':name,'password':'synthetic-test-password'}
            (await c.post('/auth/register',data={**cred,'invite_code':invite})).raise_for_status()
            assert (await c.post('/auth/login',data=cred)).status_code==303
            assert (await c.post('/versions/select',data={'build_id':version})).status_code==303
            binding=re.search('name="statobr-cloud-binding" content="([^"]+)',(await c.get('/workspace')).text)[1]
            c.headers['x-statobr-page']=binding
            p=(await c.post('/api/projects',json={'name':name})).json()['id']
            raw=('x,g\n'+''.join(f'{i%89},A\n' for i in range(10000))).encode()
            d=(await c.post(f'/api/projects/{p}/datasets',files={'file':('data.csv',raw)})).json()['id']
            path=f'/api/projects/{p}/datasets/{d}/table'
            (await c.get(path)).raise_for_status();contexts.append((c,path))
        async def read(t):
            c,path=t;start=time.perf_counter();r=await c.get(path);r.raise_for_status()
            assert r.json()['total']==10000;return round(time.perf_counter()-start,5)
        solo=await read(contexts[0]);start=time.perf_counter()
        pair=await asyncio.gather(*(read(t) for t in contexts))
        print(json.dumps(dict(rows_per_user=10000,single_s=solo,simultaneous_s=pair,wall_s=round(time.perf_counter()-start,5))))
with tempfile.TemporaryDirectory() as tmp:asyncio.run(run(Path(tmp)))
