"""Statistical Design Engine 2.2: numerical correctness, study isolation and provenance."""
import importlib
import json
import sys

import numpy as np
import pandas as pd
import pytest
from scipy import stats
from fastapi.testclient import TestClient

from core.project_storage import ProjectStorage, ConflictError
from core.research_core import ResearchCore
from core.statistical_design import StatisticalDesignEngine, normalize_spec, evaluate_design, compute_result
from core.workspace_backup import WorkspaceArchive


def dataset_independent():
    return pd.DataFrame({'patient':[f'{i:03d}' for i in range(1,13)],
                         'condition':['A']*6+['B']*6,
                         'balance':[12,14,13,15,10,16, 17,18,19,15,22,21]})


def dataset_paired():
    return pd.DataFrame([{'patient':f'{i:03d}', 'condition':c,
                          'balance':float(10+i+((i%3)-1)*(1 if c=='A' else 1.9)+(0 if c=='A' else 2))}
                         for i in range(1,9) for c in ('A','B')])


@pytest.fixture
def context(tmp_path):
    s=ProjectStorage(tmp_path/'db')
    p=s.create_project('Эффект постановки стоп')['id']
    other=s.create_project('Другая лаборатория')['id']
    rc=ResearchCore(s)
    r=rc.create(p,{'name':'Постуральный баланс','question':'Есть ли различия между условиями?'})['program']['id']
    h=rc.add_hypothesis(p,r,{'code':'H1','statement':'Различаются средние'})['id']
    df=dataset_independent()
    ds=s.add_dataset(p,'sample.csv',df.to_csv(index=False).encode(),df)['id']
    engine=StatisticalDesignEngine(s)
    return s,p,other,r,h,ds,engine


def spec(ds,h=None,design='independent',version=1):
    return {'dataset_id':ds,'dataset_version':version,'title':'Основное сравнение',
            'outcome':'balance','condition':'condition','subject':'patient',
            'level_a':'A','level_b':'B','alpha':0.05,'design':design,'hypothesis_id':h,
            'rationale':'Проверяем разницу средних, а не причинное действие'}


def test_welch_matches_scipy_and_mean_ci(context):
    s,p,o,r,h,d,e=context
    evaluation=e.preview(p,r,spec(d,h))['assessment']
    assert evaluation['status']=='ready' and evaluation['n_a']==6 and evaluation['n_b']==6
    plan=e.create(p,r,spec(d,h))
    run=e.run(p,r,plan['id'],1)
    expected=stats.ttest_ind(dataset_independent().balance.iloc[6:],dataset_independent().balance.iloc[:6],equal_var=False)
    actual=run['result']['result']
    assert actual['p_value']==pytest.approx(expected.pvalue)
    assert actual['difference_b_minus_a']==pytest.approx(5.3333333333)
    assert actual['ci_low'] < actual['difference_b_minus_a'] < actual['ci_high']
    assert actual['effect_size_name'].startswith('Hedges')
    assert not run['stale']
    assert len(e.runs(p,r,plan['id']))==1


def test_paired_aligns_by_patient_not_row_position():
    df=dataset_paired().sample(frac=1,random_state=7).reset_index(drop=True)
    keys={'patient':'patient','condition':'condition','balance':'balance'}
    from uuid import uuid4
    s=spec(str(uuid4()),design='paired')
    a=evaluate_design(df,s)[0]
    assert a['status']=='ready' and a['n_pairs']==8
    result=compute_result(df,s)['result']
    wide=df.pivot(index='patient',columns='condition',values='balance')
    expected=stats.ttest_rel(wide['B'],wide['A'])
    assert result['p_value']==pytest.approx(expected.pvalue)
    assert result['difference_b_minus_a']==pytest.approx(float((wide['B']-wide['A']).mean()))


def test_paired_rejects_duplicate_and_missing_keys():
    from uuid import uuid4
    s=spec(str(uuid4()),design='paired')
    df=dataset_paired()
    duplicates=pd.concat([df,df.iloc[[0]]],ignore_index=True)
    diag,_=evaluate_design(duplicates,s)
    assert diag['status']=='blocked' and any('Повторные' in x for x in diag['problems'])
    bad=df.copy();bad.loc[0,'patient']=None
    diag,_=evaluate_design(bad,s)
    assert diag['status']=='blocked' and any('ID пациента' in x for x in diag['problems'])
    incomplete=df[df['patient']!='001'].copy()
    incomplete=pd.concat([incomplete,df.iloc[[0]]],ignore_index=True)
    diag,_=evaluate_design(incomplete,s)
    assert diag['status']=='ready' and diag['n_pairs']==7 and diag['n_unpaired_subjects']==1


def test_independent_rejects_pseudoreplication_and_ids_as_outcome():
    from uuid import uuid4
    s=spec(str(uuid4()))
    df=dataset_independent()
    wrong=pd.concat([df,df.iloc[[0]]],ignore_index=True)
    result,_=evaluate_design(wrong,s)
    assert result['status']=='blocked' and any('несколько' in p for p in result['problems'])
    with pytest.raises(ValueError,match='идентификатор'):
        evaluate_design(df,{**s,'outcome':'patient','subject':''})


def test_invalid_methods_parameters_and_references(context):
    s,p,other,r,h,d,e=context
    for field,value in [('design','random'),('alpha',1.0),('level_b','A'),('dataset_version',True)]:
        with pytest.raises(ValueError):normalize_spec({**spec(d),field:value})
    with pytest.raises(ValueError,match='Роли'):
        normalize_spec({**spec(d),'outcome':'patient'})
    with pytest.raises(KeyError):e.create(other,r,spec(d))
    wrong=s.add_dataset(other,'other.csv',b'c\n1\n',pd.DataFrame({'c':[1]}))['id']
    with pytest.raises(KeyError):e.create(p,r,spec(wrong))
    alien=ResearchCore(s).create(other,{'name':'Чужое','question':'?'})['program']['id']
    alien_h=ResearchCore(s).add_hypothesis(other,alien,{'code':'H1','statement':'?'})['id']
    with pytest.raises(ValueError,match='Гипотеза'):
        e.create(p,r,spec(d,alien_h))


def test_plan_version_conflict_revision_and_stale(context):
    s,p,o,r,h,d,e=context
    saved=e.create(p,r,spec(d,h))
    pid=saved['id']
    with pytest.raises(ConflictError):e.update(p,r,pid,2,spec(d,h))
    revision=e.update(p,r,pid,1,{**spec(d,h),'rationale':'Уточнение метода'})
    assert revision['revision']==2
    with pytest.raises(ConflictError):e.run(p,r,pid,1)
    run=e.run(p,r,pid,2)
    old_frame=s.load_dataset(p,d)
    old_frame.loc[0,'balance']=100.0
    s.commit_dataset(p,d,old_frame,'Проверка нового результата',1)
    assert e.get(p,r,pid)['stale']
    assert e.runs(p,r,pid)[0]['stale']
    with pytest.raises(ConflictError):e.run(p,r,pid,2)
    with pytest.raises(ConflictError):e.create(p,r,spec(d,h,version=1))
    rebase=e.update(p,r,pid,2,spec(d,h,version=2))
    assert rebase['revision']==3 and not rebase['stale']
    assert e.runs(p,r,pid)[0]['stale']
    assert len(e.runs(p,r,pid))==1
    assert e.run(p,r,pid,3)['plan_revision']==3


def test_diagnostics_missing_levels_and_numerical_degeneracy():
    from uuid import uuid4
    s=spec(str(uuid4()))
    data=dataset_independent()
    missing=data.copy();missing.loc[0,'balance']=None
    diag,_=evaluate_design(missing,s)
    assert diag['n_invalid_outcome']==1 and diag['status']=='ready'
    with pytest.raises(ValueError,match='уровни'):
        evaluate_design(data,{**s,'level_b':'unseen'})
    small=data.iloc[[0,1,6,7]].copy()
    diag,_=evaluate_design(small,s)
    assert diag['status']=='blocked'
    constant=data.copy();constant['balance']=17
    diag,_=evaluate_design(constant,s)
    assert diag['status']=='blocked'


def test_backup_restore_keeps_design_and_results(context,tmp_path):
    s,p,o,r,h,d,e=context
    plan=e.create(p,r,spec(d,h))
    run=e.run(p,r,plan['id'],1)
    z=tmp_path/'backup.zip'
    WorkspaceArchive(s).create(z)
    dest=tmp_path/'restored'
    WorkspaceArchive.restore(z,dest)
    restored=StatisticalDesignEngine(ProjectStorage(dest))
    assert restored.get(p,r,plan['id'])['revision']==1
    assert restored.get_run(p,r,plan['id'],run['id'])['result']['result']['p_value']==run['result']['result']['p_value']


def test_api_statistical_design_endpoints(tmp_path,monkeypatch):
    monkeypatch.setenv('STOBR_DATA_DIR',str(tmp_path/'api_work'))
    sys.modules.pop('api.server',None)
    m=importlib.import_module('api.server')
    try:
        with TestClient(m.app) as c:
            def ok(resp):
                assert resp.status_code in (200,201),resp.text
                return resp.json()
            p=ok(c.post('/api/projects',json={'name':'Баланс'}))['id']
            d=ok(c.post(f'/api/projects/{p}/datasets',files={'file':('data.csv',dataset_independent().to_csv(index=False).encode(),'text/csv')}))['id']
            r=ok(c.post(f'/api/projects/{p}/research',json={'name':'Пилот','question':'Есть ли различия?'}))['program']['id']
            h=ok(c.post(f'/api/projects/{p}/research/{r}/hypotheses',json={'code':'H1','statement':'Различие'}))['id']
            base=f'/api/projects/{p}/research/{r}/designs'
            pre=ok(c.post(base+'/preview',json=spec(d,h)))
            assert pre['assessment']['status']=='ready'
            plan=ok(c.post(base,json=spec(d,h)))
            assert len(ok(c.get(base))['plans'])==1
            bad=c.post(base+'/'+plan['id']+'/runs',json={'expected_revision':2})
            assert bad.status_code==409
            run=ok(c.post(base+'/'+plan['id']+'/runs',json={'expected_revision':1}))
            assert run['result']['result']['n_a']==6
            assert len(ok(c.get(base+'/'+plan['id']+'/runs'))['runs'])==1
            outsider=ok(c.post('/api/projects',json={'name':'Чужой'}))['id']
            assert c.get(f'/api/projects/{outsider}/research/{r}/designs').status_code==404
    finally:
        sys.modules.pop('api.server',None)


def test_cannot_register_blocked_design(context):
    s,p,o,r,h,d,e=context
    blocked={**spec(d,h),'subject':'', 'design':'paired'}
    with pytest.raises(ValueError,match='идентификатора'):
        e.create(p,r,blocked)
    bad=dataset_independent().copy()
    bad.loc[0,'patient']=bad.loc[1,'patient']
    s.commit_dataset(p,d,bad,'Проверка дубля',1)
    preview=e.preview(p,r,spec(d,h,version=2))
    assert preview['assessment']['status']=='blocked'
    with pytest.raises(ValueError,match='заблокированный'):
        e.create(p,r,spec(d,h,version=2))
    assert e.list(p,r)==[]


def test_research_core_manifest_tracks_statistical_plans(context):
    s,p,o,r,h,d,e=context
    rc=ResearchCore(s)
    old=rc.freeze(p,r,'До регистрации статистики')
    plan=e.create(p,r,spec(d,h))
    refreshed=rc.get(p,r)
    assert len(refreshed['design_plans'])==1
    assert refreshed['manifests'][0]['stale']
    frozen=rc.freeze(p,r,'С планом статистики')
    included=rc.get_manifest(p,r,frozen['id'])['manifest']['statistical_plans']
    assert included[0]['id']==plan['id']
    assert not rc.get_manifest(p,r,frozen['id'])['stale']
    df=s.load_dataset(p,d);df.loc[0,'balance']=42
    s.commit_dataset(p,d,df,'Новое измерение',1)
    assert rc.get(p,r)['design_plans'][0]['stale']
    assert rc.get_manifest(p,r,frozen['id'])['stale']
    with pytest.raises(ConflictError):rc.freeze(p,r,'Нельзя скрыть устаревший план')


def test_doctor_audits_statistical_integrity(context):
    from core.workspace_health import WorkspaceDoctor
    s,p,o,r,h,d,e=context
    plan=e.create(p,r,spec(d,h))
    run=e.run(p,r,plan['id'],1)
    assert WorkspaceDoctor(s).check()['ok']
    with s._conn() as db:
        db.execute('UPDATE sd_runs SET spec_hash=? WHERE id=?',('bad',run['id']))
    issue=WorkspaceDoctor(s).check()
    assert not issue['ok']
    assert any(x['code']=='invalid_statistical_run_source' for x in issue['issues'])


def test_doctor_detects_statistical_cross_project_scope(context):
    from core.workspace_health import WorkspaceDoctor
    s,p,o,r,h,d,e=context
    plan=e.create(p,r,spec(d,h))
    with s._conn() as db:
        db.execute('UPDATE sd_plans SET project_id=? WHERE id=?',(o,plan['id']))
    result=WorkspaceDoctor(s).check()
    assert not result['ok']
    assert any(x['code']=='invalid_statistical_scope' for x in result['issues'])


def test_doctor_detects_modified_statistic(context):
    from core.workspace_health import WorkspaceDoctor
    s,p,o,r,h,d,e=context
    plan=e.create(p,r,spec(d,h))
    run=e.run(p,r,plan['id'],1)
    with s._conn() as db:
        old=db.execute('SELECT result_json FROM sd_runs WHERE id=?',(run['id'],)).fetchone()[0]
        corrupted=json.loads(old)
        corrupted['result']['p_value']=0.00000001
        db.execute('UPDATE sd_runs SET result_json=? WHERE id=?',(json.dumps(corrupted),run['id']))
    diag=WorkspaceDoctor(s).check()
    assert not diag['ok']
    assert any(x['code']=='invalid_statistical_result_checksum' for x in diag['issues'])
