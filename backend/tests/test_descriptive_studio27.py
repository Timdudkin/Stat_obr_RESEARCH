"""Descriptive Statistics Studio 2.7: numerical reference & REST regression."""
from __future__ import annotations

import importlib
import sys
import numpy as np
import pandas as pd
import pytest
from scipy import stats
from fastapi.testclient import TestClient

from core.descriptive_studio import describe_frame, DescriptiveStudio
from core.project_storage import ProjectStorage, ConflictError
from core.workspace_backup import WorkspaceArchive


def example():
    return pd.DataFrame({'subject':['001','002','003','004','005','006'],
                         'score':[1.,2.,3.,4.,5.,np.nan],
                         'temperature':[9.,10.,11.,12.,13.,14.],
                         'region':['North','South','South','North','South',None],
                         'complete':['yes','no','yes','yes','no','']})


def test_all_columns_auto_except_identifier():
    result=describe_frame(example(),{})
    names=result['selected']
    assert 'subject' not in names
    assert set(names)=={'score','temperature','region','complete'}
    assert result['rows']==6
    assert result['variables'][0]['result']['n']==5
    assert result['variables'][0]['result']['missing']==1


def test_complete_statistics_agree_with_numpy_scipy():
    row=describe_frame(example(),{'columns':['score']})['variables'][0]['result']
    v=np.arange(1.,6.)
    m=row['metrics']
    assert m['mean']==pytest.approx(np.mean(v))
    assert m['variance']==pytest.approx(np.var(v,ddof=1))
    assert m['sd']==pytest.approx(np.std(v,ddof=1))
    assert m['median']==3
    assert m['min']==1 and m['max']==5 and m['range']==4
    assert m['q1']==2 and m['q3']==4 and m['iqr']==2
    assert m['se']==pytest.approx(stats.sem(v))
    assert m['ci95_low']==pytest.approx(3-stats.t.ppf(.975,4)*stats.sem(v))
    assert m['ci95_high']==pytest.approx(3+stats.t.ppf(.975,4)*stats.sem(v))
    assert m['skewness']==pytest.approx(0)
    assert m['kurtosis']==pytest.approx(stats.kurtosis(v,fisher=True,bias=False))
    assert m['mode'] is None  # all values occur only once
    assert row['normality']['statistic']==pytest.approx(stats.shapiro(v).statistic)
    assert sum(b['n'] for b in row['distribution'])==5
    assert row['distribution'][-1]['cumulative_n']==5
    assert row['distribution'][-1]['cumulative_percent']==pytest.approx(100)


def test_category_frequency_percent_and_blank():
    r=describe_frame(example(),{'columns':['region','complete']})
    north=r['variables'][0]['result']
    assert north['n']==5 and north['missing']==1
    south=next(x for x in north['frequencies'] if x['category']=='South')
    assert south['n']==3 and south['percent']==pytest.approx(50)
    assert south['valid_percent']==pytest.approx(60)
    complete=r['variables'][1]['result']
    assert complete['missing']==1
    assert sum(x['n'] for x in complete['frequencies'])==5


def test_binary_numeric_is_category_unless_overridden():
    df=pd.DataFrame({'flag':[0,1,0,1,0],'income':[10,20,30,40,50]})
    r=describe_frame(df,{})
    assert r['variables'][0]['kind']=='categorical'
    r=describe_frame(df,{'columns':['flag'],'types':{'flag':'numeric'}})
    assert r['variables'][0]['kind']=='numeric'
    assert r['variables'][0]['result']['metrics']['mean']==pytest.approx(.4)


def test_constant_one_row_empty_numeric_gracefully():
    df=pd.DataFrame({'constant':[9,9,9,9], 'single':[None,2,None,None], 'no_numeric':['bad']*4})
    r=describe_frame(df,{'columns':['constant','single','no_numeric'],'types':{'no_numeric':'numeric'}})
    assert r['variables'][0]['result']['normality']['p_value'] is None
    assert r['variables'][0]['result']['metrics']['sd']==0
    assert r['variables'][0]['result']['metrics']['skewness'] is None
    assert len(r['variables'][0]['result']['distribution'])==1
    assert r['variables'][1]['result']['metrics']['sd'] is None
    assert r['variables'][2]['result']['n']==0
    assert r['variables'][2]['result']['invalid_numeric']==4


def test_manual_bins_and_grouping_on_categorical_factor():
    r=describe_frame(example(),{'columns':['score','region'],'group_by':'region','bins':5})
    assert len(r['variables'][0]['result']['distribution'])==5
    assert {x['group'] for x in r['groups']}=={'North','South'}
    assert sum(x['rows'] for x in r['groups'])==5
    north=next(x for x in r['groups'] if x['group']=='North')
    s=next(x for x in north['variables'] if x['column']=='score')
    assert s['metrics']['mean']==2.5
    assert r['warnings'] and 'групп' in r['warnings'][0]
    assert not any('p_value' in x for x in r['groups'])


def test_ordered_categories_cumulative():
    d=pd.DataFrame({'rank':['high','low','medium','low','high']})
    r=describe_frame(d,{'columns':['rank'],'orders':{'rank':['low','medium','high']}})
    a=r['variables'][0]['result']['frequencies']
    assert [x['category'] for x in a]==['low','medium','high']
    assert [x['cumulative_n'] for x in a]==[2,3,5]
    assert a[-1]['cumulative_percent']==100


def test_grouping_rejects_too_many_levels():
    d=pd.DataFrame({'factor':list(range(20)),'amount':list(range(20))})
    with pytest.raises(ValueError,match='Слишком много групп'):
        describe_frame(d,{'columns':['amount'],'group_by':'factor'})


@pytest.mark.parametrize('bad',[{'columns':[]},{'columns':['absent']},{'columns':['score','score']},
                                {'columns':['score'],'bins':0},{'columns':['score'],'bins':50},
                                {'columns':['score'],'types':{'score':'executable'}},
                                {'columns':['score'],'normality':'yes'},
                                {'columns':['score'],'group_by':'nonexistent'}])
def test_spec_rejects_bad_inputs(bad):
    with pytest.raises(ValueError):describe_frame(example(),bad)


def test_no_mutation():
    original=example()
    before=original.copy(deep=True)
    describe_frame(original,{'columns':['score','region'],'group_by':'region'})
    pd.testing.assert_frame_equal(original,before)


def test_many_categories_truncated_and_warned():
    df=pd.DataFrame({'category':[f'c{i:03d}' for i in range(120)]})
    x=describe_frame(df,{'columns':['category']})['variables'][0]['result']
    assert x['categories_count']==120 and len(x['frequencies'])==80 and x['warnings']


def test_stored_presets_and_cross_project_isolation(tmp_path):
    storage=ProjectStorage(tmp_path/'db')
    p=storage.create_project('Project A')['id'];q=storage.create_project('Project B')['id']
    df=example();did=storage.add_dataset(p,'test.csv',df.to_csv(index=False).encode(),df)['id']
    service=DescriptiveStudio(storage)
    meta=service.metadata(p,did)
    assert meta['version']==1 and meta['rows']==6
    spec={'expected_version':1,'columns':['score','region'],'group_by':'region'}
    saved=service.save_preset(p,did,{'name':'Selected indicators','spec':spec})
    assert service.presets(p,did)[0]['id']==saved['id']
    assert len(service.preview(p,did,spec)['variables'])==2
    with pytest.raises(KeyError):service.presets(q,did)
    with pytest.raises(KeyError):service.delete_preset(q,did,saved['id'])
    service.delete_preset(p,did,saved['id'])
    assert not service.presets(p,did)


def test_stale_version_is_rejected(tmp_path):
    storage=ProjectStorage(tmp_path/'db');p=storage.create_project('P')['id']
    d=example();did=storage.add_dataset(p,'d.csv',d.to_csv(index=False).encode(),d)['id']
    manager=DescriptiveStudio(storage)
    with pytest.raises(ConflictError):manager.preview(p,did,{'expected_version':2,'columns':['score']})
    with pytest.raises(ValueError):manager.save_preset(p,did,{'name':'','spec':{'expected_version':1,'columns':['score']}})


@pytest.fixture
def api_client(tmp_path,monkeypatch):
    monkeypatch.setenv('STOBR_DATA_DIR',str(tmp_path/'workspace'))
    sys.modules.pop('api.server',None)
    module=importlib.import_module('api.server')
    with TestClient(module.app) as client:yield client
    sys.modules.pop('api.server',None)


def test_api_preview_and_presets_and_invalid_request(api_client):
    client=api_client
    p=client.post('/api/projects',json={'name':'QA project'}).json()['id']
    csv='subject,score,group\n001,3,A\n002,4,A\n003,6,B\n004,9,B\n005,,B\n'
    data=client.post(f'/api/projects/{p}/datasets',files={'file':('sample.csv',csv.encode(),'text/csv')}).json()
    base=f'/api/projects/{p}/datasets/{data["id"]}/descriptive'
    meta=client.get(base+'/metadata').json()
    assert meta['rows']==5 and meta['version']==1
    assert next(c for c in meta['columns'] if c['name']=='subject')['kind']=='identifier'
    selected=['score','group']
    r=client.post(base+'/preview',json={'expected_version':1,'columns':selected,'group_by':'group'})
    assert r.status_code==200,r.text
    assert len(r.json()['groups'])==2
    assert client.post(base+'/preview',json={'expected_version':9,'columns':selected}).status_code==409
    bad=client.post(base+'/preview',json={'expected_version':1,'columns':['bad']})
    assert bad.status_code==400
    saved=client.post(base+'/presets',json={'name':'Key metrics','spec':{'expected_version':1,'columns':selected}})
    assert saved.status_code==201,saved.text
    assert len(client.get(base+'/presets').json()['presets'])==1
    assert client.delete(base+'/presets/'+saved.json()['id']).status_code==200
    assert client.get(base+'/presets').json()['presets']==[]


def test_large_n_uses_dagostino_not_shapiro():
    rng=np.random.default_rng(27)
    x=rng.normal(size=5200)
    result=describe_frame(pd.DataFrame({'x':x}),{'columns':['x']})['variables'][0]['result']
    assert result['normality']['method']=='Д’Агостино — Пирсона'
    assert result['normality']['statistic']==pytest.approx(stats.normaltest(x).statistic)

def test_numeric_text_and_invalid_values_are_not_silent():
    df=pd.DataFrame({'text':['1','2','oops','5','']})
    result=describe_frame(df,{'columns':['text'],'types':{'text':'numeric'}})['variables'][0]['result']
    assert result['n']==3 and result['missing']==2 and result['invalid_numeric']==1
    assert any('не преобразованы' in w for w in result['warnings'])


def test_preset_survives_workspace_backup_restore(tmp_path):
    source=ProjectStorage(tmp_path/'source')
    pid=source.create_project('Project with indicators')['id']
    df=example();did=source.add_dataset(pid,'values.csv',df.to_csv(index=False).encode(),df)['id']
    studio=DescriptiveStudio(source)
    studio.save_preset(pid,did,{'name':'My selected measures',
                               'spec':{'expected_version':1,'columns':['score','temperature'],
                                       'group_by':'region','normality':False}})
    zip_path=tmp_path/'workspace.zip'
    WorkspaceArchive(source).create(zip_path)
    dest=tmp_path/'restored'
    WorkspaceArchive.restore(zip_path,dest)
    another=DescriptiveStudio(ProjectStorage(dest))
    saved=another.presets(pid,did)
    assert len(saved)==1 and saved[0]['spec']['columns']==['score','temperature']
    assert not another.preview(pid,did,{'expected_version':1,'columns':saved[0]['spec']['columns']})['groups']


def test_numeric_student_ids_are_never_averaged_automatically():
    frame=pd.DataFrame({'student':[1,2,3,4], 'score':[60,71,85,90]})
    r=describe_frame(frame,{})
    assert r['selected']==['score']
    r2=describe_frame(frame,{'columns':['student']})
    assert r2['variables'][0]['kind']=='categorical'
