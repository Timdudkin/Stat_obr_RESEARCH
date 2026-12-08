"""2.3 data intelligence: missing row safety, semantic dictionary, derived formulas.
All API tests operate on private temporary SQLite workspaces.
"""
from __future__ import annotations

import importlib
import json
import sys

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from core.missing_cleanup import cleanup_preview, without_positions
from core.safe_formulas import derived_preview
from core.project_storage import ConflictError, ProjectStorage
from core.data_intelligence import DataDictionary
from core.workspace_backup import WorkspaceArchive


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('STOBR_DATA_DIR', str(tmp_path/'workspace'))
    sys.modules.pop('api.server', None)
    module=importlib.import_module('api.server')
    with TestClient(module.app) as c:
        yield c
    sys.modules.pop('api.server', None)


def good(r):
    assert r.status_code in (200,201), r.text
    return r.json()


def data(client, content='patient,first,second,comment\n001,2,4,ok\n002,,5,\n003,3,6,   \n004,4,8,ok\n'):
    pid=good(client.post('/api/projects',json={'name':'Data Intelligence 2.3'}))['id']
    ds=good(client.post(f'/api/projects/{pid}/datasets',files={'file':('measure.csv',content.encode('utf8'),'text/csv')}))
    return pid,ds['id'],f'/api/projects/{pid}/datasets/{ds["id"]}'


def test_missing_any_and_all_with_blank_text():
    df=pd.DataFrame({'a':[2,None,None,2], 'b':['ok',' ','',None]})
    any_=cleanup_preview(df,{'columns':['a','b'],'mode':'any','include_blank':True},dataset_id='d',version=1)
    all_=cleanup_preview(df,{'columns':['a','b'],'mode':'all','include_blank':True},dataset_id='d',version=1)
    only_nan=cleanup_preview(df,{'columns':['a','b'],'mode':'any','include_blank':False},dataset_id='d',version=1)
    assert any_['removed']==3 and any_['remaining']==1
    assert all_['removed']==2 and all_['_positions']==[1,2]
    assert only_nan['_positions']==[1,2,3]
    assert without_positions(df,any_['_positions'])['a'].tolist()==[2.0]
    assert pd.isna(df.iloc[1]['a']) and df.iloc[2]['b']==''  # no mutation


@pytest.mark.parametrize('spec', [
    {'columns':[], 'mode':'any'}, {'columns':['absent'],'mode':'any'},
    {'columns':['a','a'],'mode':'any'}, {'columns':['a'],'mode':'some'},
    {'columns':['a'],'include_blank':'yes'}])
def test_missing_rejects_invalid_specs(spec):
    with pytest.raises(ValueError):
        cleanup_preview(pd.DataFrame({'a':[1,None]}),spec,dataset_id='d',version=1)


def test_preview_apply_and_restore_missing_rows(client):
    pid,did,base=data(client)
    pre=good(client.post(base+'/missing-rows/preview',json={'columns':['first','comment'],'mode':'any','include_blank':True}))
    assert pre['removed']==2 and pre['remaining']==2
    assert [r['row'] for r in pre['sample']]==[2,3]
    assert pre['sample'][1]['missing_columns']==['comment']
    assert pre['sample'][0]['values']['patient']=='002'
    action={**{'columns':['first','comment'],'mode':'any','include_blank':True},'version':1,'token':pre['token'],'confirm':True}
    saved=good(client.post(base+'/missing-rows/apply',json=action))
    assert saved['version']==2 and saved['removed']==2
    table=good(client.get(base+'/table'))
    assert table['total']==2 and [r['patient'] for r in table['rows']]==['001','004']
    assert {x['rows'] for x in good(client.get(base+'/versions'))['versions']}=={2,4}
    assert good(client.post(base+'/restore',json={'target_version':1,'expected_version':2}))['version']==3
    assert good(client.get(base+'/table'))['total']==4


def test_missing_conflicts_confirm_and_no_empty(client):
    pid,did,base=data(client)
    pre=good(client.post(base+'/missing-rows/preview',json={'columns':['first'],'mode':'any','include_blank':True}))
    action={'columns':['first'],'mode':'any','include_blank':True,'version':1,'token':pre['token'],'confirm':True}
    assert client.post(base+'/missing-rows/apply',json={**action,'confirm':False}).status_code==400
    assert client.post(base+'/missing-rows/apply',json={**action,'mode':'all','columns':['comment']}).status_code==409
    assert client.post(base+'/missing-rows/apply',json={**action,'token':'tampered'}).status_code==409
    all_rows=good(client.post(base+'/missing-rows/preview',json={'columns':['patient','first','second','comment'],'mode':'any','include_blank':True}))
    # Not all rows are missing in this sample: change to an all-empty column to exercise guard separately.
    assert all_rows['remaining']==2
    good(client.post(base+'/missing-rows/apply',json=action))
    assert client.post(base+'/missing-rows/apply',json=action).status_code==409
    assert client.post(base+'/missing-rows/preview',json={'columns':['unknown'],'mode':'any'}).status_code==400
    other=good(client.post('/api/projects',json={'name':'second project'}))['id']
    assert client.post(f'/api/projects/{other}/datasets/{did}/missing-rows/preview',json={'columns':['first']}).status_code==404


def test_missing_all_rows_requires_explicit_override(client):
    _,_,base=data(client,'patient,score\n001,\n002,\n')
    pre=good(client.post(base+'/missing-rows/preview',json={'columns':['score'],'mode':'any'}))
    action={'version':1,'columns':['score'],'mode':'any','include_blank':True,'token':pre['token'],'confirm':True}
    assert pre['remaining']==0
    assert client.post(base+'/missing-rows/apply',json=action).status_code==400
    assert good(client.get(base+'/table'))['total']==2


def test_data_dictionary_suggests_identifier_and_persists(client):
    _,_,base=data(client)
    doc=good(client.get(base+'/dictionary'))
    assert doc['revision']==0 and len(doc['profile'])==4
    assert next(c for c in doc['profile'] if c['name']=='patient')['suggested_role']=='identifier'
    entry={'role':'outcome','label':'Первое измерение','unit':'мм','description':'После стабилизации'}
    s=good(client.put(base+'/dictionary',json={'expected_revision':0,'source_version':1,'column':'first','entry':entry}))
    assert s['revision']==1 and s['fields']['first']['unit']=='мм'
    assert client.put(base+'/dictionary',json={'expected_revision':0,'source_version':1,'column':'first','entry':entry}).status_code==409
    assert client.put(base+'/dictionary',json={'expected_revision':1,'source_version':1,'column':'absent','entry':entry}).status_code==400
    assert client.put(base+'/dictionary',json={'expected_revision':1,'source_version':1,'column':'patient','entry':{**entry,'role':'unsafe'}}).status_code==400
    pre=good(client.post(base+'/missing-rows/preview',json={'columns':['first'],'mode':'any'}))
    good(client.post(base+'/missing-rows/apply',json={'columns':['first'],'mode':'any','include_blank':True,'version':1,'token':pre['token'],'confirm':True}))
    restored=good(client.get(base+'/dictionary'))
    assert restored['fields']['first']['unit']=='мм'
    assert restored['version']==2
    assert client.put(base+'/dictionary',json={'expected_revision':1,'source_version':1,'column':'first','entry':entry}).status_code==409


def test_math_formula_and_blocked_python():
    df=pd.DataFrame({'S(o)':[2.0,3.0,4.0],'S(з)':[5.0,7.0,8.0],'x':[1.0,0.0,2.0]})
    a=derived_preview(df,formula='col("S(з)") - col("S(o)")',target='delta',dataset_id='d',version=1)
    assert a['sample'][0]['value']==3 and a['missing_result']==0
    b=derived_preview(df,formula='sqrt(col("S(з)")) / col("x")',target='f',dataset_id='d',version=1)
    assert b['missing_result']==1 and b['sample'][1]['value'] is None
    for unsafe in ['__import__("os").system("whoami")','(1).__class__','[x for x in range(4)]','col("S(o)")[0]',
                   'col("S(o)") ** 9999','open("/etc/passwd")','col("missing")']:
        with pytest.raises(ValueError):
            derived_preview(df,formula=unsafe,target='unsafe',dataset_id='d',version=1)
    assert len(df.columns)==3


def test_formula_numeric_text_is_not_silently_coerced():
    with pytest.raises(ValueError,match='текстовые'):
        derived_preview(pd.DataFrame({'x':['1','bad','2']}),formula='col("x") * 3',target='new',dataset_id='d',version=1)


def test_formula_api_conflicts_and_history(client):
    _,_,base=data(client)
    pre=good(client.post(base+'/derived/preview',json={'formula':'col("second") - col("first")','target':'delta'}))
    assert pre['missing_result']==1 and pre['valid_result']==3
    action={'version':1,'formula':pre['formula'],'target':'delta','token':pre['token'],'confirm':True}
    assert client.post(base+'/derived/apply',json={**action,'formula':'col("second") + col("first")'}).status_code==409
    assert client.post(base+'/derived/apply',json={**action,'confirm':False}).status_code==400
    result=good(client.post(base+'/derived/apply',json=action))
    assert result['version']==2
    table=good(client.get(base+'/table'))
    assert 'delta' in table['columns'] and table['rows'][0]['delta']==2
    assert table['rows'][1]['delta'] is None
    assert client.post(base+'/derived/apply',json=action).status_code==409
    assert client.post(base+'/derived/preview',json={'formula':'col("first")','target':'delta'}).status_code==400
    assert client.post(base+'/derived/preview',json={'formula':'__import__("os")','target':'bad'}).status_code==400


def test_dictionary_in_full_sqlite_backup(tmp_path):
    source=ProjectStorage(tmp_path/'source')
    pid=source.create_project('Пример')['id']
    frame=pd.DataFrame({'subject':['001','002'], 'value':[10.0,20.0]})
    ds=source.add_dataset(pid,'data.csv',frame.to_csv(index=False).encode(),frame)['id']
    dictionary=DataDictionary(source)
    dictionary.update(pid,ds,{'expected_revision':0,'source_version':1,'column':'value',
                              'entry':{'role':'outcome','unit':'мм','label':'Измерение','description':''}})
    from core.workspace_backup import WorkspaceArchive
    api=WorkspaceArchive(source)
    # Archive construction accepts project storage and creates an auditable ZIP.
    archive=tmp_path/'project.zip'
    api.create(archive)
    dest=tmp_path/'restored'
    WorkspaceArchive.restore(archive,dest)
    restored=DataDictionary(ProjectStorage(dest)).get(pid,ds)
    assert restored['fields']['value']['unit']=='мм' and restored['revision']==1


def test_dictionary_history_is_immutable_and_health_checks(tmp_path):
    from core.workspace_health import WorkspaceDoctor
    storage=ProjectStorage(tmp_path/'db')
    pid=storage.create_project('Словарь')['id']
    frame=pd.DataFrame({'subject':['001','002'],'balance':[1.0,2.0]})
    did=storage.add_dataset(pid,'measure.csv',frame.to_csv(index=False).encode(),frame)['id']
    d=DataDictionary(storage)
    for rev,unit in [(0,'мм'),(1,'мм²')]:
        d.update(pid,did,{'expected_revision':rev,'source_version':1,'column':'balance',
                          'entry':{'role':'outcome','unit':unit,'label':'Площадь','description':''}})
    history=d.history(pid,did)
    assert [h['revision'] for h in history]==[2,1]
    assert history[0]['fields']['balance']['unit']=='мм²'
    assert history[1]['fields']['balance']['unit']=='мм'
    assert WorkspaceDoctor(storage).check(deep=True)['ok']
    with storage._conn() as db:
        db.execute("UPDATE data_dictionary_revisions SET fields_json='{}' WHERE dataset_id=? AND revision=1",(did,))
    # Missing intermediate content is not integrity-checked by checksum (future goal),
    # but the latest revision must match the current materialized dictionary.
    with storage._conn() as db:
        db.execute("UPDATE data_dictionary_revisions SET fields_json='{}' WHERE dataset_id=? AND revision=2",(did,))
    diagnostics=WorkspaceDoctor(storage).check(deep=False)
    assert not diagnostics['ok']
    assert any(i['code']=='broken_dictionary_history' for i in diagnostics['issues'])


def test_id_values_not_averaged_in_semantic_profile(client):
    _,_,base=data(client)
    item=next(x for x in good(client.get(base+'/dictionary'))['profile'] if x['name']=='patient')
    assert item['suggested_role']=='identifier' and item['mean'] is None


def test_dictionary_history_endpoint_and_export(client):
    _,_,base=data(client)
    p={'expected_revision':0,'source_version':1,'column':'x','entry':{'role':'outcome','label':'Х','unit':'мм','description':''}}
    # Column x isn't present, so the action must reject it.
    assert client.put(base+'/dictionary',json=p).status_code==400
    p['column']='first'
    good(client.put(base+'/dictionary',json=p))
    history=good(client.get(base+'/dictionary/history'))['revisions']
    assert len(history)==1 and history[0]['revision']==1
    assert history[0]['fields']['first']['unit']=='мм'
