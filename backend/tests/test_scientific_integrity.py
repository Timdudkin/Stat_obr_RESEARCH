"""Audit S1–S4: independent references and end-to-end synthetic data."""
import itertools
import math
import json
from io import BytesIO

import numpy as np
import pandas as pd
import pytest
from scipy import stats
from openpyxl import Workbook

from core.csv_reader import read_csv_preserve_leading_zeros as read_csv
from core.project_storage import ProjectStorage, _serialize_frame, _deserialize_frame
from core.exact_values import encode_frame, decode_frame, verify_frame
from core.spearman import spearman_test
from core.row_lineage import RowLineage, _fingerprints
from core.workspace_health import WorkspaceDoctor
from core.workflow_studio import _correlation
from core.research_manager import _serialize_item, _deserialize_item
from modules.stats_tests import correlation, correlation_matrix
from test_next_api import client, ok, project, upload

@pytest.mark.parametrize('y', [(2,4,6,8),(8,6,4,2),(1,1,3,4),(1,2,3,2)])
def test_exact_spearman_all_permutations(y):
    x=[1,2,3,4]
    observed=abs(stats.spearmanr(x,y).statistic)
    expected=sum(abs(stats.spearmanr(x,p).statistic)>=observed-1e-12 for p in itertools.permutations(y))/math.factorial(4)
    rho,p,meta=spearman_test(x,y)
    assert rho==pytest.approx(stats.spearmanr(x,y).statistic)
    assert p==pytest.approx(expected)
    assert meta=={'p_method':'exact_permutation','permutations':24,'n':4}
    assert _correlation(pd.DataFrame({'x':x,'y':y}),{'x':'x','y':'y','method':'spearman'})['p_value']==pytest.approx(expected)
    assert correlation(x,y,'x','y',ordinal=True).p==pytest.approx(expected)
    assert correlation_matrix(pd.DataFrame({'x':x,'y':y}),['x','y']).table.iloc[0]['p']==pytest.approx(expected)

@pytest.mark.parametrize('n',[8,9,10,500,501])
def test_spearman_budget(n):
    x=np.arange(n);y=x[::-1]
    rho,p,meta=spearman_test(x,y)
    assert rho==pytest.approx(-1)
    if n<=8: assert p==pytest.approx(2/math.factorial(n))
    elif n<=500:
        assert 0<p<=0.01 and meta['seed'] and p==spearman_test(x,y)[1]
    else: assert meta['p_method']=='asymptotic'
    assert np.isnan(spearman_test(x,np.ones(n))[1])


def test_exact_snapshot_roundtrip_and_history(tmp_path, monkeypatch):
    import core.project_storage as mod
    monkeypatch.setattr(mod.importlib.util,'find_spec',lambda name: None)
    rng=np.random.default_rng(124)
    values=rng.integers(0,2**64-1,3000,dtype=np.uint64).view(np.float64)
    values=values[np.isfinite(values)][:200]
    values=np.r_[values,1e-15,1.1e-15,1.2e-15,-0.0,np.nextafter(0,1),np.nan]
    frame=pd.DataFrame({'x':values, 'key':pd.Series([9007199254740993,None]+[1]*(len(values)-2),dtype='Int64'), 'label':pd.Series(['001',None]+['x']*(len(values)-2),dtype='string')})
    data,fmt=_serialize_frame(frame)
    assert fmt=='json-table-v2'
    verify_frame(frame,_deserialize_frame(data,fmt))
    old=pd.DataFrame({'x':[1.25,2.5]})
    legacy=old.to_json(orient='table',index=False).encode()
    pd.testing.assert_frame_equal(old,_deserialize_frame(legacy,'json-table'),check_exact=True)
    store=ProjectStorage(tmp_path);pid=store.create_project('synthetic')['id']
    did=store.add_dataset(pid,'data.csv',b'synthetic\n',frame)['id']
    verify_frame(frame,store.load_dataset(pid,did))
    assert WorkspaceDoctor(store).check(deep=True)['ok']
    small=pd.DataFrame({'x':[1e-15,1.1e-15,1.2e-15]})
    assert len(set(_fingerprints(small)))==3
    report=_deserialize_item(_serialize_item({'title':'Synthetic','table':small}))
    verify_frame(small,report['table'])

@pytest.mark.parametrize('suffix',['csv','json','xlsx'])
def test_long_id_import_roundtrip(client,suffix):
    ids=['9007199254740992','9007199254740993',None]
    if suffix=='csv': raw=b'id,x\n9007199254740992,1e-15\n9007199254740993,1.1e-15\n,1.2e-15\n'
    elif suffix=='json': raw=json.dumps([{'id':int(x) if x else None,'x':v} for x,v in zip(ids,[1e-15,1.1e-15,1.2e-15])]).encode()
    else:
        w=Workbook();w.active.append(['id','x'])
        for x,v in zip(ids,[1e-15,1.1e-15,1.2e-15]): w.active.append([x,v])
        b=BytesIO();w.save(b);raw=b.getvalue()
    files={'file':('synthetic.'+suffix,raw)}
    preview=ok(client.post('/api/import/preview',files=files))
    pid=project(client)['id'];did=upload(client,pid,'synthetic.'+suffix,raw)['id']
    base=f'/api/projects/{pid}/datasets/{did}'
    table=ok(client.get(base+'/table'))
    for result in (preview,table):
        assert [r['id'] for r in result['rows']]==ids
        assert [r['x'] for r in result['rows']]==[1e-15,1.1e-15,1.2e-15]
    out=client.get(base+'/export.csv');assert out.status_code==200
    assert all(x in out.text for x in ids[:2])


def test_import_preview_and_exact_api(client):
    raw=b'x\n0.10000000001\n0.10000000002\n'
    pid=project(client)['id'];did=upload(client,pid,'data.csv',raw)['id']
    base=f'/api/projects/{pid}/datasets/{did}'
    p=ok(client.post('/api/import/preview',files={'file':('data.csv',raw)}))
    t=ok(client.get(base+'/table'))
    assert [r['x'] for r in p['rows']]==[r['x'] for r in t['rows']]==[.10000000001,.10000000002]
    assert '.10000000001' in client.get(base+'/export.csv').text
    assert read_csv(b'id,x\n9007199254740991,1\n,2\n','utf-8').id.dtype.name=='Int64'
