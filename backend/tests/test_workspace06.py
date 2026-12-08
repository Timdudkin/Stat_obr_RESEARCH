"""0.6: редактор, атомарные события ID, предпросмотр с различными именами."""
import sqlite3

import pandas as pd
import pytest

from core.project_storage import ProjectStorage, ConflictError
from core.cell_editor import ControlledCellEditor
from core.row_lineage import RowLineage
from core.project_matching import ProjectMatching


def setup_cells(tmp_path):
    s=ProjectStorage(tmp_path)
    p=s.create_project('synthetic')['id']
    df=pd.DataFrame({'code':['001','002','003'], 'value':[10,20,30],
                     'score':[1.5,2.0,3.25], 'note':['a','b','c']})
    ds=s.add_dataset(p,'one.csv',df.to_csv(index=False).encode(),df)['id']
    e=ControlledCellEditor(s)
    return s,p,ds,df,e


def test_editor_keeps_row_id_after_change_and_reopen(tmp_path):
    s,p,ds,df,e=setup_cells(tmp_path)
    before=e.lineage.snapshot(p,ds,1)
    row=before[1]['row_id']
    out=e.apply(p,ds,1,[{'row_id':row,'column':'value','value':'200'}],'Проверенная исправленная ячейка')
    assert out['version']==2 and out['count']==1
    assert s.load_dataset(p,ds,1).iloc[1]['value']==20
    assert s.load_dataset(p,ds,2).iloc[1]['value']==200
    e2=ControlledCellEditor(ProjectStorage(tmp_path))
    after=e2.lineage.snapshot(p,ds,2)
    assert after[1]['row_id']==row and after[1]['status']=='edited'
    assert after[0]['row_id']==before[0]['row_id']
    history=e2.history(p,ds)
    assert history[0]['old']==20 and history[0]['new']==200
    assert history[0]['target_version']==2


def test_editor_accepts_batch_and_preserves_all_ids(tmp_path):
    s,p,ds,df,e=setup_cells(tmp_path)
    before=e.lineage.snapshot(p,ds,1)
    edits=[{'row_id':before[0]['row_id'],'column':'value','value':'11'},
           {'row_id':before[0]['row_id'],'column':'note','value':'редактировано'},
           {'row_id':before[2]['row_id'],'column':'score','value':'4,5'}]
    prepared=e.prepare(p,ds,1,edits)
    assert prepared.frame.iloc[0]['note']=='редактировано'
    assert prepared.frame.iloc[2]['score']==4.5
    assert len(prepared.changes)==3
    e.apply(p,ds,1,edits)
    assert [r['row_id'] for r in e.lineage.snapshot(p,ds,2)]==[r['row_id'] for r in before]
    assert len(e.history(p,ds))==3


def test_editor_rejects_stale_and_unknown_row(tmp_path):
    s,p,ds,df,e=setup_cells(tmp_path)
    old=e.lineage.snapshot(p,ds,1)[0]['row_id']
    e.apply(p,ds,1,[{'row_id':old,'column':'value','value':'12'}])
    with pytest.raises(ConflictError):
        e.apply(p,ds,1,[{'row_id':old,'column':'value','value':'13'}])
    with pytest.raises(ValueError,match='не найдены'):
        e.prepare(p,ds,2,[{'row_id':'fake','column':'value','value':'1'}])
    assert s.get_dataset(p,ds)['current_version']==2


def test_editor_rejects_invalid_numeric_and_double_edit(tmp_path):
    s,p,ds,df,e=setup_cells(tmp_path)
    row=e.lineage.snapshot(p,ds,1)[0]['row_id']
    with pytest.raises(ValueError,match='целое'):
        e.prepare(p,ds,1,[{'row_id':row,'column':'value','value':'11.5'}])
    with pytest.raises(ValueError,match='несколько'):
        e.prepare(p,ds,1,[{'row_id':row,'column':'note','value':'abc'},
                            {'row_id':row,'column':'note','value':'def'}])
    with pytest.raises(ValueError,match='реальных'):
        e.prepare(p,ds,1,[{'row_id':row,'column':'value','value':'10'}])
    assert s.get_dataset(p,ds)['current_version']==1


def test_editor_nullable_int_and_leading_zeros(tmp_path):
    s,p,ds,df,e=setup_cells(tmp_path)
    row=e.lineage.snapshot(p,ds,1)[0]['row_id']
    e.apply(p,ds,1,[{'row_id':row,'column':'value','value':None}])
    after=s.load_dataset(p,ds,2)
    assert pd.isna(after.iloc[0]['value'])
    assert after.iloc[0]['code']=='001'
    assert e.history(p,ds)[0]['new'] is None


def test_editor_handles_duplicate_rows_without_guessing(tmp_path):
    s,p,ds,df,e=setup_cells(tmp_path)
    same=df.copy()
    same.iloc[1]=same.iloc[0]
    s.commit_dataset(p,ds,same,'forced duplicate',1)
    before=e.lineage.snapshot(p,ds,2)
    assert before[0]['row_id']!=before[1]['row_id']
    e.apply(p,ds,2,[{'row_id':before[1]['row_id'],'column':'note','value':'confirmed'}])
    after=e.lineage.snapshot(p,ds,3)
    assert after[0]['row_id']==before[0]['row_id']
    assert after[1]['row_id']==before[1]['row_id']
    assert s.load_dataset(p,ds,3).iloc[1]['note']=='confirmed'


def test_editor_transaction_rollback_when_finalize_fails(tmp_path):
    s,p,ds,df,e=setup_cells(tmp_path)
    row=e.lineage.snapshot(p,ds,1)[0]['row_id']
    def fail(db,new_version):
        raise RuntimeError('simulate failing metadata write')
    altered=df.copy()
    altered.loc[0,'value']=100
    with pytest.raises(RuntimeError,match='failing'):
        s.commit_dataset(p,ds,altered,'no commit',1,finalize=fail)
    assert s.get_dataset(p,ds)['current_version']==1
    assert len(s.list_versions(p,ds))==1
    assert not (s._project_dir(p)/'datasets'/ds/'v000002.json').exists()
    e.apply(p,ds,1,[{'row_id':row,'column':'value','value':'100'}])
    assert s.get_dataset(p,ds)['current_version']==2


def test_editor_rejects_other_project_dataset_and_history(tmp_path):
    s,p,ds,df,e=setup_cells(tmp_path)
    q=s.create_project('another')['id']
    row=e.lineage.snapshot(p,ds,1)[0]['row_id']
    with pytest.raises(KeyError):
        e.apply(q,ds,1,[{'row_id':row,'column':'note','value':'x'}])
    with pytest.raises(KeyError):
        e.history(q,ds)


def setup_matches(tmp_path):
    s=ProjectStorage(tmp_path)
    p=s.create_project('pairs')['id']
    l=pd.DataFrame({'code':['01','02'], 'score_A':[12,13], 'age':[35,38]})
    r=pd.DataFrame({'code':['01','02'], 'score_B':[14,13], 'age':[36,38]})
    dl=s.add_dataset(p,'left.csv',l.to_csv(index=False).encode(),l)['id']
    dr=s.add_dataset(p,'right.csv',r.to_csv(index=False).encode(),r)['id']
    m=ProjectMatching(s)
    fields=[{'left':'code','right':'code','kind':'exact','strict':True}]
    return s,p,dl,dr,m,fields


def test_match_preview_is_nondestructive_with_alias_and_policies(tmp_path):
    s,p,l,r,m,fields=setup_matches(tmp_path)
    before=len(s.list_datasets(p))
    result=m.preview(p,l,r,1,1,fields,[(1,1),(2,2)],
                     resolution={'score_A':'prefer_right','age':'fill_missing'},
                     compare_map={'score_A':'score_B'})
    assert result['conflict_count']==2
    assert len(result['conflicts'])==2
    assert result['conflicts'][0]['right_column'] in ('age','score_B')
    assert result['sample'].iloc[0]['score_A__итог']==14
    assert set(['score_A','score_B','score_A__итог']).issubset(result['sample'].columns)
    assert len(s.list_datasets(p))==before
    assert not m.list_runs(p)
    reviews=m.save_review(p,l,r,1,1,fields,[{'left':1,'right':1,'decision':'approved'},
                                             {'left':2,'right':2,'decision':'approved'}])
    done=m.commit(p,l,r,1,1,fields,[(1,1),(2,2)],review_id=reviews,
                  resolution={'score_A':'prefer_right','age':'fill_missing'},
                  compare_map={'score_A':'score_B'})
    assert done['conflicts']==result['conflict_count']
    assert m.list_runs(p)[0]['parameters']['compare_map']=={'score_A':'score_B'}
    assert len(s.list_datasets(p))==before+1


def test_match_preview_rejects_invalid_alias_and_conflicts(tmp_path):
    s,p,l,r,m,fields=setup_matches(tmp_path)
    with pytest.raises(ValueError,match='существовать'):
        m.preview(p,l,r,1,1,fields,[(1,1)],compare_map={'score_A':'missing'})
    with pytest.raises(ValueError,match='только'):
        m.preview(p,l,r,1,1,fields,[(1,1)],resolution={'not_in_table':'prefer_left'})
    with pytest.raises(ValueError,match='соответствие 1:1'):
        m.preview(p,l,r,1,1,fields,[(1,1),(2,1)])
    assert len(s.list_datasets(p))==2


def test_end_to_end_saved_project_reopen_analysis_and_invalidation(tmp_path):
    """Сквозной тест ядра: импорт → merge → группа → анализ → отчёт → правка → stale."""
    from core.research_manager import ResearchManager
    from core.analysis_plans import normalized_plan, run_analysis_plan

    s=ProjectStorage(tmp_path)
    p=s.create_project('Full workflow')['id']
    l=pd.DataFrame({'code':['001','002','003','004','005','006'],
                    'before':[2.,3.,5.,7.,9.,11.],
                    'after':[3.,5.,6.,8.,11.,15.]})
    r=pd.DataFrame({'code':['001','002','003','004','005','006'],
                    'group':['A','A','B','B','A','B']})
    lid=s.add_dataset(p,'measure.csv',l.to_csv(index=False).encode(),l)['id']
    rid=s.add_dataset(p,'survey.csv',r.to_csv(index=False).encode(),r)['id']
    match=ProjectMatching(s)
    fields=[{'left':'code','right':'code','kind':'exact','strict':True}]
    approved=[(i,i) for i in range(1,7)]
    review=match.save_review(p,lid,rid,1,1,fields,
        [{'left':i,'right':i,'decision':'approved'} for i in range(1,7)])
    preview=match.preview(p,lid,rid,1,1,fields,approved)
    assert preview['rows']==6
    assert len(s.list_datasets(p))==2
    match_result=match.commit(p,lid,rid,1,1,fields,approved,review_id=review)
    merged_id=match_result['result_dataset']['id']
    merged=s.load_dataset(p,merged_id)
    rm=ResearchManager(s)
    group=rm.save_group(p,merged_id,{'name':'А','source':'rows','rows':'1-3',
        'x':'before','y':'after'},1)
    plan=normalized_plan({'columns':['before','after'],
        'roles':{'before':'continuous','after':'continuous'},
        'row_filter':{'mode':'all'},'paired':True,'chart':None},merged)
    preset=rm.save_preset(p,merged_id,'Paired',plan,1)
    calculated=run_analysis_plan(merged,plan)
    assert calculated['n']==6
    item_id=rm.add_report(p,merged_id,1,{'title':'Парные измерения',
        'text':'Синтетический тест без клинических выводов',
        'analysis_spec':plan,'result_summary':{'p':float(calculated['result'].p)},
        'table':pd.DataFrame({'n':[6]}),'fig':None})
    s2=ProjectStorage(tmp_path)
    rm2=ResearchManager(s2)
    assert rm2.list_groups(p,merged_id)[0]['id']==group
    assert rm2.list_presets(p,merged_id)[0]['id']==preset
    saved=rm2.list_reports(p,merged_id,with_contents=True)[0]
    assert saved['id']==item_id and not saved['stale']
    repeat=run_analysis_plan(s2.load_dataset(p,merged_id,1),saved['analysis_spec'])
    assert repeat['result'].p==pytest.approx(saved['result_summary']['p'])
    editor=ControlledCellEditor(s2)
    row=editor.lineage.snapshot(p,merged_id,1)[0]['row_id']
    editor.apply(p,merged_id,1,[{'row_id':row,'column':'before','value':'2.25'}])
    assert rm2.list_reports(p,merged_id)[0]['stale']
    assert rm2.list_presets(p,merged_id)[0]['stale']
    assert not s2.load_dataset(p,merged_id,1).equals(s2.load_dataset(p,merged_id,2))
