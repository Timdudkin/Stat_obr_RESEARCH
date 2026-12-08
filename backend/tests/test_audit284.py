"""Regression cases from the 2.8.3 audit, exercised through import and analysis."""
from io import BytesIO
from uuid import uuid4

import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook

from core.csv_reader import read_csv_preserve_leading_zeros
from core.descriptive_studio import describe_frame
from core.statistical_design import compute_result, evaluate_design
from core.workflow_studio import _correlation
from test_next_api import client, ok, project, upload


def test_csv_shape_and_literals():
    parse = lambda raw: read_csv_preserve_leading_zeros(raw, 'utf-8')
    assert parse(b'score\n10\n20').score.tolist() == [10, 20]
    for raw in (b'', b'id,score\n1,10,99'):
        with pytest.raises(ValueError):
            parse(raw)
    frame = parse(b'id;weight;code\n001;1,5;NA\n1;2,5;NULL')
    assert frame.id.tolist() == ['001','1']
    assert frame.code.tolist() == ['NA','NULL']
    assert frame.weight.mean() == 2


@pytest.mark.parametrize('extension',['xlsx','json'])
def test_text_identifiers_survive_project_roundtrip(client, extension):
    raw = b'[{"id":"001","value":4},{"id":"1","value":7}]'
    if extension == 'xlsx':
        book=Workbook()
        for row in [('id','value'),('001',4),('1',7)]:
            book.active.append(row)
        buffer=BytesIO()
        book.save(buffer)
        raw=buffer.getvalue()
    pid=project(client)['id']
    did=upload(client,pid,'ids.'+extension,raw)['id']
    base=f'/api/projects/{pid}/datasets/{did}'
    assert [row['id'] for row in ok(client.get(base+'/table'))['rows']] == ['001','1']
    assert '001,4' in client.get(base+'/export.csv').text


def test_reserved_names_and_export_guard(client):
    pid=project(client)['id']
    did=upload(client,pid,'reserved.csv',b'_row_id,_row_position,score\nABC,100,3\nDEF,200,4')['id']
    base=f'/api/projects/{pid}/datasets/{did}'
    table=ok(client.get(base+'/table'))
    assert table['rows'][0]['_row_id']=='ABC' and table['rows'][0]['_row_position']==100
    assert table['row_meta'][0]['position']==0 and table['row_meta'][0]['id']!='ABC'
    spec={'columns':['score'],'expected_version':1}
    result=ok(client.post(base+'/descriptive/preview',json=spec))
    payload={'spec':spec,'signature':result['signature'],'format':'docx'}
    assert client.post(base+'/descriptive/export',json=payload).status_code==200
    assert client.post(base+'/descriptive/export',json={**payload,'signature':'changed'}).status_code==409


def test_ordinal_report_mode_and_duplicates():
    frame=pd.DataFrame({'stage':['I','II','II','II']})
    spec={'orders':{'stage':['I','II']}}
    v=describe_frame(frame,spec)['variables'][0]
    assert '«II» — 3 (75.0%' in v['interpretation']
    with pytest.raises(ValueError,match='один раз'):
        describe_frame(frame,{'orders':{'stage':['I','I','II']}})


@pytest.mark.parametrize('design',['paired','independent'])
def test_unit_invariance_and_empty_visit(design):
    a=[2,5,3,6]
    b=[4,8,8,9]
    ids=list('abcd') + list('abcd' if design=='paired' else 'efgh')
    frame=pd.DataFrame({'person':ids,'value':a+b,'group':['A']*4+['B']*4})
    spec=dict(dataset_id=str(uuid4()),dataset_version=1,title='Units',
              outcome='value',condition='group',subject='person',level_a='A',level_b='B',design=design)
    original=compute_result(frame,spec)['result']
    scaled=compute_result(frame.assign(value=frame.value*1e-13),spec)['result']
    assert scaled['p_value']==pytest.approx(original['p_value'])
    if design=='paired':
        frame.loc[frame.group=='B','value']=np.nan
        assessment,_=evaluate_design(frame,spec)
        assert assessment['status']=='blocked' and assessment['n_pairs']==0


def test_perfect_correlation_interval_contains_estimate():
    frame=pd.DataFrame({'x':[1,2,3,4,5],'y':[10,8,None,4,2]})
    result=_correlation(frame,{'x':'x','y':'y'})
    low, high=result['ci_95_approx']
    assert low <= result['coefficient'] <= high
    assert result['missing_pairs']==1
