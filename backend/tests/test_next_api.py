"""Интеграционная проверка нового FastAPI с реальным ядром (без Streamlit)."""
from __future__ import annotations
import importlib
import sys

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('STOBR_DATA_DIR',str(tmp_path/'projects'))
    # В разных тестах нельзя случайно читать чужую файловую систему.
    sys.modules.pop('api.server',None)
    m=importlib.import_module('api.server')
    with TestClient(m.app) as c:
        yield c
    sys.modules.pop('api.server',None)


def ok(response):
    assert response.status_code in (200,201), response.text
    return response.json()


def project(client,name='Пробное исследование'):
    return ok(client.post('/api/projects',json={'name':name,'description':'Проверка API'}))


def upload(client,pid,name,content):
    return ok(client.post(f'/api/projects/{pid}/datasets',files={'file':(name,content,'text/csv')}))


def test_project_import_edit_history_report_study_backup(client):
    pid=project(client)['id']
    raw=('id,a,b,group\n001,1,2,A\n002,2,4,A\n003,3,7,B\n004,4,8,B\n005,5,11,B\n006,6,13,A\n').encode()
    ds=upload(client,pid,'research.csv',raw)
    did=ds['id']; base=f'/api/projects/{pid}/datasets/{did}'
    t=ok(client.get(base+'/table'))
    assert t['total']==6
    assert t['rows'][0]['id']=='001' and t['rows'][1]['id']=='002'
    assert t['columns']==['id','a','b','group']
    assert ok(client.get(base+'/table',params={'search':'B','column':'group'}))['filtered']==3
    r=ok(client.get(base+'/table',params={'search':'B'}))
    assert r['filtered']==3
    gid=ok(client.post(base+'/groups',json={'version':1,'spec':{'name':'B', 'source':'conditions', 'conditions':[{'column':'group','operator':'eq','value':'B'}]}}))['id']
    assert gid
    plan={'columns':['a','b'],'roles':{},'row_filter':{'mode':'all'},'paired':False,'chart':None,'test_mode':'auto','alpha':0.05}
    pre=ok(client.post(base+'/analysis/preview',json={'plan':plan}))
    assert pre['n']==6 and pre['result']['name']
    saved=ok(client.post(base+'/analysis/save',json={'plan':plan,'title':'Проверка зависимости','version':1}))
    rid=saved['id']
    spec={'name':'Связь показателей','question':'Есть ли связь A и B?', 'hypothesis':'Предполагается положительная связь', 'design':'exploratory', 'notes':'','report_ids':[rid]}
    study=ok(client.post(base+'/studies',json={'version':1,'spec':spec}))
    assert study['id']
    preview=ok(client.post(base+'/edits/preview',json={'version':1,'edits':[{'row_id':t['rows'][0]['_row_id'],'column':'a','value':'10'}]}))
    assert preview['count']==1
    ok(client.post(base+'/edits',json={'version':1,'edits':[{'row_id':t['rows'][0]['_row_id'],'column':'a','value':'10'}]}))
    assert ok(client.get(base+'/table'))['rows'][0]['a']==10
    old=ok(client.get(base+'/versions'))
    assert len(old['versions'])==2 and old['dataset']['current_version']==2
    assert ok(client.get(base+'/reports'))['reports'][0]['stale']
    assert ok(client.get(base+'/studies'))['studies'][0]['stale']
    assert client.post(base+'/edits',json={'version':1,'edits':[{'row_id':t['rows'][0]['_row_id'],'column':'a','value':'11'}]}).status_code==409
    archive=client.get('/api/backup.zip')
    assert archive.status_code==200 and archive.content[:2]==b'PK'
    health=ok(client.get('/api/doctor'))
    assert isinstance(health,dict)
    assert client.get(base+'/reports/'+rid+'.html').status_code==200


def test_fuzzy_merge_and_isolation(client):
    pid=project(client,'Объединение')['id']
    left=upload(client,pid,'left.csv','ФИО,Возраст\nИванов Иван,30\nПетров Пётр,40\n'.encode())
    right=upload(client,pid,'right.csv','ФИО,Показатель\nИванов Иван,12\nПетров Пётр,25\n'.encode())
    path=f'/api/projects/{pid}/matching'
    body={'left_id':left['id'],'right_id':right['id'],'left_version':1,'right_version':1,
          'fields':[{'left':'ФИО','right':'ФИО','kind':'name','weight':1,'strict':False}],
          'cutoff':80,'top_n':5,'mode':'columns'}
    found=ok(client.post(path+'/candidates',json=body))['candidates']
    assert len(found)>=2
    assert {'Строка 1','Строка 2'}<=set(found[0])
    pairs=[[1,1],[2,2]]
    preview=ok(client.post(path+'/preview',json={**body,'pairs':pairs}))
    assert preview['rows']==2
    merged=ok(client.post(path+'/commit',json={**body,'pairs':pairs}))
    assert merged['result_dataset']['id'] not in (left['id'],right['id'])
    another=project(client,'Другой')['id']
    assert client.get(f'/api/projects/{another}/datasets/{left["id"]}/table').status_code==404


def test_quality_operations_and_origin_protection(client):
    pid=project(client,'Контроль качества')['id']
    ds=upload(client,pid,'quality.csv','id,count,flag\n001,5,A\n001,5,A\n003,90,B\n004,9,B\n'.encode())
    did=ds['id'];base=f'/api/projects/{pid}/datasets/{did}'
    assert client.post(base+'/limits/preview',json={'bounds':{'count':{'low':0,'high':20}}},
                       headers={'Origin':'https://evil.example'}).status_code==403
    dup=ok(client.post(base+'/duplicates/search',json={'mode':'exact','columns':['id','count','flag']}))
    assert dup['count']==1
    assert ok(client.post(base+'/duplicates/remove',json={'version':1,'mode':'exact','columns':['id','count','flag'],'pairs':[[1,2]]}))['removed']==1
    assert ok(client.get(base+'/table'))['total']==3
    replaced=ok(client.post(base+'/replacements/preview',json={'rules':[{'column':'flag','old':'B','new':'C'}]}))
    assert replaced['total']==2
    assert ok(client.post(base+'/replacements',json={'version':2,'rules':[{'column':'flag','old':'B','new':'C'}]}))['version']==3
    bnd=ok(client.post(base+'/limits/preview',json={'bounds':{'count':{'low':0,'high':20}}}))
    assert bnd['total']==1
    assert ok(client.post(base+'/limits',json={'version':3,'bounds':{'count':{'low':0,'high':20}}}))['version']==4
    r=ok(client.get(base+'/table'))
    assert sum(x['count'] is None for x in r['rows'])==1
    assert [x['flag'] for x in r['rows']]==['A','C','C']
    assert ok(client.get(base+'/versions'))['dataset']['current_version']==4
