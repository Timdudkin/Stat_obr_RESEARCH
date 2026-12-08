import sys,time,psutil
from pathlib import Path
import numpy as np,pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core.descriptive_studio import describe_frame
rng=np.random.default_rng(123)
for n in [1000,10000,30000]:
 frame=pd.DataFrame({f'value_{i}':rng.normal(loc=i,scale=10,size=n) for i in range(12)})
 frame['group']=rng.choice(['north','south','west'],size=n)
 frame['period']=rng.choice(['A','B'],size=n)
 frame['subject_id']=[f'U_{i:05d}' for i in range(n)]
 t=time.perf_counter()
 result=describe_frame(frame,{'columns':[f'value_{i}' for i in range(12)]+['group'],'group_by':['group','period'],'normality':True})
 dt=time.perf_counter()-t
 assert len(result['groups'])==6
 print(f'{n:>6} rows | {len(frame.columns):>2} cols | {dt:.3f} s | groups 6 | RSS {psutil.Process().memory_info().rss/1024**2:.1f}MB')
