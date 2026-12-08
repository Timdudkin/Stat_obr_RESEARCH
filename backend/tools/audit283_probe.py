import os,sys,tempfile,random,io,json
from pathlib import Path
import numpy as np,pandas as pd
from fastapi.testclient import TestClient
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))
with tempfile.TemporaryDirectory() as td:
 os.environ['STOBR_DATA_DIR']=str(Path(td)/'projects')
 from api.server import app
 with TestClient(app,raise_server_exceptions=False) as c:
  assert (p:=c.post('/api/projects',json={'name':'AUDIT'})).status_code==201,p.text
  pid=p.json()['id']; bad=[];tested=0
  cases={
    'small':pd.DataFrame({'id':[1],'flag':[1],'value':[10.0],'status':['A']}),
    'mixed':pd.DataFrame({'id':range(1,20),'flag':[0,1]*9+[0],'value':[float(i) if i%7 else None for i in range(19)],'str_val':['  ' if i%5==0 else str(i) for i in range(19)],'status':['A' if i%2 else 'B' for i in range(19)]}),
    'constant':pd.DataFrame({'id':range(40),'constant':[9.0]*40,'flag':[0,1]*20,'status':['same']*40}),
    'sparse':pd.DataFrame({'id':range(60),'onlyna':[None]*60,'numeric':[i if i%2 else None for i in range(60)],'category':['A' if i%3 else None for i in range(60)]}),
    'manycategories':pd.DataFrame({'id':range(130),'score':np.arange(130,dtype=float),'category':[f'C{i}' for i in range(130)]}),
    'tricky_names':pd.DataFrame({'Student ID':['001','002','003','004'],'Mean Result':[3.2,3.4,3.1,3.8],'group':[0,1,0,1],'region':['北','南','北','南']}),
  }
  for label,frame in cases.items():
   raw=frame.to_csv(index=False).encode('utf-8')
   r=c.post(f'/api/projects/{pid}/datasets',files={'file':(label+'.csv',raw,'text/csv')});tested+=1
   if r.status_code!=201:bad.append((label,'upload',r.status_code,r.text[:250]));continue
   did=r.json()['id']
   pref=f'/api/projects/{pid}/datasets/{did}'
   for ep in ['/table','/audit','/versions','/groups','/studies','/reports','/identities','/visits','/paired','/repeated','/dictionary','/descriptive/metadata','/design/metadata']:
    r=c.get(pref+ep);tested+=1
    if r.status_code>=500:bad.append((label,ep,r.status_code,r.text[:250]))
   for sel in [list(frame.columns),[col for col in frame.columns if col!='id'],[frame.columns[-1]],[],['missing_col']]:
    for group in [None,frame.columns[-1],frame.columns[0]]:
     spec={'expected_version':1,'columns':sel,'group_by':group}
     r=c.post(pref+'/descriptive/preview',json=spec);tested+=1
     if r.status_code>=500:bad.append((label,'description',r.status_code,r.text[:250],spec))
   for goal,config in [('describe',{'columns':['value']}),('correlation',{'x':'value','y':'flag'}),('welch',{'outcome':'value','condition':'flag','level_a':'0','level_b':'1','alpha':0.05,'subject':''}),('chart',{'chart_type':'histogram','column':'value','bins':10})]:
    graph={'name':'Audit','nodes':[{'id':'source','kind':'source','inputs':[],'config':{'dataset_id':did,'version':1}},{'id':'main','kind':goal,'inputs':['source'],'config':config}]}
    r=c.post(f'/api/projects/{pid}/workflows/preview',json={'spec':graph});tested+=1
    if r.status_code>=500:bad.append((label,'workflow '+goal,r.status_code,r.text[:250]))
 print('TESTED',tested,'FAILED_500',len(bad))
 for row in bad[:35]:print('BAD:',row)
