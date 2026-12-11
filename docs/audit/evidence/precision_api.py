"""Compare original synthetic CSV, API preview/table and export; no persistent workspace."""
import tempfile,os,json
from fastapi.testclient import TestClient
with tempfile.TemporaryDirectory() as tmp:
    os.environ['STOBR_DATA_DIR']=tmp
    from api.server import app
    c=TestClient(app);p=c.post('/api/projects',json={'name':'synthetic'}).json()['id']
    for values in (['0.10000000001','0.10000000002'],['1.0e-15','1.1e-15','1.2e-15']):
        raw=('x\n'+'\n'.join(values)+'\n').encode()
        files={'file':('x.csv',raw)}
        v=c.post('/api/import/preview',files=files);v.raise_for_status()
        u=c.post('/api/projects/'+p+'/datasets',files=files);u.raise_for_status()
        base='/api/projects/'+p+'/datasets/'+u.json()['id']
        t=c.get(base+'/table');t.raise_for_status();e=c.get(base+'/export.csv');e.raise_for_status()
        print(json.dumps({'source':values,'preview':[r['x'] for r in v.json()['rows']],'table':[r['x'] for r in t.json()['rows']],'export':e.text.lstrip('\ufeff').splitlines()[1:]}))
