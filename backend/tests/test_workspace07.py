"""Workspace 0.7: проверка целостности, резервное копирование и сквозное восстановление."""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import zipfile

import pandas as pd
import pytest

from core.project_storage import ProjectStorage
from core.workspace_health import WorkspaceDoctor
from core.workspace_backup import WorkspaceArchive
from core.identity_manager import IdentityManager
from core.research_manager import ResearchManager
from core.cell_editor import ControlledCellEditor
from core.row_lineage import RowLineage
from core.study_manager import StudyManager
from core.analysis_plans import normalized_plan, run_analysis_plan


def sample(tmp_path):
    store = ProjectStorage(tmp_path / 'projects')
    project = store.create_project('Базовый проект', 'Синтетические данные')['id']
    frame = pd.DataFrame({'participant': ['001', '002', '003', '004', '005', '006'],
                          'visit': ['v1'] * 6, 'measure': ['m1'] * 6,
                          'a': [1., 2., 3., 4., 5., 6.],
                          'b': [2., 4., 4., 8., 9., 10.]})
    raw = frame.to_csv(index=False).encode('utf-8')
    ds = store.add_dataset(project, 'patients.csv', raw, frame)['id']
    return store, project, ds, frame


def test_health_check_healthy_and_deep(tmp_path):
    s, p, d, df = sample(tmp_path)
    RowLineage(s).snapshot(p, d, 1)
    report = WorkspaceDoctor(s).check(deep=True)
    assert report['ok'], report['issues']
    assert report['stats']['projects'] == 1
    assert report['stats']['datasets'] == 1
    assert report['stats']['versions'] == 1
    assert report['stats']['verified_files'] == 2
    assert report['stats']['deep_checked_versions'] == 1


def test_integrity_detects_corrupt_snapshot_and_blocks_backup(tmp_path):
    s, p, d, df = sample(tmp_path)
    v = s.list_versions(p, d)[0]
    path = s.root / v['path']
    path.write_bytes(path.read_bytes() + b'x')
    report = WorkspaceDoctor(s).check()
    assert not report['ok'] and 'checksum_mismatch' in [x['code'] for x in report['issues']]
    with pytest.raises(IOError, match='checksum_mismatch'):
        WorkspaceArchive(s).create(tmp_path / 'copy.zip')
    assert not (tmp_path / 'copy.zip').exists()


def test_health_detects_missing_source_and_orphan_without_deleting(tmp_path):
    s, p, d, df = sample(tmp_path)
    orphan = s.root / p / 'datasets' / d / 'v999999.json'
    orphan.write_text('left from crash', encoding='utf-8')
    report = WorkspaceDoctor(s).check()
    assert report['ok']
    assert any(x['code'] == 'orphan_file' and x['severity'] == 'warning' for x in report['issues'])
    assert orphan.exists()
    (s.root / s.get_dataset(p, d)['source_path']).unlink()
    report = WorkspaceDoctor(s).check()
    assert not report['ok']
    assert any(x['code'] == 'missing_file' for x in report['issues'])
    assert orphan.exists()  # никакого удаления или ремонта без подтверждения


def test_missing_identity_secret_blocks_backup(tmp_path):
    s, p, d, df = sample(tmp_path)
    identities = IdentityManager(s)
    identities.save(p, d, {'patient': ['participant'], 'visit': ['visit'],
                           'measurement': ['measure']}, 1)
    (s.root / p / '.identity_key').unlink()
    report = WorkspaceDoctor(s).check()
    assert not report['ok']
    assert any(x['code'] == 'missing_identity_secret' for x in report['issues'])
    with pytest.raises(IOError, match='missing_identity_secret'):
        WorkspaceArchive(s).create(tmp_path / 'should_not_exist.zip')


def test_backup_restore_reopens_research_ids_history_and_results(tmp_path):
    """Импорт → ключи → редактирование → группа → статистика → отчёт → backup → restore."""
    s, p, d, df = sample(tmp_path)
    ids = IdentityManager(s)
    ids.save(p, d, {'patient': ['participant'], 'visit': ['visit'], 'measurement': ['measure']}, 1)
    original_keys = ids.export_with_ids(p, d)['__stobr_measurement_id'].tolist()
    assert len(set(original_keys)) == len(df)
    rm = ResearchManager(s)
    group = rm.save_group(p, d, {'name': 'Строки 1-3', 'source': 'rows', 'rows': '1-3',
                                  'x': 'a', 'y': 'b'}, 1)
    plan = normalized_plan({'columns': ['a', 'b'], 'roles': {'a': 'continuous', 'b': 'continuous'},
                            'paired': True, 'row_filter': {'mode': 'all'}}, df)
    calc = run_analysis_plan(df, plan)
    report_id = rm.add_report(p, d, 1, {'title': 'Проверка', 'text': 'Синтетическое исследование',
                        'fig': None, 'table': pd.DataFrame({'n': [len(df)]}),
                        'analysis_spec': plan, 'result_summary': {'p': float(calc['result'].p)}})
    study_id = StudyManager(s).save(p, d, 1, {'name': 'Гипотеза 1', 'question': 'Есть ли разница?',
                                               'group_ids': [group], 'report_ids': [report_id]})
    editor = ControlledCellEditor(s)
    rid = editor.lineage.snapshot(p, d, 1)[0]['row_id']
    editor.apply(p, d, 1, [{'row_id': rid, 'column': 'a', 'value': '1.25'}])
    assert WorkspaceDoctor(s).check(deep=True)['ok']
    archive = tmp_path / 'backup.zip'
    saved = WorkspaceArchive(s).create(archive)
    assert saved['projects'] == 1 and archive.is_file() and not saved['encrypted']
    # Проверяем не только таблицы, но и все метаданные и секрет ключей.
    restored = tmp_path / 'recovered'
    result = WorkspaceArchive.restore(archive, restored)
    assert result['verified'] and result['projects'] == 1
    opened = ProjectStorage(restored)
    assert WorkspaceDoctor(opened).check(deep=True)['ok']
    assert opened.load_dataset(p, d, 1).equals(df)
    assert opened.load_dataset(p, d, 2).loc[0, 'a'] == 1.25
    # Для сохранённой версии 1 ключи восстанавливаются с тем же секретом;
    # схема становится stale после исправления таблицы, но НЕ теряется.
    assert (restored / p / '.identity_key').read_bytes() == (s.root / p / '.identity_key').read_bytes()
    assert IdentityManager(opened).get(p, d)['stale']
    assert ResearchManager(opened).list_groups(p, d)[0]['id'] == group
    saved_report = ResearchManager(opened).list_reports(p, d, with_contents=True)[0]
    assert saved_report['stale']
    replay = run_analysis_plan(opened.load_dataset(p, d, 1), saved_report['analysis_spec'])
    assert replay['result'].p == pytest.approx(saved_report['result_summary']['p'])
    assert StudyManager(opened).list(p, d)[0]['id'] == study_id
    assert ControlledCellEditor(opened).history(p, d)[0]['row_id'] == rid
    with pytest.raises(FileExistsError):
        WorkspaceArchive.restore(archive, restored)
    with pytest.raises(FileExistsError):
        WorkspaceArchive(s).create(archive)


def test_backup_restores_empty_project(tmp_path):
    s = ProjectStorage(tmp_path / 'projects')
    p = s.create_project('Пустой проект')['id']
    archive = tmp_path / 'b.zip'
    WorkspaceArchive(s).create(archive)
    result = WorkspaceArchive.restore(archive, tmp_path / 'new_root')
    assert result['projects'] == 1
    assert ProjectStorage(tmp_path / 'new_root').get_project(p)['name'] == 'Пустой проект'


def test_restore_rejects_zip_slip_and_unexpected_entries(tmp_path):
    s, p, d, df = sample(tmp_path)
    archive = tmp_path / 'good.zip'
    WorkspaceArchive(s).create(archive)
    forged = tmp_path / 'bad.zip'
    with zipfile.ZipFile(archive) as read, zipfile.ZipFile(forged, 'w') as write:
        for item in read.infolist():
            write.writestr(item, read.read(item.filename))
        write.writestr('../outside.txt', 'exploit')
    with pytest.raises(ValueError, match='Путь|структур|манифест'):
        WorkspaceArchive.restore(forged, tmp_path / 'should_not_exist')
    assert not (tmp_path / 'outside.txt').exists()
    assert not (tmp_path / 'should_not_exist').exists()


def test_restore_detects_modified_manifest_or_payload(tmp_path):
    s, p, d, df = sample(tmp_path)
    archive = tmp_path / 'good.zip'
    WorkspaceArchive(s).create(archive)
    altered = tmp_path / 'bad_payload.zip'
    with zipfile.ZipFile(archive) as read, zipfile.ZipFile(altered, 'w') as write:
        for member in read.infolist():
            data = read.read(member.filename)
            if member.filename.endswith('.csv'):
                data = data.replace(b'001', b'999')
            write.writestr(member.filename, data)
    with pytest.raises(IOError, match='Контрольная сумма'):
        WorkspaceArchive.restore(altered, tmp_path / 'new_empty')
    assert not (tmp_path / 'new_empty').exists()


def test_backup_fails_if_destination_is_inside_workspace(tmp_path):
    s, p, d, df = sample(tmp_path)
    with pytest.raises(ValueError, match='ВНЕ'):
        WorkspaceArchive(s).create(s.root / 'copy.zip')


def test_cli_check_backup_and_restore(tmp_path):
    s, p, d, df = sample(tmp_path)
    cli = Path(__file__).resolve().parents[1] / 'tools' / 'workspace_cli.py'
    def run(*args):
        # Simulate English Windows redirected streams on every platform.
        import os
        env = {**os.environ, 'PYTHONIOENCODING': 'cp1252'}
        return subprocess.run([sys.executable, str(cli), *[str(arg) for arg in args]],
                              capture_output=True, encoding='utf-8', env=env)
    check = run('check', '--root', s.root, '--deep')
    assert check.returncode == 0, check.stderr
    assert 'Диагностика:' in check.stdout
    import json
    assert json.loads(run('check', '--root', s.root, '--json').stdout)['ok']
    bad = run('check', '--root', tmp_path / 'missing')
    assert bad.returncode == 2 and 'Ошибка:' in bad.stderr
    archive = tmp_path / 'via_cli.zip'
    out = run('backup', '--root', s.root, '--output', archive)
    assert out.returncode == 0, out.stderr
    out = run('restore', '--archive', archive, '--dest', tmp_path / 'via_cli')
    assert out.returncode == 0, out.stderr
    assert WorkspaceDoctor(ProjectStorage(tmp_path / 'via_cli')).check()['ok']


def test_doctor_detects_inconsistent_version_metadata(tmp_path):
    s, p, d, df = sample(tmp_path)
    with s._conn() as db:
        db.execute('UPDATE datasets SET current_version=7 WHERE id=?', (d,))
    report = WorkspaceDoctor(s).check()
    assert not report['ok']
    assert any(x['code'] == 'current_version_mismatch' for x in report['issues'])


def test_doctor_deep_detects_wrong_shape_even_when_file_hash_matches(tmp_path):
    s, p, d, df = sample(tmp_path)
    with s._conn() as db:
        db.execute('UPDATE versions SET rows=999 WHERE dataset_id=? AND number=1', (d,))
    assert WorkspaceDoctor(s).check(deep=False)['ok']
    report = WorkspaceDoctor(s).check(deep=True)
    assert not report['ok']
    assert any(x['code'] == 'shape_mismatch' for x in report['issues'])


def test_backup_blocks_wrong_current_version(tmp_path):
    s, p, d, df = sample(tmp_path)
    with s._conn() as db:
        db.execute('UPDATE datasets SET current_version=7 WHERE id=?', (d,))
    with pytest.raises(IOError, match='нарушения'):
        WorkspaceArchive(s).create(tmp_path / 'bad_meta.zip')


def test_archive_snapshot_does_not_change_after_later_edit(tmp_path):
    s, p, d, df = sample(tmp_path)
    backup = tmp_path / 'first.zip'
    WorkspaceArchive(s).create(backup)
    later = df.copy()
    later.loc[0, 'a'] = 25.0
    s.commit_dataset(p, d, later, 'Другая версия после копии', 1)
    WorkspaceArchive.restore(backup, tmp_path / 'older')
    reopened = ProjectStorage(tmp_path / 'older')
    assert reopened.get_dataset(p, d)['current_version'] == 1
    assert reopened.load_dataset(p, d).equals(df)
    assert s.get_dataset(p, d)['current_version'] == 2


def test_restore_rejects_zip_symlink(tmp_path):
    s, p, d, df = sample(tmp_path)
    original = tmp_path / 'good.zip'
    WorkspaceArchive(s).create(original)
    with zipfile.ZipFile(original) as zf:
        items = [(info, zf.read(info.filename)) for info in zf.infolist()]
    malicious = tmp_path / 'symlink.zip'
    with zipfile.ZipFile(malicious, 'w') as zf:
        for info, data in items:
            if info.filename.endswith('.csv'):
                info.create_system = 3
                info.external_attr = (0o120777 << 16)
            zf.writestr(info, data)
    with pytest.raises(ValueError, match='ссылки'):
        WorkspaceArchive.restore(malicious, tmp_path / 'no_extract')
    assert not (tmp_path / 'no_extract').exists()


def test_archive_member_names_are_canonical_during_write(tmp_path, monkeypatch):
    """Regression: reproduce the Windows orig_filename mismatch on Linux too."""
    import zipfile
    from core.project_storage import ProjectStorage
    from core.workspace_backup import WorkspaceArchive
    import pandas as pd
    storage = ProjectStorage(tmp_path / 'source')
    pid = storage.create_project('ZIP regression')['id']
    frame = pd.DataFrame({'x': [1, 2]})
    storage.add_dataset(pid, 'test.csv', frame.to_csv(index=False).encode(), frame)
    original = zipfile.ZipInfo.from_file
    def windows_style(path, arcname=None, **kwargs):
        info = original(path, arcname, **kwargs)
        info.orig_filename = info.filename.replace('/', '\\')
        return info
    monkeypatch.setattr(zipfile.ZipInfo, 'from_file', staticmethod(windows_style))
    archive = tmp_path / 'backup.zip'
    WorkspaceArchive(storage).create(archive)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert all('\\' not in i.orig_filename for i in z.infolist())
    assert WorkspaceArchive.restore(archive, tmp_path / 'restored')['verified']
