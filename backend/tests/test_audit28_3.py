"""Regression tests for defects reproduced during the full 2.8.2 audit."""
import pandas as pd
from core.workflow_studio import _filter


def test_numeric_equality_and_inequality_do_not_depend_on_display_format():
    for values in ([1.0,2.0,1.0], [1,2,1]):
        frame=pd.DataFrame({'group':values,'row':[0,1,2]})
        for notation in ('1','1.0','1,0'):
            got=_filter(frame,{'column':'group','operator':'eq','value':notation})
            assert got.row.tolist()==[0,2]
            inverse=_filter(frame,{'column':'group','operator':'ne','value':notation})
            assert inverse.row.tolist()==[1]


def test_leading_zero_identifiers_remain_distinct_on_filter():
    frame=pd.DataFrame({'subject':['001','1','002',None],'score':[10,20,30,40]})
    assert _filter(frame,{'column':'subject','operator':'eq','value':'001'}).score.tolist()==[10]
    assert _filter(frame,{'column':'subject','operator':'eq','value':'1'}).score.tolist()==[20]
    assert _filter(frame,{'column':'subject','operator':'ne','value':'1'}).score.tolist()==[10,30]


def test_float_filter_nonfinite_input_never_matches():
    frame=pd.DataFrame({'score':[1.0,2.0,None]})
    for token in ('NaN','inf','invalid'):
        assert _filter(frame,{'column':'score','operator':'eq','value':token}).empty


def test_frequency_table_with_many_categories_does_not_silently_lose_observations():
    from core.descriptive_studio import describe_frame
    df=pd.DataFrame({'category':[f'C{i}' for i in range(130)]})
    result=describe_frame(df,{'columns':['category']})['variables'][0]['result']
    assert result['n']==130
    assert len(result['frequencies'])<=80
    assert sum(item['n'] for item in result['frequencies'])==130
    assert sum(item['percent'] for item in result['frequencies'])==100
    assert result['frequencies'][-1]['aggregated'] is True
    assert result['warnings']
