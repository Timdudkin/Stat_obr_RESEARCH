"""V0.4: только синтетические таблицы; без веб-интерфейса и ПД."""
import pandas as pd
import pytest

from core.project_storage import ProjectStorage, ConflictError
from core.identity_manager import IdentityManager, ID_COLUMNS
from core.group_membership import freeze_group, identity_frame, verify_fixed_group
from core.project_matching import ProjectMatching
from core.research_manager import ResearchManager
from core.study_manager import StudyManager
from modules.group_builder import group_mask


def sample(tmp_path):
    s=ProjectStorage(tmp_path)
    p=s.create_project('Проект')
    pid=p['id']
    df=pd.DataFrame({'patient':['001','001','002'],'visit':['A','A','A'],
                     'measurement':[1,2,1],'X':[4.0,5.0,6.0],'Y':[5.0,7.0,9.0]})
    d=s.add_dataset(pid,'left.csv',df.to_csv(index=False).encode(),df)
    return s,pid,d['id'],df


def test_fixed_group_reorders_and_uses_ids(tmp_path):
    s,p,d,df=sample(tmp_path)
    im=IdentityManager(s)
    keys={'patient':['patient'],'visit':['visit'],'measurement':['measurement']}
    im.save(p,d,keys,1)
    spec={'source':'rows','name':'Первая и третья','rows':'1,3','x':'X','y':'Y'}
    fixed=freeze_group(im,p,d,spec)
    assert fixed['source']=='ids' and len(fixed['member_ids'])==2
    rm=ResearchManager(s)
    gid=rm.save_group(p,d,fixed,1)
    current=im.export_with_ids(p,d)
    assert group_mask(current,fixed,len(current)).tolist()==[True,False,True]
    shuffled=df.iloc[[2,0,1]].reset_index(drop=True)
    s.commit_dataset(p,d,shuffled,'Перестановка',1)
    with pytest.raises(ConflictError):
        identity_frame(im,p,d)
    im.save(p,d,keys,2)
    assert verify_fixed_group(im,p,d,fixed)['ready']
    rm.save_group(p,d,fixed,2,group_id=gid)
    again=im.export_with_ids(p,d)
    mask=group_mask(again,rm.list_groups(p,d)[0]['spec'],len(again))
    assert mask.tolist()==[True,True,False]  # члены прежней группы, не позиции
    pd.testing.assert_frame_equal(df,s.load_dataset(p,d,1))


def test_fixed_group_blocks_missing_unique_and_unverified(tmp_path):
    s,p,d,df=sample(tmp_path)
    im=IdentityManager(s)
    spec={'source':'conditions','name':'X>4','conditions':[{'column':'X','operator':'between','lower':'4.1','upper':'8'}],
          'x':'X','y':'Y'}
    with pytest.raises(ConflictError):
        freeze_group(im,p,d,spec)
    im.save(p,d,{'patient':['patient'],'visit':[],'measurement':[]},1)
    with pytest.raises(ValueError, match='уникальный ключ'):
        freeze_group(im,p,d,spec)
    im.save(p,d,{'patient':['patient'],'visit':['visit'],'measurement':['measurement']},1)
    fixed=freeze_group(im,p,d,spec)
    changed=df.iloc[:2].copy()
    s.commit_dataset(p,d,changed,'Удалена строка третьего',1)
    im.save(p,d,{'patient':['patient'],'visit':['visit'],'measurement':['measurement']},2)
    assert not verify_fixed_group(im,p,d,fixed)['ready']
    assert verify_fixed_group(im,p,d,fixed)['missing']==1


def test_fixed_group_rejects_tampered_spec(tmp_path):
    s,p,d,df=sample(tmp_path)
    im=IdentityManager(s)
    im.save(p,d,{'patient':['patient'],'visit':['visit'],'measurement':['measurement']},1)
    fixed=freeze_group(im,p,d,{'source':'rows','name':'A','rows':'1','x':'X','y':'Y'})
    fixed['member_ids']=[fixed['member_ids'][0]]*2
    with pytest.raises(ValueError):
        group_mask(im.export_with_ids(p,d),fixed,len(df))


def test_project_match_confirmed_and_history(tmp_path):
    s,p,d,df=sample(tmp_path)
    right=pd.DataFrame({'patient':['001','002','003'], 'measurement':[1,1,5], 'Z':[10,20,30]})
    r=s.add_dataset(p,'right.csv',right.to_csv(index=False).encode(),right)
    mm=ProjectMatching(s)
    fields=[{'left':'patient','right':'patient','kind':'exact','strict':True},
            {'left':'measurement','right':'measurement','kind':'exact','strict':True}]
    c=mm.candidates(p,d,r['id'],1,1,fields,cutoff=90)
    assert (1,1) in set(zip(c['Строка 1'],c['Строка 2']))
    saved=mm.commit(p,d,r['id'],1,1,fields,[(1,1),(3,2)],mode='columns',cutoff=90)
    out=s.load_dataset(p,saved['result_dataset']['id'])
    assert out['Z'].tolist()[0]==10 and out['Z'].tolist()[2]==20
    assert s.load_dataset(p,d).equals(df)
    runs=ProjectMatching(ProjectStorage(tmp_path)).list_runs(p)
    assert runs[0]['pairs']==[[1,1],[3,2]] and runs[0]['result_dataset_id']==saved['result_dataset']['id']
    assert len(s.list_datasets(p))==3


def test_project_matching_refuses_conflicts_stale_and_cross_project(tmp_path):
    s,p,d,df=sample(tmp_path)
    right=pd.DataFrame({'patient':['001','002'],'Z':[10,20]})
    r=s.add_dataset(p,'r.csv',right.to_csv(index=False).encode(),right)
    mm=ProjectMatching(s)
    fields=[{'left':'patient','right':'patient','kind':'exact','strict':True}]
    with pytest.raises(ValueError,match='1:1'):
        mm.commit(p,d,r['id'],1,1,fields,[(1,1),(2,1)])
    with pytest.raises(ValueError,match='вне списка'):
        mm.commit(p,d,r['id'],1,1,fields,[(1,2)])
    p2=s.create_project('Чужой')['id']
    with pytest.raises(KeyError):
        mm.candidates(p2,d,r['id'],1,1,fields)
    s.commit_dataset(p,d,df.copy(),'Уточнение',1)
    with pytest.raises(ConflictError):
        mm.commit(p,d,r['id'],1,1,fields,[(1,1)])


def test_study_linking_revisions_stale_and_reopen(tmp_path):
    s,p,d,df=sample(tmp_path)
    rm=ResearchManager(s)
    sid=rm.save_group(p,d,{'name':'A','source':'rows','rows':'1,2','x':'X','y':'Y'},1)
    plan={'columns':['X','Y'],'roles':{},'schema_version':2,'row_filter':{'mode':'all'},
          'paired':False,'chart':None,'test_mode':'auto','alpha':0.05}
    preset=rm.save_preset(p,d,'Различия',plan,1)
    report=rm.add_report(p,d,1,{'title':'Тест','text':'синтетика','fig':None,'table':None,'posthoc':None,'subset':None})
    studies=StudyManager(s)
    spec={'name':'Вопрос','question':'Есть ли связь?','design':'exploratory','hypothesis':'Связь есть',
          'group_ids':[sid], 'preset_ids':[preset], 'report_ids':[report]}
    hid=studies.save(p,d,1,spec)
    assert studies.list(p,d)[0]['revision']==1
    spec['notes']='Не причинность'
    studies.save(p,d,1,spec,study_id=hid)
    assert len(StudyManager(ProjectStorage(tmp_path)).history(p,d,hid))==2
    assert studies.list(p,d)[0]['spec']['notes']=='Не причинность'
    p2=s.create_project('Другое')['id']
    with pytest.raises(KeyError):
        studies.list(p2,d)
    s.commit_dataset(p,d,df.copy(),'Новое',1)
    assert studies.list(p,d)[0]['stale']
    with pytest.raises(ConflictError):
        studies.save(p,d,1,spec,study_id=hid)
    spec['group_ids']=[]
    with pytest.raises(ValueError,match='другой версии'):
        studies.save(p,d,2,spec)


def test_group_revisions_capture_pre_freeze_and_deletion(tmp_path):
    s,p,d,df=sample(tmp_path)
    rm=ResearchManager(s)
    spec={'name':'Строки 1 и 3','source':'rows','rows':'1,3','x':'X','y':'Y'}
    gid=rm.save_group(p,d,spec,1)
    im=IdentityManager(s)
    im.save(p,d,{'patient':['patient'],'visit':['visit'],'measurement':['measurement']},1)
    rm.save_group(p,d,freeze_group(im,p,d,spec),1,group_id=gid)
    old=ResearchManager(ProjectStorage(tmp_path)).group_history(p,d,gid)
    assert len(old)==2 and old[0]['spec']['source']=='ids' and old[1]['spec']['source']=='rows'
    rm.delete_group(p,d,gid)
    assert rm.list_groups(p,d)==[]
    history=rm.group_history(p,d,gid)
    assert [x['action'] for x in history]==['delete','save','save']
    assert history[-1]['spec']['rows']=='1,3'


def test_migration_preserves_v03_group_definitions(tmp_path):
    s,p,d,df=sample(tmp_path)
    manager=ResearchManager(s)
    gid=manager.save_group(p,d,{'name':'Старая','source':'rows','rows':'1','x':'X','y':'Y'},1)
    # Имитируем базу 0.3: нет таблицы ревизий (старые группы остаются).
    with s._conn() as db:
        db.execute('DROP TABLE research_group_revisions')
    migrated=ResearchManager(ProjectStorage(tmp_path))
    history=migrated.group_history(p,d,gid)
    assert len(history)==1 and history[0]['action']=='baseline'
    assert history[0]['spec']['name']=='Старая'
    assert len(ResearchManager(ProjectStorage(tmp_path)).group_history(p,d,gid))==1


def test_study_stale_when_group_changes_without_dataset_change(tmp_path):
    s,p,d,df=sample(tmp_path)
    rm=ResearchManager(s)
    gid=rm.save_group(p,d,{'name':'A','source':'rows','rows':'1,2','x':'X','y':'Y'},1)
    sm=StudyManager(s)
    sid=sm.save(p,d,1,{'name':'Гипотеза','question':'Вопрос', 'group_ids':[gid]})
    assert not sm.list(p,d)[0]['stale']
    rm.save_group(p,d,{'name':'A','source':'rows','rows':'2,3','x':'X','y':'Y'},1,group_id=gid)
    item=sm.list(p,d)[0]
    assert item['stale'] and item['dependencies_changed']
    assert item['spec']['group_revisions'][gid]==1
    # Новый save является явным переподтверждением обновленного состава
    sm.save(p,d,1,{'name':'Гипотеза','question':'Вопрос', 'group_ids':[gid]},study_id=sid)
    assert not sm.list(p,d)[0]['stale']


def test_study_stale_when_report_deleted(tmp_path):
    s,p,d,df=sample(tmp_path)
    rm=ResearchManager(s)
    rid=rm.add_report(p,d,1,{'title':'Отчёт','text':'Синтетика','fig':None,'table':None,'posthoc':None,'subset':None})
    sm=StudyManager(s)
    sid=sm.save(p,d,1,{'name':'Задача','question':'Проверка', 'report_ids':[rid]})
    assert not sm.list(p,d)[0]['stale']
    rm.delete_report(p,d,rid)
    assert sm.list(p,d)[0]['dependencies_changed']
