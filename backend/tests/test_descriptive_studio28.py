"""Descriptive Studio 2.8: multidimensional groups, aggregate plots, portable exports."""
from __future__ import annotations
import base64
from io import BytesIO
import importlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats
from fastapi.testclient import TestClient
from docx import Document

from core.descriptive_studio import describe_frame,DescriptiveStudio
from core.descriptive_reports import encoded_report
from core.project_storage import ProjectStorage


def sample():
    return pd.DataFrame({'participant_id':['P001','P002','P003','P004','P005','P006','P007','P008'],
      'region':['A','A','B','B','A','B',None,'A'],
      'period':['before','after','before','after','before','after','before','after'],
      'score':[9.,11.,13.,17.,18.,21.,25.,29.],
      'category':['x','y','x','y','x','y','x','x']})


def test_multilevel_cross_grouping_preserves_rows():
    frame=sample();before=frame.copy(deep=True)
    result=describe_frame(frame,{'columns':['score','category'],'group_by':['region','period']},source_version=3)
    assert len(result['groups'])==4
    assert result['group_columns']==['region','period']
    assert result['groups'][0]['levels']=={'region':'A','period':'before'}
    assert sum(g['rows'] for g in result['groups'])==7
    assert '1 строк' in ' '.join(result['warnings'])
    for g in result['groups']:
        v=next(z for z in g['variables'] if z['column']=='category')
        assert sum(z['n'] for z in v['frequencies'])==v['n']
    pd.testing.assert_frame_equal(frame,before)


def test_single_group_backward_compatibility():
    result=describe_frame(sample(),{'columns':['score'],'group_by':'region'})
    assert {g['group'] for g in result['groups']}=={'A','B'}


def test_invalid_multiple_groups_and_limits():
    with pytest.raises(ValueError):describe_frame(sample(),{'columns':['score'],'group_by':['region','period','category','score']})
    with pytest.raises(ValueError):describe_frame(sample(),{'columns':['score'],'group_by':['region','region']})
    with pytest.raises(ValueError):describe_frame(sample(),{'columns':['score'],'group_by':['region','not_real']})
    big=pd.DataFrame({'a':[f'A{i//6}' for i in range(60)],'b':[f'B{i%6}' for i in range(60)],'y':list(range(60))})
    with pytest.raises(ValueError,match='сочетаний групп'):
        describe_frame(big,{'columns':['y'],'group_by':['a','b']})


def test_box_statistics_match_tukey_reference():
    frame=pd.DataFrame({'score':[1.,2.,3.,4.,5.,6.,7.,9.,99.]})
    r=describe_frame(frame,{'columns':['score']})['variables'][0]['result']
    arr=frame.score.to_numpy();q1,q3=np.percentile(arr,[25,75]);iqr=q3-q1
    b=r['box'];inside=arr[(arr>=q1-1.5*iqr)&(arr<=q3+1.5*iqr)]
    assert b['q1']==pytest.approx(q1) and b['q3']==pytest.approx(q3)
    assert b['whisker_low']==pytest.approx(inside.min())
    assert b['whisker_high']==pytest.approx(inside.max())
    assert b['outlier_count']==1
    assert len(r['density'])==51
    assert all(d['density']>=0 for d in r['density'])
    assert 'values' not in r and 'raw' not in r


def test_constant_and_short_distribution_is_empty():
    const=describe_frame(pd.DataFrame({'v':[3,3,3]}),{'columns':['v']})['variables'][0]['result']
    assert const['box']['outlier_count']==0 and const['density']==[]
    tiny=describe_frame(pd.DataFrame({'v':[3,5]}),{'columns':['v']})['variables'][0]['result']
    assert tiny['box']['n']==2 and tiny['density']==[]


def test_pdf_and_docx_exports_readable_and_informative(tmp_path):
    r=describe_frame(sample(),{'columns':['score','category'],'group_by':['region','period']},source_version=2)
    d=encoded_report(r,'docx','QA example');p=encoded_report(r,'pdf','QA example')
    doc=Document(BytesIO(base64.b64decode(d['data_base64'])))
    body=' '.join(para.text for para in doc.paragraphs)
    assert 'Описательная статистика' in body and 'QA example' in body
    assert 'Регион' not in body or 'region' in body
    assert len(doc.tables)>=4
    import fitz
    pdf=fitz.open(stream=base64.b64decode(p['data_base64']),filetype='pdf')
    text=' '.join(page.get_text() for page in pdf)
    assert 'Описательная статистика' in text and 'QA example' in text
    assert 'Групповые результаты' in text
    assert p['bytes']>4000
    with pytest.raises(ValueError):encoded_report(r,'txt','QA')


@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('STOBR_DATA_DIR',str(tmp_path/'workspace'))
    sys.modules.pop('api.server',None)
    module=importlib.import_module('api.server')
    with TestClient(module.app) as c:yield c
    sys.modules.pop('api.server',None)


def test_api_report_recalculates_and_pins_source(client):
    p=client.post('/api/projects',json={'name':'QA Export'}).json()['id']
    csv=sample().to_csv(index=False).encode()
    did=client.post(f'/api/projects/{p}/datasets',files={'file':('example.csv',csv,'text/csv')}).json()['id']
    base=f'/api/projects/{p}/datasets/{did}/descriptive'
    spec={'expected_version':1,'columns':['score','category'],'group_by':['region','period']}
    assert client.post(base+'/preview',json=spec).status_code==200
    for kind in ('docx','pdf'):
        r=client.post(base+'/export',json={'format':kind,'spec':spec})
        assert r.status_code==200,r.text[:150]
        assert r.json()['filename'].endswith('.'+kind)
    assert client.post(base+'/export',json={'format':'pdf','spec':{**spec,'expected_version':99}}).status_code==409
    assert client.post(base+'/export',json={'format':'html','spec':spec}).status_code==400
    assert client.post(base+'/export',json={'format':'docx','spec':{**spec,'columns':['absent']}}).status_code==400


def test_preset_multigroup_storage(tmp_path):
    store=ProjectStorage(tmp_path/'db');pid=store.create_project('QA')['id']
    f=sample();did=store.add_dataset(pid,'qa.csv',f.to_csv(index=False).encode(),f)['id']
    studio=DescriptiveStudio(store)
    spec={'columns':['score'],'group_by':['region','period'],'expected_version':1}
    p=studio.save_preset(pid,did,{'name':'Two factors','spec':spec})
    loaded=studio.presets(pid,did)[0]
    assert loaded['spec']['group_by']==['region','period']
    assert len(studio.preview(pid,did,{**loaded['spec'],'expected_version':1})['groups'])==4
