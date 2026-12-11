"""Synthetic, privacy-free scientific controls. PYTHONPATH=backend:. python this_file"""
import itertools,json,statistics,math,uuid
import numpy as np
import pandas as pd
from scipy import stats
from core.workflow_studio import _correlation
from core.statistical_design import compute_result
from core.csv_reader import read_csv_preserve_leading_zeros as read
from core.project_storage import _serialize_frame,_deserialize_frame
from modules.stats_tests import adjust_pvalues
from itertools import permutations
def spearman_exact(x,y):
    ranked=stats.rankdata(x)
    r=lambda arr:statistics.correlation(ranked,stats.rankdata(arr))
    ref=abs(r(y))
    return sum(abs(r(t))>=ref-1e-12 for t in permutations(y))/math.factorial(len(y))
x=[1,2,3,4];y=[2,4,6,8]
out={'spearman':{'app':_correlation(pd.DataFrame(dict(x=x,y=y)),dict(x='x',y='y',method='spearman')),'exact_two_sided':spearman_exact(x,y)}}
ids=read(b'id,g\n9007199254740992,A\n9007199254740993,B\n,C\n','utf8')
out['parsed_ids']=[str(i) for i in ids.id]
raw=b'x\n1.0e-15\n1.1e-15\n1.2e-15\n'
frame=read(raw,'utf8');payload,fmt=_serialize_frame(frame);loaded=_deserialize_frame(payload,fmt)
out['snapshot']={'format':fmt,'before':frame.x.tolist(),'after':loaded.x.tolist()}
a=[1,3,7,8,9];b=[1,4,5,8,12]
for mode in ['paired','independent']:
    frame=pd.DataFrame(dict(y=a+b,g=['A']*5+['B']*5,sub=(list('abcde')*2 if mode=='paired' else list('abcdefghij')))).sample(frac=1,random_state=3)
    s=dict(dataset_id=str(uuid.UUID(int=1)),dataset_version=1,title='synthetic',level_a='A',level_b='B',outcome='y',condition='g',subject='sub',design=mode)
    rr=compute_result(frame,s)['result']
    out[mode]={k:rr[k] for k in ['test_statistic','degrees_of_freedom','p_value','ci_low','ci_high','difference_b_minus_a','effect_size']}
    ref= stats.ttest_rel(b,a) if mode=='paired' else stats.ttest_ind(b,a,equal_var=False)
    ci=ref.confidence_interval()
    assert np.allclose([rr['test_statistic'],rr['p_value'],rr['ci_low'],rr['ci_high']],[ref.statistic,ref.pvalue,ci.low,ci.high],rtol=1e-11)
p=[.01,.04,.03,.002]
out['holm']=adjust_pvalues(p,'holm').tolist();out['bh']=adjust_pvalues(p,'bh').tolist()
assert np.allclose(out['holm'],[.03,.06,.06,.008]);assert np.allclose(out['bh'],stats.false_discovery_control(p))
print(json.dumps(out,ensure_ascii=False,indent=2))
