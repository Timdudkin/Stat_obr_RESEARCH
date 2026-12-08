"""Сквозная офлайн-проверка Workspace: 2 CSV → review → merge → ID →
3 визита → группа + отчёт + карточка → редактирование → backup → restore.

Все данные синтетические. Не требует Streamlit или доступа в интернет.
Запуск: python -m tools.smoke_full_project
"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile

import pandas as pd

from core.cell_editor import ControlledCellEditor
from core.identity_manager import IdentityManager
from core.project_matching import ProjectMatching
from core.project_storage import ProjectStorage
from core.repeated_visits_manager import RepeatedVisitsManager
from core.research_manager import ResearchManager
from core.study_manager import StudyManager
from core.workspace_backup import WorkspaceArchive
from core.workspace_health import WorkspaceDoctor


def run() -> dict:
    with tempfile.TemporaryDirectory(prefix='stobr_full_rc_') as d:
        root = Path(d)
        store = ProjectStorage(root / 'workspace')
        pid = store.create_project('Исследование: синтетические 3 визита')['id']
        left_records, right_records = [], []
        for i in range(12):
            for v in range(1, 4):
                rec = f'{i:03d}-{v}'
                left_records.append({'record_id':rec, 'patient':f'{i:03d}',
                                     'visit':f'V{v}', 'measurement':rec,
                                     'score':float(8 + i*.25 + v*(.6+(i%3)*.2))})
                right_records.append({'record_id':rec, 'stratum':'A' if i < 6 else 'B',
                                      'baseline_age': 30+i})
        left = pd.DataFrame(left_records)
        right = pd.DataFrame(right_records)
        a=store.add_dataset(pid,'measurements.csv',left.to_csv(index=False).encode(),left)['id']
        b=store.add_dataset(pid,'metadata.csv',right.to_csv(index=False).encode(),right)['id']
        match=ProjectMatching(store)
        fields=[{'left':'record_id','right':'record_id','kind':'exact','strict':True}]
        candidates=match.candidates(pid,a,b,1,1,fields,cutoff=100,top_n=1)
        pairs=list(zip(candidates['Строка 1'].astype(int).tolist(),
                       candidates['Строка 2'].astype(int).tolist()))
        assert len(pairs)==36
        review_id=match.save_review(pid,a,b,1,1,fields,
                                    [{'left':i,'right':j,'decision':'approved'} for i,j in pairs],
                                    cutoff=100,top_n=1)
        preview=match.preview(pid,a,b,1,1,fields,pairs)
        assert preview['rows']==36
        merged=match.commit(pid,a,b,1,1,fields,pairs,cutoff=100,top_n=1,review_id=review_id)
        ds=merged['result_dataset']['id']
        version=merged['result_dataset']['current_version']
        assert version==1
        identity={'patient':['patient'],'visit':['visit'],'measurement':['measurement']}
        IdentityManager(store).save(pid,ds,identity,version)
        rv=RepeatedVisitsManager(store)
        rid=rv.save(pid,ds,1,{'method':'friedman','outcome':'score',
                              'visits':[['V1'],['V2'],['V3']],'posthoc':True})
        assert rv.replay(pid,ds,rid)['reproduced']
        rm=ResearchManager(store)
        gid=rm.save_group(pid,ds,{'name':'Страта А','source':'conditions',
                            'conditions':[{'column':'stratum','operator':'eq','value':'A'}],
                            'join':'and','x':'baseline_age','y':'score'},1)
        result=rv.list(pid,ds)[0]['result']
        report_id=rm.add_report(pid,ds,1,{'title':'3 визита: статистика Фридмана',
                                         'text':'Синтетическая проверка без клинических выводов',
                                         'fig':None,
                                         'table':pd.DataFrame({'n':[result['n_complete_patients']],
                                                               'p':[result['p']]}),
                                         'result_summary':{'p':result['p']}})
        sid=StudyManager(store).save(pid,ds,1,{'name':'Изменение по визитам',
                        'question':'Изменяются ли измерения между тремя визитами?',
                        'design':'repeated','repeated_ids':[rid],
                        'group_ids':[gid], 'report_ids':[report_id]})
        # После правки первоначальные результаты должны стать устаревшими,
        # но оставаться воспроизводимыми на исторической версии.
        editor=ControlledCellEditor(store)
        old_id=editor.lineage.snapshot(pid,ds,1)[0]['row_id']
        edit=editor.apply(pid,ds,1,[{'row_id':old_id,'column':'score','value':'9.5'}])
        assert edit['version']==2
        assert rv.list(pid,ds)[0]['stale']
        assert StudyManager(store).list(pid,ds)[0]['stale']
        assert rv.replay(pid,ds,rid)['reproduced']
        assert WorkspaceDoctor(store).check(deep=True)['ok']
        backup=root/'verified_backup.zip'
        WorkspaceArchive(store).create(backup)
        WorkspaceArchive.restore(backup,root/'restored')
        restored=ProjectStorage(root/'restored')
        assert WorkspaceDoctor(restored).check(deep=True)['ok']
        assert len(restored.list_datasets(pid))==3
        assert len(ProjectMatching(restored).list_runs(pid))==1
        assert len(ResearchManager(restored).list_reports(pid,ds))==1
        assert StudyManager(restored).list(pid,ds)[0]['id']==sid
        assert RepeatedVisitsManager(restored).replay(pid,ds,rid)['reproduced']
        assert len(ControlledCellEditor(restored).history(pid,ds))==1
        assert restored.load_dataset(pid,ds,1).loc[0,'score']!=restored.load_dataset(pid,ds,2).loc[0,'score']
        return {'success':True,'input_datasets':2,'result_datasets':1,
                'paired_records':len(pairs),'patients':result['n_complete_patients'],
                'visits':result['n_visits'], 'saved_reports':1,
                'saved_studies':1,'historical_replay':True,
                'integrity_check':'passed','backup_recovery':'passed'}


def main() -> None:
    print(json.dumps(run(),ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
