import pandas as pd
import pytest
from core.table_analysis import analyse
from test_next_api import client, ok, project, upload


def test_scope_and_pair_direction():
    frame=pd.DataFrame({'site':['A','A','B','A'],'before':[1,2,3,4],'after':[2,None,4,7]})
    selected=['before','after']
    spec=dict(mode='paired',columns=selected,numeric=selected,search='A',confirmed=True)
    result=analyse(frame,spec)
    assert (result['total'],result['scope'],result['used'])==(4,3,2)
    assert result['metrics']['Среднее изменение']==2
    assert analyse(frame,{**spec,'columns':selected[::-1]})['metrics']['Среднее изменение']==-2
    detail=analyse(frame,{**spec,'subset':'excluded','detail':True},detail=True)
    assert detail['rows'][0]['position']==1 and 'after' in detail['rows'][0]['reason']
    with pytest.raises(ValueError):
        analyse(frame,{**spec,'confirmed':False})


def test_grid_rejects_old_version(client):
    pid=project(client)['id']
    did=upload(client,pid,'data.csv',b'x,y\n1,4\n2,7')['id']
    base=f'/api/projects/{pid}/datasets/{did}'
    spec=dict(columns=['x'],numeric=['x'],mode='summary',version=1)
    assert ok(client.post(base+'/table-analysis',json=spec))['metrics']['Среднее']==1.5
    assert client.post(base+'/table-analysis',json={**spec,'version':2}).status_code==409
