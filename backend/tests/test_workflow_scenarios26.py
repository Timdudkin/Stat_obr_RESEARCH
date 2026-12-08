"""Version 2.6: identical estimands, same pinned source, transparent comparison."""
import pytest
from core.workflow_comparison import compare_branches
from core.project_storage import ProjectStorage
from core.workflow_studio import WorkflowStudio


def make_spec(nodes):
    return {'name': 'Различные сценарии', 'nodes': [
        {'id': 'source','kind': 'source','inputs':[],
         'config':{'dataset_id':'dataset-a','version':1}}, *nodes]}


def row(ident, kind, inputs, cfg, name=None):
    return {'id':ident,'kind':kind,'inputs':inputs,'config':cfg,
            'label':name or ident}


def summaries(*records):
    return list(records)


def test_compare_mean_before_after_cleaning():
    spec=make_spec([row('one','describe',['source'],{'columns':['score']},'Все данные'),
        row('filtered','drop_missing',['source'],{'columns':['score','other'],'mode':'any'}),
        row('two','describe',['filtered'],{'columns':['score']},'Без полных пропусков')])
    results=summaries(
        {'node_id':'one','kind':'describe','rows':20,'statistics':[{'column':'score','n':19,'mean':8.5,'sd':1.2,'missing':1}]},
        {'node_id':'two','kind':'describe','rows':15,'statistics':[{'column':'score','n':15,'mean':8.0,'sd':1.1,'missing':0}]})
    groups=compare_branches(spec,results)['groups']
    assert len(groups)==1
    assert groups[0]['metric']=='score'
    assert [a['estimate'] for a in groups[0]['scenarios']]==[8.5,8.0]
    assert all('score' not in a.get('source_rows',[]) for a in groups[0]['scenarios'])
    assert 'p-value' in compare_branches(spec,results)['notice']


def test_different_sources_never_grouped():
    spec={'name':'different','nodes':[
        row('source','source',[],{'dataset_id':'dataset-a','version':1}),
        row('source2','source',[],{'dataset_id':'dataset-b','version':1}),
        row('one','describe',['source'],{'columns':['score']}),
        row('two','describe',['source2'],{'columns':['score']})]}
    records=[{'node_id':x,'statistics':[{'column':'score','n':10,'mean':5}]} for x in ('one','two')]
    assert compare_branches(spec,records)['groups']==[]


def test_different_estimands_never_grouped():
    spec=make_spec([
        row('a','correlation',['source'],{'x':'score','y':'age','method':'pearson'}),
        row('b','correlation',['source'],{'x':'score','y':'age','method':'spearman'}),
        row('c','correlation',['source'],{'x':'score','y':'other','method':'pearson'})])
    records=[{'node_id':x,'statistics':{'coefficient':.3,'n':18,'p_value':.2}} for x in ('a','b','c')]
    assert compare_branches(spec,records)['groups']==[]


def test_correlation_branch_comparison_is_descriptive():
    spec=make_spec([
        row('a','correlation',['source'],{'x':'score','y':'age','method':'pearson'}),
        row('filter','filter',['source'],{'column':'group','operator':'eq','value':'A'}),
        row('b','correlation',['filter'],{'x':'score','y':'age','method':'pearson'})])
    records=[{'node_id':'a','statistics':{'coefficient':.45,'n':40,'p_value':.003}},
             {'node_id':'b','statistics':{'coefficient':.12,'n':20,'p_value':.68}}]
    groups=compare_branches(spec,records)['groups']
    assert len(groups)==1
    assert [s['n'] for s in groups[0]['scenarios']]==[40,20]
    assert [s['p_value'] for s in groups[0]['scenarios']]==[.003,.68]


def test_comparison_has_bounded_output():
    nodes=[row(f'n{i}','describe',['source'],{'columns':['score']}) for i in range(20)]
    spec=make_spec(nodes)
    records=[{'node_id':f'n{i}','statistics':[{'column':'score','n':10,'mean':i}]} for i in range(20)]
    group=compare_branches(spec,records)['groups'][0]
    assert len(group['scenarios'])==12 and group['truncated'] is True


def test_same_measure_but_new_source_version_not_grouped():
    spec={'name':'different versions','nodes':[
        row('source','source',[],{'dataset_id':'dataset-a','version':1}),
        row('source2','source',[],{'dataset_id':'dataset-a','version':2}),
        row('one','describe',['source'],{'columns':['score']}),
        row('two','describe',['source2'],{'columns':['score']})]}
    records=[{'node_id':x,'statistics':[{'column':'score','n':10,'mean':5}]} for x in ('one','two')]
    assert compare_branches(spec,records)['groups']==[]


def test_run_history_recomputes_comparison_against_original_revision(tmp_path):
    import io
    from core.project_manager import ProjectManager
    from core.dataset_manager import DatasetManager
    storage=ProjectStorage(tmp_path/'projects')
    pm=ProjectManager(storage)
    project=pm.create('Historical comparisons')
    pid=project['id']
    raw=b'x,extra\n1,a\n2,\n3,a\n4,a\n5,a\n6,a\n7,a\n'
    ds=DatasetManager(storage).register(pid,'rows.csv',raw,__import__('pandas').read_csv(io.BytesIO(raw)))
    did=ds['id']
    manager=WorkflowStudio(storage)
    spec={'name':'Compare scenarios','nodes':[
       {'id':'input','kind':'source','inputs':[], 'config':{'dataset_id':did,'version':1}},
       {'id':'base','kind':'describe','inputs':['input'],'config':{'columns':['x']}},
       {'id':'clean','kind':'drop_missing','inputs':['input'],'config':{'columns':['x','extra'],'mode':'any','include_blank':True}},
       {'id':'result','kind':'describe','inputs':['clean'],'config':{'columns':['x']}}]}
    wf=manager.save(pid,spec)
    result=manager.run(pid,wf['id'],expected_revision=1)
    assert result['comparisons']['groups']
    spec['nodes'][1]['label']='Updated comparison label'
    manager.save(pid,spec,workflow_id=wf['id'],expected_revision=1)
    old=manager.runs(pid,wf['id'])[0]
    assert old['revision']==1 and old['stale']
    assert old['integrity_ok'] and old['comparisons']['groups']
    assert old['comparisons']['groups'][0]['scenarios'][0]['label']=='describe'


def test_comparison_refuses_tampered_run(tmp_path):
    import io
    import pandas as pd
    from core.project_manager import ProjectManager
    from core.dataset_manager import DatasetManager
    storage=ProjectStorage(tmp_path/'projects')
    pid=ProjectManager(storage).create('Integrity comparison')['id']
    raw=b'x,other\n1,1\n2,\n3,3\n4,4\n'
    did=DatasetManager(storage).register(pid,'x.csv',raw,pd.read_csv(io.BytesIO(raw)))['id']
    studio=WorkflowStudio(storage)
    wf=studio.save(pid,{'name':'Two branches','nodes':[
        {'id':'src','kind':'source','inputs':[],'config':{'dataset_id':did,'version':1}},
        {'id':'a','kind':'describe','inputs':['src'],'config':{'columns':['x']}},
        {'id':'clean','kind':'drop_missing','inputs':['src'],'config':{'columns':['x','other'],'mode':'any'}},
        {'id':'b','kind':'describe','inputs':['clean'],'config':{'columns':['x']}}]})
    run=studio.run(pid,wf['id'],expected_revision=1)
    assert studio.runs(pid,wf['id'])[0]['comparisons']['groups']
    with storage._conn() as db:
        db.execute("UPDATE wf_runs SET results_json='[]' WHERE id=?",(run['id'],))
    broken=studio.runs(pid,wf['id'])[0]
    assert broken['integrity_ok'] is False and broken['comparisons'] is None
