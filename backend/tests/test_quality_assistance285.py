"""New 2.8.5 quality features with real persistent FastAPI version checks."""
import numpy as np
import pandas as pd
import pytest

from core.quality_assistance import friendly_types, suggest_values, imputation_preview
from test_next_api import client, ok, project, upload


def test_friendly_types_and_autocomplete_from_complete_column():
    frame = pd.DataFrame({'patient_id':['001','002','003','004'],
                          'group':['A','B','A','B'],
                          'score':[1.1,2.2,np.nan,3.5],
                          'blank':[' ', 'other',None,'other']})
    rows={c['name']:c for c in friendly_types(frame)}
    assert rows['patient_id']['kind']=='identifier'
    assert 'бинарный' in rows['group']['friendly_type']
    assert 'Количественный' in rows['score']['friendly_type']
    assert rows['blank']['missing']==2
    assert suggest_values(frame,'group','a') == [{'value':'A','count':2}]
    assert suggest_values(frame,'group','b') == [{'value':'B','count':2}]
    with pytest.raises(ValueError):
        suggest_values(frame,'missing')


def test_numeric_imputation_preview_is_pure_and_safe():
    frame=pd.DataFrame({'score':[1.,10.,np.nan,4.], 'group':['A','A',None,'B']})
    result=imputation_preview(frame,{'column':'score','method':'median'},dataset_id='abc',version=1)
    assert result['changed']==1 and result['value']==4.0
    assert result['_frame'].score.iloc[2]==4.0
    assert pd.isna(frame.score.iloc[2])
    assert result['token']==imputation_preview(frame,{'column':'score','method':'median'},dataset_id='abc',version=1)['token']
    assert result['token']!=imputation_preview(frame,{'column':'score','method':'mean'},dataset_id='abc',version=1)['token']
    with pytest.raises(ValueError,match='количественных'):
        imputation_preview(frame,{'column':'group','method':'mean'},dataset_id='abc',version=1)
    with pytest.raises(ValueError,match='значение'):
        imputation_preview(frame,{'column':'group','method':'constant','value':''},dataset_id='abc',version=1)


def test_api_full_duplicate_rows_reverse_choice_imputation_version(client):
    pid=project(client)['id']
    ds=upload(client,pid,'quality2.csv','id,score,group\n001,1,A\n001,1,A\n003,3,B\n004,,B\n005,9,C\n'.encode())
    did=ds['id'];base=f'/api/projects/{pid}/datasets/{did}'
    audit=ok(client.get(base+'/audit'))
    assert 'friendly_columns' in audit and audit['effective_missing']==1
    candidates=ok(client.post(base+'/duplicates/search',json={'mode':'exact'}))['candidates']
    assert len(candidates)==1
    assert candidates[0]['first_values']['id']=='001' and candidates[0]['second_values']['id']=='001'
    # End user can delete FIRST row instead of the server-chosen second row.
    removed=ok(client.post(base+'/duplicates/remove',json={'version':1,'mode':'exact','pairs':[[2,1]]}))
    assert removed['removed']==1 and removed['version']==2
    assert ok(client.get(base+'/table'))['total']==4
    values=ok(client.get(base+'/values',params={'column':'group','q':'b'}))['values']
    assert values==[{'value':'B','count':2}]
    preview=ok(client.post(base+'/imputation/preview',json={'column':'score','method':'median'}))
    assert preview['changed']==1 and preview['value']==3.0
    assert client.post(base+'/imputation/apply',json={'column':'score','method':'mean','version':2,'token':preview['token'],'confirm':True}).status_code==409
    committed=ok(client.post(base+'/imputation/apply',json={'column':'score','method':'median','version':2,'token':preview['token'],'confirm':True}))
    assert committed['version']==3
    assert ok(client.get(base+'/table'))['rows'][2]['score']==3.0
    assert client.post(base+'/imputation/apply',json={'column':'score','method':'median','version':2,'token':preview['token'],'confirm':True}).status_code==409
    assert ok(client.get(base+'/versions'))['dataset']['current_version']==3


def test_mode_tie_requires_human_choice_and_blanks():
    frame=pd.DataFrame({'group':['A','B',' ',None]})
    with pytest.raises(ValueError,match='Несколько'):
        imputation_preview(frame,{'column':'group','method':'mode'},dataset_id='ds',version=3)
    result=imputation_preview(frame,{'column':'group','method':'constant','value':'Не определено'},dataset_id='ds',version=3)
    assert result['changed']==2
    assert result['_frame']['group'].tolist()==['A','B','Не определено','Не определено']


def test_three_identical_rows_can_keep_middle_without_dropping_group(client):
    pid=project(client)['id']
    did=upload(client,pid,'triples.csv',b'code,score\n007,4\n007,4\n007,4\n008,8\n')['id']
    base=f'/api/projects/{pid}/datasets/{did}'
    candidate=ok(client.post(base+'/duplicates/search',json={'mode':'exact'}))
    assert candidate['count']==2
    assert client.post(base+'/duplicates/remove',json={'mode':'exact','version':1,'remove_positions':[1,2,3]}).status_code==400
    assert client.post(base+'/duplicates/remove',json={'mode':'exact','version':1,'remove_positions':[4]}).status_code==400
    removed=ok(client.post(base+'/duplicates/remove',json={'mode':'exact','version':1,'remove_positions':[1,3]}))
    assert removed['removed']==2
    rows=ok(client.get(base+'/table'))['rows']
    assert [x['code'] for x in rows]==['007','008']
