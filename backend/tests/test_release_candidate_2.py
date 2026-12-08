"""RC2: безопасность путей, защита снимков, переносимость старых проектов.

Все проверки используют только синтетические таблицы и временные каталоги.
"""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import sqlite3

import pandas as pd
import pytest

from core.project_storage import ConflictError, ProjectStorage
from core.workspace_health import WorkspaceDoctor
from core.workspace_backup import WorkspaceArchive


def example(tmp_path):
    storage = ProjectStorage(tmp_path / 'projects')
    pid = storage.create_project('RC2')['id']
    a = pd.DataFrame({'id': ['001', '002'], 'number': [4.0, 8.0]})
    b = pd.DataFrame({'id': ['007', '008'], 'number': [4.0, 9.0]})
    did_a = storage.add_dataset(pid, 'a.csv', a.to_csv(index=False).encode(), a)['id']
    did_b = storage.add_dataset(pid, 'b.csv', b.to_csv(index=False).encode(), b)['id']
    return storage, pid, did_a, did_b, a


def test_load_rejects_snapshot_owned_by_other_dataset_even_if_hash_matches(tmp_path):
    s, pid, a, b, _ = example(tmp_path)
    with s._conn() as db:
        other = db.execute('SELECT path,sha256 FROM versions WHERE dataset_id=?', (b,)).fetchone()
        db.execute('UPDATE versions SET path=?,sha256=? WHERE dataset_id=? AND number=1',
                   (other['path'], other['sha256'], a))
    with pytest.raises(IOError, match='не принадлежит'):
        s.load_dataset(pid, a, 1)
    assert not WorkspaceDoctor(s).check()['ok']


def test_load_rejects_source_owned_by_other_project(tmp_path):
    s, pid, a, _, _ = example(tmp_path)
    other_pid = s.create_project('Other')['id']
    raw = s.load_source_bytes(pid, a)
    did = s.add_dataset(other_pid, 'copy.csv', raw, s.load_dataset(pid, a))['id']
    with s._conn() as db:
        path = db.execute('SELECT source_path FROM datasets WHERE id=?', (did,)).fetchone()[0]
        db.execute('UPDATE datasets SET source_path=? WHERE id=?', (path, a))
    with pytest.raises(IOError, match='не принадлежит'):
        s.load_source_bytes(pid, a)


def test_load_rejects_parent_path_and_absolute_path(tmp_path):
    s, pid, a, _, _ = example(tmp_path)
    for bad in ['../../private.csv', '/etc/passwd', 'C:\\temp\\private.csv']:
        with s._conn() as db:
            db.execute('UPDATE datasets SET source_path=? WHERE id=?', (bad, a))
        with pytest.raises(IOError):
            s.load_source_bytes(pid, a)


def test_symlink_cannot_lead_outside_workspace(tmp_path):
    s, pid, a, _, _ = example(tmp_path)
    original = s.root / s.get_dataset(pid, a)['source_path']
    external = tmp_path / 'outside.csv'
    external.write_bytes(original.read_bytes())
    original.unlink()
    try:
        original.symlink_to(external)
    except (OSError, NotImplementedError):
        pytest.skip('Символические ссылки недоступны в данном окружении')
    with pytest.raises(IOError, match='пределы'):
        s.load_source_bytes(pid, a)


def test_orphan_version_is_not_overwritten_or_deleted(tmp_path):
    s, pid, a, _, old = example(tmp_path)
    reserved = s.root / pid / 'datasets' / a / 'v000002.json'
    reserved.write_bytes(b'ORPHAN-NEEDS-INVESTIGATION')
    before = reserved.read_bytes()
    changed = old.copy()
    changed.loc[0, 'number'] = 100
    with pytest.raises(ConflictError, match='уже существует'):
        s.commit_dataset(pid, a, changed, 'Правка', 1)
    assert reserved.read_bytes() == before
    assert s.get_dataset(pid, a)['current_version'] == 1
    assert len(s.list_versions(pid, a)) == 1


def test_legacy_windows_paths_open_and_backup_across_systems(tmp_path):
    s, pid, a, b, frame = example(tmp_path)
    # Эмулируем формат, которым ранние версии писали относительные пути в Windows.
    with s._conn() as db:
        for did in (a, b):
            row = db.execute('SELECT source_path FROM datasets WHERE id=?', (did,)).fetchone()[0]
            db.execute('UPDATE datasets SET source_path=? WHERE id=?', (row.replace('/', '\\'), did))
            row = db.execute('SELECT path FROM versions WHERE dataset_id=?', (did,)).fetchone()[0]
            db.execute('UPDATE versions SET path=? WHERE dataset_id=?', (row.replace('/', '\\'), did))
    assert s.load_dataset(pid, a).equals(frame)
    assert s.load_source_bytes(pid, a)
    assert WorkspaceDoctor(s).check(deep=True)['ok']
    backup = tmp_path / 'portable.zip'
    WorkspaceArchive(s).create(backup)
    restored = tmp_path / 'recovered'
    WorkspaceArchive.restore(backup, restored)
    reread = ProjectStorage(restored)
    assert reread.load_dataset(pid, a).equals(frame)
    assert WorkspaceDoctor(reread).check(deep=True)['ok']


def test_normal_new_paths_use_posix_slashes(tmp_path):
    s, pid, a, _, frame = example(tmp_path)
    with s._conn() as db:
        source = db.execute('SELECT source_path FROM datasets WHERE id=?', (a,)).fetchone()[0]
        snap = db.execute('SELECT path FROM versions WHERE dataset_id=?', (a,)).fetchone()[0]
    assert '\\' not in source and '\\' not in snap
    revised = frame.copy()
    revised.loc[1, 'number'] = 77
    assert s.commit_dataset(pid, a, revised, 'Исправление', 1) == 2
    with s._conn() as db:
        snap2 = db.execute('SELECT path FROM versions WHERE dataset_id=? AND number=2', (a,)).fetchone()[0]
    assert '\\' not in snap2
    assert s.load_dataset(pid, a, 2).equals(revised)
