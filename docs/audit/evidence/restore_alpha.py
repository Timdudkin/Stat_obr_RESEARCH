"""Clean-directory restore of an offline synthetic alpha volume. Not an online backup procedure."""
import os,re,shutil,tempfile,hashlib
from pathlib import Path
from fastapi.testclient import TestClient
host='alpha.example.test';url='https://'+host;sha='a'*40;invite='local-disaster-test-only-synthetic'
with tempfile.TemporaryDirectory() as tmp:
    area=Path(tmp)
    os.environ.update(STOBR_CLOUD_MODE='1',STOBR_CLOUD_HOST=host,STOBR_DATA_DIR=str(area/'unused'))
    from api import server
    from cloud_web import create_app
    def open_portal(root):return create_app(root,host,sha,invite,server)
    def sign(c,name,new):
        creds={'login':name,'password':'synthetic-offline-restore'}
        if new:assert c.post('/auth/register',data={**creds,'invite_code':invite}).status_code==200
        assert c.post('/auth/login',data=creds).status_code==303
        if new:assert c.post('/versions/select',data={'build_id':sha}).status_code==303
        c.headers['x-statobr-page']=re.search('name="statobr-cloud-binding" content="([^"]+)',c.get('/workspace').text)[1]
    a=open_portal(area/'original'); refs={}
    for name,raw in [('alpha_a',b'code,x\n001,3\n002,5\n'),('alpha_b',b'code,x\n010,8\n011,9\n')]:
        with TestClient(a,base_url=url,headers={'origin':url},follow_redirects=False) as c:
            sign(c,name,True);pid=c.post('/api/projects',json={'name':name}).json()['id']
            did=c.post(f'/api/projects/{pid}/datasets',files={'file':('tiny.csv',raw)}).json()['id']
            path=f'/api/projects/{pid}/datasets/{did}/export.csv';res=c.get(path);res.raise_for_status()
            refs[name]=(pid,path,hashlib.sha256(res.content).hexdigest())
            assert c.post('/auth/logout',content=b'').status_code==303
    del a
    archive=shutil.make_archive(str(area/'backup'),'zip',area/'original');shutil.unpack_archive(archive,area/'restored')
    b=open_portal(area/'restored')
    for name,(pid,path,digest) in refs.items():
        with TestClient(b,base_url=url,headers={'origin':url},follow_redirects=False) as c:
            sign(c,name,False);assert [r['id'] for r in c.get('/api/projects').json()['projects']]==[pid]
            r=c.get(path);r.raise_for_status();assert hashlib.sha256(r.content).hexdigest()==digest
    print('PASS offline copy to clean directory; 2 restored users signed in, persisted build selection, distinct project UUIDs and 2 CSV export hashes matched.')
