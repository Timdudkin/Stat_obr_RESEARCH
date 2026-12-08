"""V0.5: synthetic non-personal data, backward compatibility and data provenance."""
import pandas as pd
import pytest

from core.project_storage import ProjectStorage, ConflictError
from core.project_matching import ProjectMatching
from core.row_lineage import RowLineage


def setup(tmp_path):
    storage=ProjectStorage(tmp_path)
    project=storage.create_project('Testing')['id']
    left=pd.DataFrame({'code':['001','002','003'], 'age':[40,50,60], 'flag':[1,0,1]})
    right=pd.DataFrame({'code':['001','002','003'], 'age':[41,50,60], 'notes':['a','b','c']})
    lid=storage.add_dataset(project,'a.csv',left.to_csv(index=False).encode(),left)['id']
    rid=storage.add_dataset(project,'b.csv',right.to_csv(index=False).encode(),right)['id']
    matching=ProjectMatching(storage)
    fields=[{'left':'code','right':'code','kind':'exact','strict':True}]
    return storage,project,lid,rid,left,right,matching,fields


def test_lineage_reorder_drop_add_and_restart(tmp_path):
    s,p,l,r,df,_,_,_=setup(tmp_path)
    m=RowLineage(s)
    init=m.snapshot(p,l,1)
    new=pd.concat([df.iloc[[2,0]],pd.DataFrame({'code':['004'],'age':[30], 'flag':[0]})],ignore_index=True)
    s.commit_dataset(p,l,new,'reorder + add',1)
    after=m.snapshot(p,l,2)
    assert [after[0]['row_id'],after[1]['row_id']] == [init[2]['row_id'],init[0]['row_id']]
    assert after[2]['row_id'] not in {x['row_id'] for x in init}
    assert [r['status'] for r in after]==['preserved','preserved','new_or_modified']
    assert m.compare(p,l,1,2)['disappeared_or_modified']==1
    assert RowLineage(ProjectStorage(tmp_path)).snapshot(p,l,2)==after


def test_lineage_mutated_cell_and_duplicate_ambiguity(tmp_path):
    s,p,l,r,df,_,_,_=setup(tmp_path)
    m=RowLineage(s)
    before=m.snapshot(p,l,1)
    changed=df.copy(); changed.loc[0,'flag']=0
    s.commit_dataset(p,l,changed,'edited',1)
    assert m.snapshot(p,l,2)[0]['row_id']!=before[0]['row_id']
    copies=changed.iloc[[0,0,2]].reset_index(drop=True)
    s.commit_dataset(p,l,copies,'duplicates',2)
    data=m.snapshot(p,l,3)
    assert data[0]['status']==data[1]['status']=='duplicate_ambiguous'
    assert data[0]['row_id']!=data[1]['row_id']
    assert data[2]['row_id']==m.snapshot(p,l,2)[2]['row_id']


def test_lineage_rejects_cross_project_and_invalid_versions(tmp_path):
    s,p,l,_,df,_,_,_=setup(tmp_path)
    other=s.create_project('Other')['id']
    m=RowLineage(s)
    with pytest.raises(KeyError):m.snapshot(other,l)
    with pytest.raises(KeyError):m.snapshot(p,l,5)
    with pytest.raises(ValueError):m.compare(p,l,1,1)


def test_reviews_persist_rejections_and_restore(tmp_path):
    s,p,l,r,_,_,m,fields=setup(tmp_path)
    decisions=[{'left':1,'right':1,'decision':'approved'},
               {'left':2,'right':2,'decision':'rejected'}]
    review_id=m.save_review(p,l,r,1,1,fields,decisions,cutoff=90)
    again=ProjectMatching(ProjectStorage(tmp_path))
    record=again.reviews.get(p,review_id)
    assert record['decisions']==decisions
    assert len(again.reviews.list(p))==1
    with pytest.raises(ValueError,match='актуальные подтверждения'):
        again.commit(p,l,r,1,1,fields,[(1,1),(2,2)],cutoff=90,review_id=review_id)
    with pytest.raises(ValueError,match='другим настройкам'):
        again.commit(p,l,r,1,1,fields,[(1,1)],cutoff=80,review_id=review_id)
    assert len(s.list_datasets(p))==2
    other=s.create_project('Other')['id']
    with pytest.raises(KeyError):again.reviews.get(other,review_id)


def test_revising_review_preserves_original_decisions(tmp_path):
    s,p,l,r,_,_,m,fields=setup(tmp_path)
    first=m.save_review(p,l,r,1,1,fields,[{'left':1,'right':1,'decision':'approved'}],cutoff=90)
    second=m.save_review(p,l,r,1,1,fields,[{'left':1,'right':1,'decision':'rejected'}],
                         cutoff=90,review_id=first)
    assert first!=second
    assert m.reviews.get(p,first)['decisions'][0]['decision']=='approved'
    assert m.reviews.get(p,second)['decisions'][0]['decision']=='rejected'
    assert m.reviews.get(p,second)['supersedes_review_id']==first


def test_reviews_disallow_conflicts_and_mismatched_candidates(tmp_path):
    s,p,l,r,_,_,m,fields=setup(tmp_path)
    with pytest.raises(ValueError,match='1:1'):
        m.reviews.validate_decisions([{'left':1,'right':1,'decision':'approved'},
                                      {'left':2,'right':1,'decision':'approved'}],
             pd.DataFrame({'Строка 1':[1,2],'Строка 2':[1,1]}),3,3)
    with pytest.raises(ValueError,match='актуальных кандидатов'):
        m.save_review(p,l,r,1,1,fields,[{'left':1,'right':2,'decision':'rejected'}],cutoff=80)
    with pytest.raises(ValueError,match='Дублирующееся'):
        m.save_review(p,l,r,1,1,fields,[{'left':1,'right':1,'decision':'approved'},
                                       {'left':1,'right':1,'decision':'rejected'}],cutoff=90)
    with pytest.raises(ValueError,match='целыми'):
        m.save_review(p,l,r,1,1,fields,[{'left':True,'right':1,'decision':'approved'}],cutoff=90)


def test_commit_tracks_conflicts_without_destroying_sources(tmp_path):
    s,p,l,r,left,right,m,fields=setup(tmp_path)
    review=m.save_review(p,l,r,1,1,fields,[{'left':1,'right':1,'decision':'approved'},
                                           {'left':2,'right':2,'decision':'rejected'}],cutoff=90)
    result=m.commit(p,l,r,1,1,fields,[(1,1)],cutoff=90,review_id=review,
                    resolution={'age':'prefer_right'})
    merged=s.load_dataset(p,result['result_dataset']['id'])
    assert merged.loc[0,'age']==40
    assert merged.loc[0,'age__таблица2']==41
    assert merged.loc[0,'age__итог']==41
    assert result['conflicts']==1
    log=m.list_runs(p)[0]
    assert log['review_id']==review
    assert log['conflicts'][0]['left_value']=='40'
    assert float(log['conflicts'][0]['right_value'])==41
    assert s.load_dataset(p,l).equals(left) and s.load_dataset(p,r).equals(right)


def test_fill_missing_and_stale_review(tmp_path):
    s,p,l,r,left,right,m,fields=setup(tmp_path)
    rid=m.save_review(p,l,r,1,1,fields,[{'left':1,'right':1,'decision':'approved'}],cutoff=90)
    new=left.copy();new.loc[0,'age']=None
    s.commit_dataset(p,l,new,'new',1)
    with pytest.raises(ConflictError):m.save_review(p,l,r,1,1,fields,[{'left':1,'right':1,'decision':'approved'}],cutoff=90,review_id=rid)
    with pytest.raises(ConflictError):m.commit(p,l,r,1,1,fields,[(1,1)],cutoff=90,review_id=rid)
    new_review=m.save_review(p,l,r,2,1,fields,[{'left':1,'right':1,'decision':'approved'}],cutoff=90)
    res=m.commit(p,l,r,2,1,fields,[(1,1)],cutoff=90,review_id=new_review,
                 resolution={'age':'fill_missing'})
    out=s.load_dataset(p,res['result_dataset']['id'])
    assert out.loc[0,'age__итог']==41


def test_matching_schema_migrates_from_workspace04(tmp_path):
    s,p,l,r,_,_,m,fields=setup(tmp_path)
    saved=m.commit(p,l,r,1,1,fields,[(1,1)])
    with s._conn() as db:
        db.execute('ALTER TABLE matching_runs RENAME TO matching_runs_new')
        db.execute('''CREATE TABLE matching_runs (
            id TEXT PRIMARY KEY,project_id TEXT NOT NULL,
            left_dataset_id TEXT NOT NULL,left_version INTEGER NOT NULL,
            right_dataset_id TEXT NOT NULL,right_version INTEGER NOT NULL,
            result_dataset_id TEXT NOT NULL UNIQUE,parameters_json TEXT NOT NULL,
            pairs_json TEXT NOT NULL,created_at TEXT NOT NULL)''')
        db.execute('''INSERT INTO matching_runs
             SELECT id,project_id,left_dataset_id,left_version,right_dataset_id,right_version,
             result_dataset_id,parameters_json,pairs_json,created_at FROM matching_runs_new''')
        db.execute('DROP TABLE matching_runs_new')
    migrated=ProjectMatching(ProjectStorage(tmp_path))
    logs=migrated.list_runs(p)
    assert logs[0]['review_id'] is None and logs[0]['conflicts']==[]
    assert logs[0]['result_dataset_id']==saved['result_dataset']['id']
