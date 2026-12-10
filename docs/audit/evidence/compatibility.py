"""In two actual checkouts, never on existing projects. Pass old checkout then new checkout."""
import json,sys,os,tempfile,subprocess,shutil
from pathlib import Path
child=r"""
from core.project_storage import ProjectStorage
import sys,json,pandas as pd
store=ProjectStorage(sys.argv[1]); mode=sys.argv[2]; ref=json.loads(sys.argv[3])
if mode=='create':
    p=store.create_project('synthetic')['id']; df=pd.DataFrame({'code':['001','002'],'x':[2.5,3.5]}); d=store.add_dataset(p,'tiny.csv',df.to_csv(index=False).encode(),df)['id']
else:p,d=ref
if mode=='update':
    df=store.load_dataset(p,d);df.loc[1,'x']=4.5
    store.commit_dataset(p,d,df,'Synthetic update',expected_version=1)
print(json.dumps({'ref':[p,d],'v':store.get_dataset(p,d)['current_version'],'original':store.load_dataset(p,d,1).to_dict('list'),'latest':store.load_dataset(p,d).to_dict('list')}))
"""
def run(tree,root,mode,ids=[]):
    return json.loads(subprocess.check_output([sys.executable,'-c',child,str(root),mode,json.dumps(ids)],cwd=tree,env=dict(os.environ,PYTHONPATH=str(tree/'backend')),text=True))
old,new=map(lambda x:Path(x).resolve(),sys.argv[1:3])
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp);a=run(old,base/'one','create')
    shutil.copytree(base/'one',base/'two');b=run(new,base/'two','update',a['ref'])
    shutil.copytree(base/'two',base/'read-old');c=run(old,base/'read-old','read',a['ref'])
    assert b==c and a['original']==c['original'] and c['latest']['x']==[2.5,4.5] and c['v']==2
    print('PASS original IDs, text 001/002, source v1 and edited v2 survive reopening by older code, independent data copies.')
