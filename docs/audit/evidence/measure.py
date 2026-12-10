"""Local synthetic benchmark. Start from repository root with PYTHONPATH=backend:. .
Each invocation measures one size in a fresh process. No external services."""
import os, tempfile, sys, time, json, resource
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
with tempfile.TemporaryDirectory() as root:
    os.environ['STOBR_DATA_DIR']=root
    from api.server import app
    c=TestClient(app,base_url='http://127.0.0.1:8765')
    n=int(sys.argv[1])
    raw=('x,y,g\n'+''.join(f'{i%97},{(i*7+i//9)%113},{"B" if i%2 else "A"}\n' for i in range(n))).encode()
    data={'n':n,'trial':int(os.getenv('AUDIT_TRIAL','1')),'bytes':len(raw),'times_s':{},'cpu_s':{}}
    def measure(key,run):
        t=time.perf_counter(); cpu=time.process_time(); result=run()
        data['cpu_s'][key]=round(time.process_time()-cpu,5)
        data['times_s'][key]=round(time.perf_counter()-t,5)
        if result.status_code>=400:
            data[key+'_error']=[result.status_code,result.text[:180]]
        return result
    p=c.post('/api/projects',json={'name':'Synthetic audit'});p.raise_for_status()
    base='/api/projects/'+p.json()['id']+'/datasets'
    f=lambda:{'file':('synthetic.csv',raw,'text/csv')}
    prev=measure('preview',lambda:c.post('/api/import/preview',files=f()))
    if prev.status_code==200:
        a=measure('import',lambda:c.post(base,files=f()));a.raise_for_status()
        ds=base+'/'+a.json()['id']
        table=lambda:c.get(ds+'/table',params={'page':1,'size':30})
        measure('table_first',table);measure('table_warm',table)
        measure('filter',lambda:c.get(ds+'/table',params={'column':'g','search':'B'}))
        measure('pearson',lambda:c.post(ds+'/table-analysis',json={'version':1,'columns':['x','y'],'numeric':['x','y'],'mode':'correlation'}))
        spec={'expected_version':1,'columns':['x'],'types':{'x':'numeric'},'bins':10,'normality':False}
        v=measure('plot_and_summary',lambda:c.post(ds+'/descriptive/preview',json=spec))
        measure('docx',lambda:c.post(ds+'/descriptive/export',json={'spec':spec,'format':'docx','signature':v.json().get('signature')}))
        measure('pdf',lambda:c.post(ds+'/descriptive/export',json={'spec':spec,'format':'pdf','signature':v.json().get('signature')}))
        if n==10000:
            with ThreadPoolExecutor(4) as pool:
                t=time.perf_counter()
                def read(i):
                    start=time.perf_counter(); res=table();res.raise_for_status();return round(time.perf_counter()-start,5)
                data['four_parallel_table_seconds']=list(pool.map(read,range(4)))
                data['four_wall_seconds']=round(time.perf_counter()-t,5)
    data['process_peak_MiB']=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)
    print(json.dumps(data,ensure_ascii=False))
