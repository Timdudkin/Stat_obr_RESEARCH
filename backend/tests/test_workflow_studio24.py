"""General-purpose Workflow Studio: science/education/commerce, no domain specifics."""
from __future__ import annotations

import importlib
import sys
from io import BytesIO

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from core.project_storage import ProjectStorage, ConflictError
from core.workflow_studio import WorkflowStudio, _normalize
from core.workspace_backup import WorkspaceArchive


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('STOBR_DATA_DIR',str(tmp_path/'wf'))
    sys.modules.pop('api.server',None)
    app=importlib.import_module('api.server').app
    with TestClient(app) as c:
        yield c
    sys.modules.pop('api.server',None)


def ok(resp):
    assert resp.status_code in (200,201), resp.text
    return resp.json()


def create(client, title='General science'):
    pid=ok(client.post('/api/projects',json={'name':title}))['id']
    raw='subject,condition,score,score2\n001,A,10,3\n002,A,11,4\n003,A,9,2\n004,B,15,8\n005,B,14,7\n006,B,16,9\n007,B,,10\n'.encode()
    ds=ok(client.post(f'/api/projects/{pid}/datasets',files={'file':('measurements.csv',raw,'text/csv')}))
    return pid,ds['id']


def graph(did,version=1):
    return {'name':'Обработка без привязки к предметной области','description':'Источники и две ветви', 'nodes':[
        {'id':'src','kind':'source','inputs':[], 'config':{'dataset_id':did,'version':version}},
        {'id':'clean','kind':'drop_missing','inputs':['src'],'config':{'columns':['score'],'mode':'any','include_blank':True}},
        {'id':'delta','kind':'derive','inputs':['clean'],'config':{'target':'diff','formula':'col("score") - col("score2")'}},
        {'id':'describe','kind':'describe','inputs':['delta'],'config':{'columns':['score','diff']}},
        {'id':'test','kind':'welch','inputs':['delta'],'config':{'outcome':'score','condition':'condition','level_a':'A','level_b':'B','subject':'subject','alpha':0.05}},
        {'id':'alt','kind':'filter','inputs':['src'],'config':{'column':'condition','operator':'eq','value':'A'}},
    ]}


def test_workflow_dag_branch_and_results(client):
    pid,did=create(client)
    base=f'/api/projects/{pid}/workflows'
    pre=ok(client.post(base+'/preview',json={'spec':graph(did)}))
    assert len(pre['nodes'])==6 and pre['persisted'] is False
    assert next(x for x in pre['nodes'] if x['node_id']=='clean')['removed']==1
    test=next(x for x in pre['nodes'] if x['node_id']=='test')
    assert test['statistics']['result']['difference_b_minus_a']==5
    assert next(x for x in pre['nodes'] if x['node_id']=='alt')['rows']==3
    wf=ok(client.post(base,json={'spec':graph(did)}))
    assert wf['revision']==1 and not wf['stale']
    rid=ok(client.post(base+f'/{wf["id"]}/runs',json={'expected_revision':1}))
    assert next(x for x in rid['nodes'] if x['node_id']=='describe')['statistics'][0]['column']=='score'
    history=ok(client.get(base+f'/{wf["id"]}/runs'))['runs']
    assert history[0]['id']==rid['id'] and not history[0]['stale']
    assert 'previews' not in history[0]
    assert all('rows' not in x or isinstance(x['rows'],int) for x in history[0]['nodes'])


def test_workflow_merge_two_sources(client):
    pid,did=create(client)
    extra=ok(client.post(f'/api/projects/{pid}/datasets',files={'file':('ids.csv',b'subject,gender\n001,F\n002,M\n003,F\n004,F\n005,M\n006,F\n007,F\n','text/csv')}))
    spec={'name':'Два источника', 'nodes':[
        {'id':'a','kind':'source','inputs':[],'config':{'dataset_id':did,'version':1}},
        {'id':'b','kind':'source','inputs':[],'config':{'dataset_id':extra['id'],'version':1}},
        {'id':'m','kind':'merge','inputs':['a','b'],'config':{'left_key':'subject','right_key':'subject','how':'inner'}},
        {'id':'s','kind':'select','inputs':['m'],'config':{'columns':['subject','score','gender']}},
    ]}
    out=ok(client.post(f'/api/projects/{pid}/workflows/preview',json={'spec':spec}))
    assert out['nodes'][2]['rows']==7 and out['previews']['s']['rows'][0]['gender']=='F'
    # Duplicate keys should be a visible scientific error, not a Cartesian join.
    spec['nodes'][1]['config']['dataset_id']=did
    assert client.post(f'/api/projects/{pid}/workflows/preview',json={'spec':spec}).status_code==400  # same schema suffix collision on merge/select


def test_workflow_published_dataset_and_provenance(client):
    pid,did=create(client)
    base=f'/api/projects/{pid}/workflows'
    wf=ok(client.post(base,json={'spec':graph(did)}))
    run=ok(client.post(base+f'/{wf["id"]}/runs',json={'expected_revision':1}))
    created=ok(client.post(base+f'/{wf["id"]}/publish',json={'run_id':run['id'],'node_id':'delta','name':'Результат обработки'}))
    assert created['current_version']==1
    table=ok(client.get(f'/api/projects/{pid}/datasets/{created["id"]}/table'))
    assert table['total']==6 and 'diff' in table['columns']
    assert client.post(base+f'/{wf["id"]}/publish',json={'run_id':run['id'],'node_id':'delta','name':'again'}).status_code==409
    assert client.post(base+f'/{wf["id"]}/publish',json={'run_id':run['id'],'node_id':'test','name':'bad'}).status_code==400
    # Check published provenance row is persisted.
    from api.server import storage
    with storage._conn() as db:
        assert db.execute('SELECT dataset_id FROM wf_published WHERE run_id=?',(run['id'],)).fetchone()[0]==created['id']


def test_cycle_or_unknowns_rejected():
    s={'name':'Test','nodes':[{'id':'a','kind':'source','inputs':[],'config':{}},
                              {'id':'b','kind':'filter','inputs':['c'],'config':{}},
                              {'id':'c','kind':'filter','inputs':['b'],'config':{}}]}
    with pytest.raises(ValueError,match='цикл'):_normalize(s)
    s['nodes'][1]['inputs']=['unknown']
    with pytest.raises(ValueError,match='вход не найден'):_normalize(s)
    s['nodes'][1]['inputs']=['a'];s['nodes'][2]['inputs']=['b']
    assert len(_normalize(s)[1])==3
    s['nodes'].append({'id':'foo;delete','kind':'select','inputs':['a']})
    with pytest.raises(ValueError):_normalize(s)


def test_update_conflict_and_stale_sources(client):
    pid,did=create(client);base=f'/api/projects/{pid}/workflows'
    wf=ok(client.post(base,json={'spec':graph(did)}))
    modified=graph(did);modified['description']='Новая версия'
    upd=ok(client.put(base+f'/{wf["id"]}',json={'expected_revision':1,'spec':modified}))
    assert upd['revision']==2
    assert client.put(base+f'/{wf["id"]}',json={'expected_revision':1,'spec':modified}).status_code==409
    assert client.post(base+f'/{wf["id"]}/runs',json={'expected_revision':1}).status_code==409
    runs=ok(client.post(base+f'/{wf["id"]}/runs',json={'expected_revision':2}))
    # Explicit data edit: pinned version is now stale; no silent recomputation.
    table=ok(client.get(f'/api/projects/{pid}/datasets/{did}/table'))
    pre=ok(client.post(f'/api/projects/{pid}/datasets/{did}/edits/preview',json={'version':1,'edits':[{'row_id':table['rows'][0]['_row_id'],'column':'score','value':'12'}]}))
    ok(client.post(f'/api/projects/{pid}/datasets/{did}/edits',json={'version':1,'edits':[{'row_id':table['rows'][0]['_row_id'],'column':'score','value':'12'}]}))
    assert ok(client.get(base+f'/{wf["id"]}'))['stale']
    assert ok(client.get(base+f'/{wf["id"]}/runs'))['runs'][0]['stale']
    assert client.post(base+f'/{wf["id"]}/runs',json={'expected_revision':2}).status_code==409
    assert client.post(base+f'/{wf["id"]}/publish',json={'run_id':runs['id'],'node_id':'delta','name':'bad'}).status_code==409
    modified['nodes'][0]['config']['version']=2
    ok(client.put(base+f'/{wf["id"]}',json={'expected_revision':2,'spec':modified}))
    assert ok(client.post(base+f'/{wf["id"]}/runs',json={'expected_revision':3}))['revision']==3
    assert len(ok(client.get(base+f'/{wf["id"]}/history'))['history'])==3


def test_projects_isolated(client):
    one,did=create(client)
    two=ok(client.post('/api/projects',json={'name':'Second project'}))['id']
    assert client.post(f'/api/projects/{two}/workflows',json={'spec':graph(did)}).status_code==404
    wf=ok(client.post(f'/api/projects/{one}/workflows',json={'spec':graph(did)}))
    assert client.get(f'/api/projects/{two}/workflows/{wf["id"]}').status_code==404
    assert client.get(f'/api/projects/{two}/workflows/{wf["id"]}/runs').status_code==404


def test_workflow_restore_from_archive(tmp_path):
    from core.workspace_backup import WorkspaceArchive
    store=ProjectStorage(tmp_path/'source')
    pid=store.create_project('Education')['id']
    frame=pd.DataFrame({'student':['001','002','003'],'score':[40,50,70]})
    did=store.add_dataset(pid,'grades.csv',frame.to_csv(index=False).encode(),frame)['id']
    wf=WorkflowStudio(store)
    spec={'name':'Grades','nodes':[{'id':'src','kind':'source','inputs':[],'config':{'dataset_id':did,'version':1}},
                                  {'id':'desc','kind':'describe','inputs':['src'],'config':{'columns':['score']}}]}
    saved=wf.save(pid,spec)
    run=wf.run(pid,saved['id'],expected_revision=1)
    backup=tmp_path/'safe.zip';WorkspaceArchive(store).create(backup)
    dest=tmp_path/'restored';WorkspaceArchive.restore(backup,dest)
    other=WorkflowStudio(ProjectStorage(dest))
    assert other.runs(pid,saved['id'])[0]['id']==run['id']
    assert other.preview(pid,spec)['nodes'][-1]['statistics'][0]['mean']==pytest.approx(160/3)


def test_security_and_guardrails(client):
    pid,did=create(client)
    path=f'/api/projects/{pid}/workflows/preview'
    for changes in [
        {'id':'broken','kind':'derive','inputs':['src'],'config':{'target':'out','formula':'__import__("os").system("id")'}},
        {'id':'broken','kind':'filter','inputs':['src'],'config':{'column':'subject','operator':'bad','value':'001'}},
        {'id':'broken','kind':'select','inputs':['src'],'config':{'columns':['absent']}},
    ]:
        spec={'name':'Unsafe','nodes':[{'id':'src','kind':'source','inputs':[],'config':{'dataset_id':did,'version':1}},changes]}
        assert client.post(path,json={'spec':spec}).status_code==400
    assert client.post(path,json={'spec':graph(did)},headers={'Origin':'https://external.example'}).status_code==403


def test_doctor_detects_forged_workflow_summary(tmp_path):
    from core.workspace_health import WorkspaceDoctor
    store=ProjectStorage(tmp_path/'integrity')
    pid=store.create_project('General data')['id']
    frame=pd.DataFrame({'unit':['X','Y','Z'],'value':[10,30,50]})
    did=store.add_dataset(pid,'general.csv',frame.to_csv(index=False).encode(),frame)['id']
    workflows=WorkflowStudio(store)
    spec={'name':'Report','nodes':[{'id':'a','kind':'source','inputs':[],'config':{'dataset_id':did,'version':1}},
                                   {'id':'b','kind':'describe','inputs':['a'],'config':{'columns':['value']}}]}
    wf=workflows.save(pid,spec);run=workflows.run(pid,wf['id'],expected_revision=1)
    doctor=WorkspaceDoctor(store).check(scan_orphans=False)
    assert doctor['ok'] and doctor['stats']['workflows']==1 and doctor['stats']['workflow_runs']==1
    with store._conn() as db:
        db.execute('UPDATE wf_runs SET results_json=? WHERE id=?',('[]',run['id']))
    damaged=WorkspaceDoctor(store).check(scan_orphans=False)
    assert not damaged['ok'] and any(e['code']=='invalid_workflow_result_checksum' for e in damaged['issues'])
    assert not workflows.runs(pid,wf['id'])[0]['integrity_ok']


def test_doctor_detects_invalid_historical_source_scope(tmp_path):
    from core.workspace_health import WorkspaceDoctor
    store=ProjectStorage(tmp_path/'scope')
    p1=store.create_project('One')['id'];p2=store.create_project('Two')['id']
    frame=pd.DataFrame({'value':[1,2,3]})
    first=store.add_dataset(p1,'one.csv',frame.to_csv(index=False).encode(),frame)['id']
    other=store.add_dataset(p2,'other.csv',frame.to_csv(index=False).encode(),frame)['id']
    wf=WorkflowStudio(store)
    spec={'name':'Scope','nodes':[{'id':'a','kind':'source','inputs':[],'config':{'dataset_id':first,'version':1}}]}
    saved=wf.save(p1,spec)
    assert WorkspaceDoctor(store).check(scan_orphans=False)['ok']
    import json
    spec['nodes'][0]['config']['dataset_id']=other
    with store._conn() as db:
        db.execute('UPDATE wf_workflows SET spec_json=? WHERE id=?',(json.dumps(spec),saved['id']))
    result=WorkspaceDoctor(store).check(scan_orphans=False)
    assert not result['ok']
    assert any(x['code'] in ('invalid_workflow_source','broken_workflow_history') for x in result['issues'])


def test_statistical_node_rejects_pseudoreplication(client):
    pid=ok(client.post('/api/projects',json={'name':'Duplicated subject'}))['id']
    raw='subject,group,score\n001,A,10\n001,A,11\n002,A,12\n003,A,13\n004,B,14\n005,B,15\n006,B,16\n'.encode()
    ds=ok(client.post(f'/api/projects/{pid}/datasets',files={'file':('sample.csv',raw,'text/csv')}))
    wf={'name':'Invalid independence','nodes':[
        {'id':'s','kind':'source','inputs':[],'config':{'dataset_id':ds['id'],'version':1}},
        {'id':'w','kind':'welch','inputs':['s'],'config':{'condition':'group','outcome':'score','subject':'subject','level_a':'A','level_b':'B'}}]}
    result=client.post(f'/api/projects/{pid}/workflows/preview',json={'spec':wf})
    assert result.status_code==400
    assert 'независимый' in result.text or 'присутствует несколько раз' in result.text


def test_all_24_node_limit_rejects_extra():
    nodes=[{'id':'a','kind':'source','inputs':[],'config':{}}]
    for i in range(1,25):
        nodes.append({'id':'n'+str(i),'kind':'select','inputs':[nodes[-1]['id']],'config':{}})
    assert len(nodes)==25
    with pytest.raises(ValueError,match='24'):
        _normalize({'name':'Too many','nodes':nodes})
