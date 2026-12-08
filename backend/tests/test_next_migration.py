"""Additional acceptance checks for the React/FastAPI migration.
Tests run with disposable workspaces and do not alter user data.
"""
from __future__ import annotations
import importlib
import sys

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from core.analysis_safety import identifier_hints, check_analysis_identifiers


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('STOBR_DATA_DIR', str(tmp_path / 'storage'))
    sys.modules.pop('api.server', None)
    module = importlib.import_module('api.server')
    with TestClient(module.app) as c:
        yield c
    sys.modules.pop('api.server', None)


def good(r):
    assert r.status_code in (200, 201), r.text
    return r.json()


def fixture_table(client):
    p = good(client.post('/api/projects', json={'name': 'Исследовательские идентификаторы'}))
    csv = ('participant,value_a,value_b,group\n001,1,2,A\n002,2,4,A\n'
           '003,3,7,B\n004,4,8,B\n005,5,11,B\n006,6,13,A\n').encode()
    ds = good(client.post(f'/api/projects/{p["id"]}/datasets', files={'file':('data.csv', csv,'text/csv')}))
    return p['id'], ds['id']


def plan(x, y):
    return {'columns': [x, y], 'roles': {}, 'row_filter': {'mode': 'all'},
            'paired': False, 'chart': None, 'test_mode': 'auto', 'alpha': 0.05}


def test_leading_zero_codes_not_reinterpreted_as_measurements():
    frame = pd.DataFrame({'participant':['001','002','003','004'], 'age':[18,21,25,27]})
    hints = identifier_hints(frame)
    assert 'participant' in hints
    with pytest.raises(ValueError, match='идентификаторы'):
        check_analysis_identifiers(frame, plan('participant','age'))
    assert check_analysis_identifiers(frame, plan('participant','age'), confirmed=True) == ['participant']


def test_safety_warnings_and_explicit_override(client):
    pid, did = fixture_table(client)
    root = f'/api/projects/{pid}/datasets/{did}'
    audit = good(client.get(root + '/audit'))
    assert next(c for c in audit['columns'] if c['name'] == 'participant')['identifier_warning']
    assert next(c for c in audit['columns'] if c['name'] == 'value_a')['identifier_warning'] is None
    rejected = client.post(root + '/analysis/preview', json={'plan': plan('participant','value_a')})
    assert rejected.status_code == 400 and 'идентификаторы' in rejected.text
    accepted = good(client.post(root + '/analysis/preview', json={
        'plan': plan('participant','value_a'), 'confirm_identifier_analysis': True
    }))
    assert accepted['n'] == 6
    normal = good(client.post(root + '/analysis/preview', json={'plan': plan('value_a','value_b')}))
    assert normal['n'] == 6


def test_compound_groups_and_linked_research_cards(client):
    pid, did = fixture_table(client)
    root = f'/api/projects/{pid}/datasets/{did}'
    conditions = [{'column':'group','operator':'eq','value':'A'},
                  {'column':'value_a','operator':'between','lower':'2','upper':'6'}]
    spec = {'name':'Группа A, больше единицы','source':'conditions','join':'and',
            'x':'value_a','y':'value_b','conditions':conditions}
    preview = good(client.post(root+'/groups/preview',json={'spec':spec}))
    assert preview['count'] == 2
    gid = good(client.post(root+'/groups',json={'version':1,'spec':spec}))['id']
    report = good(client.post(root+'/analysis/save',json={
        'version':1,'title':'Анализ числовых показателей','plan':plan('value_a','value_b')
    }))
    study = good(client.post(root+'/studies',json={'version':1,'spec':{
        'name':'Гипотеза 1','question':'Связаны ли два показателя?',
        'hypothesis':'Связь положительна','design':'exploratory','notes':'',
        'group_ids':[gid],'report_ids':[report['id']], 'preset_ids':[],
        'longitudinal_ids':[],'repeated_ids':[]}}))
    cards = good(client.get(root+'/studies'))['studies']
    assert cards[0]['id'] == study['id']
    assert cards[0]['spec']['group_ids'] == [gid]
    assert cards[0]['spec']['report_ids'] == [report['id']]
    # Changed source data invalidates the old study without deleting it.
    rows = good(client.get(root+'/table'))['rows']
    good(client.post(root+'/edits',json={'version':1,'edits':[
        {'row_id':rows[0]['_row_id'],'column':'value_a','value':'10'}
    ]}))
    assert good(client.get(root+'/studies'))['studies'][0]['stale']


def test_reject_external_origin_and_do_not_overwrite_on_conflict(client):
    pid, did = fixture_table(client)
    root = f'/api/projects/{pid}/datasets/{did}'
    malicious = client.post(root+'/replacements/preview',json={'rules':[
        {'column':'group','old':'A','new':'B'}]},headers={'Origin':'https://other.example'})
    assert malicious.status_code == 403
    rows = good(client.get(root+'/table'))['rows']
    good(client.post(root+'/edits',json={'version':1,'edits':[
        {'row_id':rows[0]['_row_id'],'column':'value_a','value':'3'}]}))
    old = client.post(root+'/edits',json={'version':1,'edits':[
        {'row_id':rows[1]['_row_id'],'column':'value_a','value':'9'}]})
    assert old.status_code == 409
    assert good(client.get(root+'/versions'))['dataset']['current_version'] == 2


def test_pathology_mass_analysis_and_versioning(client):
    project = good(client.post('/api/projects', json={'name':'Исследование патологий'}))
    pid = project['id']
    lines=['patient,flag,metric,control']
    for i in range(24):
        lines.append(f'{i+1:03d},{1 if i<12 else 0},{30+i+(5 if i<12 else 0)},{i%5}')
    data=('\n'.join(lines)+'\n').encode()
    ds=good(client.post(f'/api/projects/{pid}/datasets',files={'file':('pathology.csv',data,'text/csv')}))
    root=f'/api/projects/{pid}/datasets/{ds["id"]}'
    body={'pathologies':['flag'],'outcomes':['metric'],'min_group':5}
    pre=good(client.post(root+'/pathology/preview',json=body))
    assert pre['comparisons']==1
    assert pre['encoding'][0]['Есть']==12 and pre['encoding'][0]['Нет']==12
    assert pre['results'][0]['p (BH)'] is not None
    saved=good(client.post(root+'/pathology/save',json={**body,'version':1,'title':'Патологические признаки'}))
    assert saved['id']
    html=client.get(root+'/reports/'+saved['id']+'.html')
    assert html.status_code==200 and 'Патологические признаки' in html.text
    assert client.post(root+'/pathology/preview',json={'pathologies':['patient'],'outcomes':['patient']}).status_code==400
    assert client.post(root+'/pathology/save',json={**body,'version':0}).status_code==409
