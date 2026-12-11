"""Workflow Studio 2.5: domain-neutral nodes, provenance, scientific scope."""
from __future__ import annotations
import importlib
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from scipy import stats

from core.project_storage import ProjectStorage
from core.research_core import ResearchCore
from core.workflow_studio import WorkflowStudio, _normalize
from core.workspace_backup import WorkspaceArchive


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('STOBR_DATA_DIR',str(tmp_path/'projects'))
    sys.modules.pop('api.server',None)
    app=importlib.import_module('api.server').app
    with TestClient(app) as c:yield c
    sys.modules.pop('api.server',None)


def ok(r):
    assert r.status_code in (200,201),r.text
    return r.json()


def setup(client, file, raw):
    pid=ok(client.post('/api/projects',json={'name':'Универсальное исследование'}))['id']
    did=ok(client.post(f'/api/projects/{pid}/datasets',files={'file':(file,raw.encode('utf-8'),'text/csv')}))['id']
    return pid,did


def specs(did,extras):
    return {'name':'Workflow 2.5 — общая аналитика', 'nodes':[
        {'id':'source','kind':'source','inputs':[],'config':{'dataset_id':did,'version':1}},
        *extras]}


def node(ident,kind,inputs=['source'],**config):return {'id':ident,'kind':kind,'inputs':inputs,'config':config}


def test_education_correlations_vs_scipy(client):
    raw='student,group,math,reading\n'+''.join(f'{i:03d},{"A" if i<=12 else "B"},{50+i*2},{45+i*3+(i%3)*2}\n' for i in range(1,25))
    pid,did=setup(client,'education.csv',raw)
    spec=specs(did,[node('pearson','correlation',x='math',y='reading',subject='student',method='pearson'),
                    node('spearman','correlation',x='math',y='reading',subject='student',method='spearman'),
                    node('plot','chart',chart_type='histogram',column='math',bins=8)])
    out=ok(client.post(f'/api/projects/{pid}/workflows/preview',json={'spec':spec}))
    frame=pd.read_csv(__import__('io').StringIO(raw))
    for method in ('pearson','spearman'):
        result=next(n for n in out['nodes'] if n['node_id']==method)['statistics']
        expectation=getattr(stats,method+'r')(frame['math'],frame['reading'])
        assert result['coefficient']==pytest.approx(expectation.statistic,rel=1e-12)
        if method == 'pearson':
            assert result['p_value']==pytest.approx(expectation.pvalue,rel=1e-10)
        else:
            # Independent rank permutation loop, using the recorded algorithm seed.
            assert result['p_method']=='monte_carlo_permutation'
            a=stats.rankdata(frame['math']); a-=a.mean()
            b=stats.rankdata(frame['reading']); b-=b.mean()
            rng=np.random.default_rng(result['seed'])
            threshold=abs(a@b)
            count=sum(abs(a@rng.permutation(b))>=threshold for _ in range(result['permutations']))
            assert result['p_value']==pytest.approx((count+1)/(result['permutations']+1))
    assert len(next(n for n in out['nodes'] if n['node_id']=='plot')['chart']['items'])==8
    assert next(n for n in out['nodes'] if n['node_id']=='pearson')['contract']['rows']==24
    wf=ok(client.post(f'/api/projects/{pid}/workflows',json={'spec':spec}))
    run=ok(client.post(f'/api/projects/{pid}/workflows/{wf["id"]}/runs',json={'expected_revision':1}))
    assert 'previews' not in ok(client.get(f'/api/projects/{pid}/workflows/{wf["id"]}/runs'))['runs'][0]
    assert not any('student' in str(x) for x in [a.get('statistics') for a in run['nodes']])


def test_sales_group_chart_and_derived_data(client):
    raw='order_id,region,revenue,cost\n'+''.join(f'S{i:03d},{"North" if i<=12 else "South"},{100+i*11},{30+i*4}\n' for i in range(1,25))
    pid,did=setup(client,'sales.csv',raw)
    spec=specs(did,[node('margin','derive',target='profit',formula='col("revenue") - col("cost")'),
                    node('means','chart',['margin'],chart_type='group_mean',column='profit',group='region'),
                    node('summary','describe',['margin'],columns=['profit'])])
    out=ok(client.post(f'/api/projects/{pid}/workflows/preview',json={'spec':spec}))
    c=next(n for n in out['nodes'] if n['node_id']=='means')['chart']
    assert c['chart_type']=='group_mean' and len(c['items'])==2
    assert c['items'][0]['n']==12
    assert next(n for n in out['nodes'] if n['node_id']=='summary')['statistics'][0]['mean']==pytest.approx(np.mean([70+7*i for i in range(1,25)]))
    assert client.post(f'/api/projects/{pid}/workflows/preview',json={'spec':specs(did,[node('bad','correlation',x='order_id',y='revenue')])}).status_code==400


def test_environment_paired_condition_keys(client):
    raw='station,period,pm25,temp\n'+''.join(f'Q{i:02d},{period},{16+i+(6+i%3 if period=="after" else 0)},{17+i/3:.2f}\n' for i in range(1,13) for period in ('before','after'))
    pid,did=setup(client,'environment.csv',raw)
    spec=specs(did,[node('paired','paired',outcome='pm25',condition='period',level_a='before',level_b='after',subject='station',alpha=0.05)])
    out=ok(client.post(f'/api/projects/{pid}/workflows/preview',json={'spec':spec}))
    result=out['nodes'][1]['statistics']
    assert result['result']['difference_b_minus_a']==pytest.approx(7)
    assert result['assessment']['n_pairs']==12 if 'assessment' in result else True
    raw += 'Q01,after,99,20\n'
    pid2,did2=setup(client,'bad_repeat.csv',raw)
    blocked=client.post(f'/api/projects/{pid2}/workflows/preview',json={'spec':specs(did2,[node('paired','paired',outcome='pm25',condition='period',level_a='before',level_b='after',subject='station',alpha=0.05)])})
    assert blocked.status_code==400 and 'Повтор' in blocked.text


def test_statistical_nodes_are_terminal():
    source=node('data','source',[],dataset_id='irrelevant',version=1)
    chart=node('hist','chart',['data'],chart_type='histogram',column='value',bins=10)
    transform=node('filter','filter',['hist'],column='value',operator='gt',value=2)
    with pytest.raises(ValueError,match='конечный'):_normalize({'name':'bad','nodes':[source,chart,transform]})
    for kind in ('welch','paired','correlation','describe'):
        with pytest.raises(ValueError,match='конечный'):_normalize({'name':'bad','nodes':[source,node('stats',kind,['data']),node('next','filter',['stats'])]})


def test_insufficient_numeric_and_privacy_guards(client):
    raw='pid,segment,score,noise\n001,A,10,x\n002,A,12,y\n003,B,14,z\n004,B,15,q\n'
    pid,did=setup(client,'guards.csv',raw)
    base=f'/api/projects/{pid}/workflows/preview'
    for node_config in [node('a','correlation',x='pid',y='score'),node('a','correlation',x='score',y='noise'),
                        node('a','chart',chart_type='histogram',column='noise',bins=10),
                        node('a','chart',chart_type='histogram',column='score',bins=100)]:
        assert client.post(base,json={'spec':specs(did,[node_config])}).status_code==400
    # Do not silently handle repeated subjects as independent observations.
    bad='pid,score,noise\n001,10,5\n001,11,6\n002,12,7\n003,14,9\n'
    p2,d2=setup(client,'dupes.csv',bad)
    assert client.post(f'/api/projects/{p2}/workflows/preview',json={'spec':specs(d2,[node('a','correlation',x='score',y='noise',subject='pid')])}).status_code==400


def test_research_link_and_historical_manifests(client):
    pid,did=setup(client,'universal.csv','id,score\n001,10\n002,12\n003,14\n004,16\n')
    base=f'/api/projects/{pid}'
    program=ok(client.post(base+'/research',json={'name':'Наука без предметной специализации','question':'Связаны ли измерения?',
                                               'objective':'Проверить дизайн','design':'observational','protocol':{}}))['program']
    rid=program['id']
    hyp=ok(client.post(base+f'/research/{rid}/hypotheses',json={'code':'H1','statement':'Показатель подвержен изменению'}))
    wf=ok(client.post(base+'/workflows',json={'spec':specs(did,[node('summ','describe',columns=['score'])])}))
    wid=wf['id']
    link=ok(client.post(base+f'/workflows/{wid}/research-link',json={'program_id':rid,'hypothesis_id':hyp['id']}))
    assert not link['stale']
    assert ok(client.get(base+f'/research/{rid}'))['workflows'][0]['hypothesis_id']==hyp['id']
    frozen=ok(client.post(base+f'/research/{rid}/manifests',json={'title':'План до изменения'}))
    assert not frozen['stale']
    updated=ok(client.put(base+f'/workflows/{wid}',json={'expected_revision':1,'spec':specs(did,[node('summ','describe',columns=['score'])])}))
    assert updated['revision']==2 and updated['research_link']['stale']
    detail=ok(client.get(base+f'/research/{rid}'))
    assert detail['manifests'][0]['stale'] and detail['workflows'][0]['stale']
    assert client.post(base+f'/research/{rid}/manifests',json={'title':'Нельзя'}).status_code==409
    assert client.post(base+f'/workflows/{wid}/research-link',json={'program_id':'00000000-0000-0000-0000-000000000000'}).status_code==404
    linked=ok(client.post(base+f'/workflows/{wid}/research-link',json={'program_id':rid,'hypothesis_id':hyp['id']}))
    assert not linked['stale']
    assert not ok(client.post(base+f'/research/{rid}/manifests',json={'title':'Новый план'}))['stale']


def test_research_scope_isolation_and_doctor(client):
    pid,did=setup(client,'x.csv','row,value\n1,10\n2,12\n3,14\n4,16\n')
    other=ok(client.post('/api/projects',json={'name':'другой проект'}))['id']
    program=ok(client.post(f'/api/projects/{other}/research',json={'name':'Иной','question':'Отдельно?', 'design':'observational'}))['program']
    wf=ok(client.post(f'/api/projects/{pid}/workflows',json={'spec':specs(did,[node('chart','chart',chart_type='histogram',column='value',bins=3)])}))
    assert client.post(f'/api/projects/{pid}/workflows/{wf["id"]}/research-link',json={'program_id':program['id']}).status_code==404
    # existing workspace doctor should still find no errors on standalone projects
    from api.server import storage
    from core.workspace_health import WorkspaceDoctor
    report=WorkspaceDoctor(storage).check(deep=False)
    assert isinstance(report,dict) and not any(x['severity']=='error' for x in report['issues'])
