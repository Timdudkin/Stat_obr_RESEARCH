"""Регрессии целостности Workspace 1.0-rc1. Никаких реальных данных."""
from __future__ import annotations

import sqlite3
import pandas as pd
import pytest

from core.identity_manager import IdentityManager
from core.project_matching import ProjectMatching
from core.project_storage import ProjectStorage
from core.research_manager import ResearchManager
from core.row_lineage import RowLineage
from core.study_manager import StudyManager
from core.workspace_backup import WorkspaceArchive
from core.workspace_health import WorkspaceDoctor


def setup(tmp_path):
    storage = ProjectStorage(tmp_path / "projects")
    project = storage.create_project("Проверка release")['id']
    left = pd.DataFrame({'id': ['001', '002'], 'score': [16, 17]})
    right = pd.DataFrame({'id': ['001', '002'], 'score': [16.0, 19.0]})
    left_id = storage.add_dataset(project, 'a.csv', left.to_csv(index=False).encode(), left)['id']
    right_id = storage.add_dataset(project, 'b.csv', right.to_csv(index=False).encode(), right)['id']
    return storage, project, left_id, right_id


def test_import_finalize_failure_rolls_back_files_and_metadata(tmp_path):
    store, pid, _, _ = setup(tmp_path)
    old_datasets = store.list_datasets(pid)
    def fail(db, new_id):
        raise sqlite3.IntegrityError("test injection")
    with pytest.raises(sqlite3.IntegrityError):
        store.add_dataset(pid, 'broken.csv', b'id\n1\n', pd.DataFrame({'id': ['1']}), finalize=fail)
    assert store.list_datasets(pid) == old_datasets
    assert WorkspaceDoctor(store).check(deep=True)['ok']
    assert len(list((store.root / pid / 'datasets').glob('*/v000001.json'))) == 2
    assert len(list((store.root / pid / 'sources').glob('*.csv'))) == 2


def test_matching_log_failure_is_atomic(tmp_path):
    store, pid, a, b = setup(tmp_path)
    matcher = ProjectMatching(store)
    with store._conn() as db:
        db.execute("""CREATE TRIGGER reject_test BEFORE INSERT ON matching_runs
                  BEGIN SELECT RAISE(ABORT, 'simulated error'); END""")
    with pytest.raises(sqlite3.IntegrityError, match='simulated error'):
        matcher.commit(pid, a, b, 1, 1,
                       [{'left': 'id', 'right': 'id', 'kind': 'exact', 'strict': True}],
                       [(1, 1), (2, 2)], cutoff=100)
    assert len(store.list_datasets(pid)) == 2
    with store._conn() as db:
        assert db.execute('SELECT COUNT(*) FROM matching_runs').fetchone()[0] == 0
    assert WorkspaceDoctor(store).check(deep=True)['ok']


def test_numeric_equivalence_is_not_a_conflict(tmp_path):
    store, pid, a, b = setup(tmp_path)
    m = ProjectMatching(store)
    view = m.preview(pid, a, b, 1, 1,
                     [{'left': 'id', 'right': 'id', 'kind': 'exact', 'strict': True}],
                     [(1, 1), (2, 2)], compare_map={'score': 'score'})
    assert view['conflict_count'] == 1  # 16 и 16.0 равны; 17 и 19.0 различны
    assert view['conflicts'][0]['left'] == 2


def test_integrity_detects_invalid_historical_version(tmp_path):
    store, pid, a, b = setup(tmp_path)
    IdentityManager(store)
    with store._conn() as db:
        db.execute('INSERT INTO identity_schemas VALUES (?,?,?,?)',
                   (a, 999, '{"patient": ["id"], "visit":[], "measurement":[]}', '2026-01-01'))
    status = WorkspaceDoctor(store).check()
    assert not status['ok']
    assert 'invalid_research_version' in [i['code'] for i in status['issues']]
    with pytest.raises(IOError, match='invalid_research_version'):
        WorkspaceArchive(store).create(tmp_path / 'should_not_backup.zip')


def test_integrity_detects_wrong_matching_source_version(tmp_path):
    store, pid, a, b = setup(tmp_path)
    match = ProjectMatching(store)
    result = match.commit(pid, a, b, 1, 1,
                          [{'left': 'id', 'right': 'id', 'kind': 'exact', 'strict': True}],
                          [(1, 1), (2, 2)], cutoff=100)
    with store._conn() as db:
        db.execute('UPDATE matching_runs SET left_version=999 WHERE id=?', (result['id'],))
    status = WorkspaceDoctor(store).check()
    assert not status['ok']
    assert 'invalid_matching_source' in [i['code'] for i in status['issues']]


def test_integrity_detects_partial_lineage(tmp_path):
    store, pid, a, b = setup(tmp_path)
    lineage = RowLineage(store)
    lineage.snapshot(pid, a)
    with store._conn() as db:
        db.execute('DELETE FROM row_lineage WHERE dataset_id=? AND version=1 AND row_position=0', (a,))
    status = WorkspaceDoctor(store).check()
    assert not status['ok']
    assert 'incomplete_row_lineage' in [i['code'] for i in status['issues']]


def test_integrity_detects_missing_study_revision(tmp_path):
    store, pid, a, b = setup(tmp_path)
    rm = ResearchManager(store)
    study_id = StudyManager(store).save(pid, a, 1,
                        {'name': 'Test', 'question': 'Is there a difference?'})
    with store._conn() as db:
        db.execute('DELETE FROM study_history WHERE study_id=?', (study_id,))
    status = WorkspaceDoctor(store).check()
    assert not status['ok']
    assert 'missing_study_revision' in [i['code'] for i in status['issues']]


def test_doctor_rejects_snapshot_from_another_dataset_even_with_matching_hash(tmp_path):
    store, pid, a, b = setup(tmp_path)
    with store._conn() as db:
        other = db.execute('SELECT path, sha256 FROM versions WHERE dataset_id=? AND number=1',
                           (b,)).fetchone()
        db.execute('UPDATE versions SET path=?, sha256=? WHERE dataset_id=? AND number=1',
                   (other['path'],other['sha256'],a))
    report = WorkspaceDoctor(store).check()
    assert not report['ok']
    assert 'misplaced_snapshot' in [x['code'] for x in report['issues']]


def test_doctor_rejects_source_from_another_project_even_with_matching_hash(tmp_path):
    store, pid, a, b = setup(tmp_path)
    other = store.create_project('Другое исследование')['id']
    src = store.load_source_bytes(pid, a)
    df = store.load_dataset(pid, a)
    other_id = store.add_dataset(other, 'copy.csv', src, df)['id']
    path = store.get_dataset(other,other_id)['source_path']
    with store._conn() as db:
        db.execute('UPDATE datasets SET source_path=? WHERE id=?', (path,a))
    report = WorkspaceDoctor(store).check()
    assert not report['ok']
    assert 'misplaced_source' in [x['code'] for x in report['issues']]


def test_full_project_smoke_roundtrip():
    from tools.smoke_full_project import run
    summary = run()
    assert summary['success'] and summary['paired_records'] == 36
    assert summary['patients'] == 12 and summary['visits'] == 3
    assert summary['backup_recovery'] == 'passed'
