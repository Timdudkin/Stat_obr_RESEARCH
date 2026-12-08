"""Самодостаточная проверка ядра Workspace 0.8 без браузера и внешних данных.

Запуск из папки проекта: python -m tools.smoke_longitudinal
"""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from core.identity_manager import IdentityManager
from core.longitudinal_manager import LongitudinalManager
from core.project_storage import ProjectStorage
from core.study_manager import StudyManager
from core.workspace_backup import WorkspaceArchive


def main() -> None:
    source = Path(__file__).resolve().parents[1] / 'examples' / 'demo_repeated_visits.csv'
    df = pd.read_csv(source, dtype={'patient_id':'string', 'visit':'string','measurement_id':'string'})
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        storage = ProjectStorage(root / 'projects')
        project = storage.create_project('Synthetic sample')['id']
        dataset = storage.add_dataset(project, source.name, source.read_bytes(), df)['id']
        IdentityManager(storage).save(project, dataset, {'patient':['patient_id'], 'visit':['visit'],
                                                          'measurement':['measurement_id']}, 1)
        lm = LongitudinalManager(storage)
        spec = {'outcome':'score','baseline':['До'],'followup':['После'],'method':'paired_t'}
        run = lm.save(project, dataset, 1, spec)
        study = StudyManager(storage).save(project, dataset, 1, {
            'name':'Повторные измерения','question':'Изменился ли score?',
            'design':'repeated','longitudinal_ids':[run]})
        backup = root / 'backup.zip'
        WorkspaceArchive(storage).create(backup)
        dest = root / 'restored'
        WorkspaceArchive.restore(backup, dest)
        lm2 = LongitudinalManager(ProjectStorage(dest))
        result = lm2.replay(project, dataset, run)
        assert result['reproduced']
        assert result['result']['n_complete_pairs'] == 12
        print('OK: 12 paired patients, run', run[:8], 'study', study[:8], 'backup restored')


if __name__ == '__main__':
    main()
