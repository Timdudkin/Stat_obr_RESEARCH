"""Scientific-program lifecycle, immutability, isolation and staleness regression tests."""
import json
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from core.project_storage import ConflictError, ProjectStorage
from core.research_core import ResearchCore
from core.research_manager import ResearchManager
from core.workspace_backup import WorkspaceArchive


@pytest.fixture
def scenario(tmp_path):
    storage = ProjectStorage(tmp_path / 'work')
    projects = [storage.create_project(name) for name in ('Исследование А', 'Исследование Б')]
    df = pd.DataFrame({'patient':['001','002','003','004'], 'value':[10.0,12.0,13.0,14.0], 'condition':['A','B','B','A']})
    source = 'patient,value,condition\n001,10,A\n002,12,B\n003,13,B\n004,14,A\n'
    a = storage.add_dataset(projects[0]['id'], 'a.csv', source.encode(), df)
    b = storage.add_dataset(projects[1]['id'], 'b.csv', source.encode(), df)
    r = ResearchCore(storage)
    return storage, projects[0]['id'], projects[1]['id'], a['id'], b['id'], r


def program_spec(name='Обзор баланса'):
    return {'name':name,'question':'Связаны ли измерения с постановкой стоп?',
            'objective':'Изучить различия постуральной устойчивости', 'design':'observational',
            'protocol':{'population':'Добровольцы, 18+', 'inclusion':'Подтверждённый ID пациента',
                        'exclusion':'Нет полного измерения', 'outcomes':'Стабилометрия',
                        'methods':'Описательная статистика; сравнения по плану'}}


def test_research_program_revision_and_validation(scenario):
    s,p1,p2,d1,d2,rc=scenario
    program = rc.create(p1,program_spec())
    rid = program['program']['id']
    assert program['program']['revision']==1
    assert len(rc.list(p1))==1
    assert rc.list(p2)==[]
    assert rc.get(p1,rid)['program']['protocol']['population'].startswith('Добровольцы')
    with pytest.raises(KeyError):rc.get(p2,rid)
    with pytest.raises(ValueError):rc.create(p1,{**program_spec(), 'design':'random_bad_design'})
    with pytest.raises(ValueError):rc.create(p1,{**program_spec(), 'protocol':{'unknown':1}})
    next_spec={**program_spec(),'name':'Баланс: обновлённый протокол'}
    updated=rc.update_protocol(p1,rid,1,next_spec)
    assert updated['program']['revision']==2
    assert updated['program']['name']==next_spec['name']
    assert [x['revision'] for x in rc.protocol_history(p1,rid)]==[2,1]
    with pytest.raises(ConflictError):rc.update_protocol(p1,rid,1,next_spec)
    assert rc.get(p1,rid)['program']['revision']==2


def test_hypotheses_codes_history_optimistic_lock(scenario):
    s,p1,p2,d1,d2,rc=scenario
    rid=rc.create(p1,program_spec())['program']['id']
    h=rc.add_hypothesis(p1,rid,{'code':'H1','statement':'Баланс зависит от постановки стоп',
                                  'primary_outcome':'value', 'decision_rule':'ДИ и эффект важнее одного p'})
    assert h['revision']==1
    with pytest.raises(ValueError):rc.add_hypothesis(p1,rid,{'code':'h1','statement':'Повтор'})
    with pytest.raises(ValueError):rc.add_hypothesis(p1,rid,{'code':'H2','statement':'Повтор','state':'not-a-real-state'})
    second=rc.add_hypothesis(p1,rid,{'code':'H2','statement':'Стабильность во времени'})
    h2=rc.update_hypothesis(p1,rid,h['id'],1,{**h['spec'],'state':'in_progress'})
    assert h2['revision']==2 and h2['spec']['state']=='in_progress'
    with pytest.raises(ConflictError):rc.update_hypothesis(p1,rid,h['id'],1,h['spec'])
    with pytest.raises(ValueError):rc.update_hypothesis(p1,rid,h['id'],2,{**h['spec'],'code':'H2'})
    other=rc.create(p2,program_spec('Другая программа'))['program']['id']
    with pytest.raises(KeyError):rc.get_hypothesis(p2,other,h['id'])
    with s._conn() as db:
        history=db.execute('SELECT COUNT(*) FROM rc_hypothesis_history WHERE hypothesis_id=?',(h['id'],)).fetchone()[0]
    assert history==2 and second['revision']==1


def test_evidence_isolation_staleness_and_freeze(scenario):
    s,p1,p2,d1,d2,rc=scenario
    rid=rc.create(p1,program_spec())['program']['id']
    h=rc.add_hypothesis(p1,rid,{'code':'H1','statement':'Постуральная устойчивость отличается'})
    with pytest.raises(KeyError):rc.add_evidence(p1,rid,{'dataset_id':d2,'ref_id':d2,'kind':'dataset','role':'source'})
    with pytest.raises(ValueError):rc.add_evidence(p1,rid,{'dataset_id':d1,'ref_id':d2,'kind':'dataset','role':'source'})
    with pytest.raises(KeyError):rc.add_evidence(p1,rid,{'dataset_id':d1,'ref_id':d1,'kind':'dataset','role':'source','hypothesis_id':rc.add_hypothesis(p2,rc.create(p2,program_spec())['program']['id'], {'code':'H1','statement':'чужая'})['id']})
    detail=rc.add_evidence(p1,rid,{'dataset_id':d1,'ref_id':d1,'kind':'dataset','role':'source','label':'Первичная таблица','hypothesis_id':h['id']})
    assert len(detail['evidence'])==1 and detail['stale_evidence']==0
    with pytest.raises(ValueError):rc.add_evidence(p1,rid,{'dataset_id':d1,'ref_id':d1,'kind':'dataset','role':'source','hypothesis_id':h['id']})
    first=rc.freeze(p1,rid,'Предрегистрация схемы')
    manifest=rc.get_manifest(p1,rid,first['id'])
    assert not manifest['stale']
    assert manifest['manifest']['disclaimer'].startswith('Паспорт плана')
    df=s.load_dataset(p1,d1)
    df.loc[0,'value']=999
    assert s.commit_dataset(p1,d1,df,'Исправлена ячейка',1)==2
    detail2=rc.get(p1,rid)
    assert detail2['stale_evidence']==1 and detail2['manifests'][0]['stale']
    assert 'v2' in detail2['evidence'][0]['reason']
    with pytest.raises(ConflictError):rc.freeze(p1,rid,'Недопустимый снимок')
    with pytest.raises(KeyError):rc.add_evidence(p1,rid,{'dataset_id':d1,'ref_id':d1,'kind':'report','role':'supporting'})
    rc.remove_evidence(p1,rid,detail2['evidence'][0]['id'])
    assert rc.get(p1,rid)['stale_evidence']==0
    assert rc.get_manifest(p1,rid,first['id'])['stale']
    second=rc.add_evidence(p1,rid,{'dataset_id':d1,'ref_id':d1,'kind':'dataset','role':'source'})
    assert second['evidence'][0]['source_version']==2
    assert not rc.freeze(p1,rid,'Новый зафиксированный план')['stale']


def test_group_revision_and_report_history(scenario):
    s,p1,p2,d1,d2,rc=scenario
    rm=ResearchManager(s)
    rid=rc.create(p1,program_spec())['program']['id']
    group={'name':'Участники A', 'source':'conditions','conditions':[{'column':'condition','operator':'eq','value':'A'}]}
    gid=rm.save_group(p1,d1,group,1)
    detail=rc.add_evidence(p1,rid,{'dataset_id':d1,'kind':'group','ref_id':gid,'role':'cohort'})
    assert detail['evidence'][0]['source_revision']==1
    rc.freeze(p1,rid,'Первый состав выборки')
    rm.save_group(p1,d1,{**group,'name':'Состав изменён'},1,group_id=gid)
    assert rc.get(p1,rid)['stale_evidence']==1
    assert 'группы' in rc.get(p1,rid)['evidence'][0]['reason']
    with pytest.raises(ConflictError):rc.freeze(p1,rid,'Невозможно')
    rc.remove_evidence(p1,rid,detail['evidence'][0]['id'])
    rc.add_evidence(p1,rid,{'dataset_id':d1,'kind':'group','ref_id':gid,'role':'cohort'})
    assert rc.get(p1,rid)['stale_evidence']==0


def test_manifest_survives_backup_restore(scenario,tmp_path):
    s,p1,p2,d1,d2,rc=scenario
    rid=rc.create(p1,program_spec())['program']['id']
    rc.add_hypothesis(p1,rid,{'code':'H1','statement':'Проверить устойчивость изменения'})
    rc.add_evidence(p1,rid,{'dataset_id':d1,'kind':'dataset','ref_id':d1,'role':'source'})
    mid=rc.freeze(p1,rid,'Снимок v1')['id']
    archive=tmp_path/'full.zip'
    WorkspaceArchive(s).create(archive)
    restored=tmp_path/'restored'
    WorkspaceArchive.restore(archive,restored)
    reconstructed=ResearchCore(ProjectStorage(restored))
    assert reconstructed.get(p1,rid)['program']['name']==program_spec()['name']
    assert reconstructed.get_manifest(p1,rid,mid)['manifest']['hypotheses'][0]['spec']['code']=='H1'
    assert reconstructed.get(p1,rid)['stale_evidence']==0


def test_api_research_endpoints_real_sqlite(tmp_path,monkeypatch):
    import importlib,sys
    monkeypatch.setenv('STOBR_DATA_DIR',str(tmp_path/'api_projects'))
    sys.modules.pop('api.server',None)
    server=importlib.import_module('api.server')
    try:
        with TestClient(server.app) as client:
            def good(r):
                assert r.status_code in (200,201),r.text
                return r.json()
            pid=good(client.post('/api/projects',json={'name':'Стабилометрия'}))['id']
            ds=good(client.post(f'/api/projects/{pid}/datasets',files={'file':('sample.csv',b'id,value\n001,1\n002,2\n','text/csv')}))
            base=f'/api/projects/{pid}/research'
            program=good(client.post(base,json=program_spec()))
            rid=program['program']['id']
            assert len(good(client.get(base))['programs'])==1
            hp=good(client.post(base+'/'+rid+'/hypotheses',json={'code':'H1','statement':'Есть связь'}))
            assert hp['spec']['code']=='H1'
            good(client.post(base+'/'+rid+'/evidence',json={'dataset_id':ds['id'],'kind':'dataset','ref_id':ds['id'],'role':'source','hypothesis_id':hp['id']}))
            details=good(client.get(base+'/'+rid))
            assert len(details['evidence'])==1
            manifest=good(client.post(base+'/'+rid+'/manifests',json={'title':'Протокол №1'}))
            assert not good(client.get(base+'/'+rid+'/manifests/'+manifest['id']))['stale']
            bad=client.put(base+'/'+rid+'/protocol',json={'expected_revision':100,'spec':program_spec()})
            assert bad.status_code==409
            good(client.put(base+'/'+rid+'/protocol',json={'expected_revision':1,'spec':program_spec('Вторая версия')}))
            assert good(client.get(base+'/'+rid))['manifests'][0]['stale']
            assert len(good(client.get(base+'/'+rid+'/history'))['revisions'])==2
            assert client.post(base+'/'+rid+'/hypotheses',json={'code':'','statement':'Нет кода'}).status_code==400
            crosspid=good(client.post('/api/projects',json={'name':'Чужая'}))['id']
            assert client.get(f'/api/projects/{crosspid}/research/{rid}').status_code==404
            assert client.post(base+'/'+rid+'/manifests',json={'title':''}).status_code==400
    finally:
        sys.modules.pop('api.server',None)


def test_doctor_detects_research_scoping_and_tampered_manifest(scenario):
    from core.workspace_health import WorkspaceDoctor
    s,p1,p2,d1,d2,rc=scenario
    rid=rc.create(p1,program_spec())['program']['id']
    hid=rc.add_hypothesis(p1,rid,{'code':'H1','statement':'Связь'})['id']
    detail=rc.add_evidence(p1,rid,{'dataset_id':d1,'ref_id':d1,'kind':'dataset','role':'source','hypothesis_id':hid})
    mid=rc.freeze(p1,rid,'Схема')['id']
    assert WorkspaceDoctor(s).check()['ok']
    # Silent corruption through raw SQLite would not be caught by ordinary FKs.
    with s._conn() as db:
        db.execute('UPDATE rc_evidence SET dataset_id=?,ref_id=? WHERE id=?',
                   (d2,d2,detail['evidence'][0]['id']))
        db.execute('UPDATE rc_manifests SET manifest_json=? WHERE id=?',
                   (json.dumps({'format':1,'graph_hash':'bad'}),mid))
    outcome=WorkspaceDoctor(s).check()
    assert not outcome['ok']
    codes={x['code'] for x in outcome['issues']}
    assert 'invalid_research_scope' in codes
    assert 'invalid_research_manifest' in codes
