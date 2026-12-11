"""История записей между версиями одного датасета, отдельно от ID пациентов.

Только уникальная ПО ВСЕМ значениям строка может быть повторно узнана после
перестановки/фильтрации. Изменённые или дублирующиеся строки получают новые
внутренние UUID. Это сознательная консервативная политика, не entity matching.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from uuid import uuid4
import sqlite3
import json
from core.exact_values import scalar

import pandas as pd

from core.project_storage import ProjectStorage, _uuid


def _fingerprints(df: pd.DataFrame) -> list[str]:
    if df.columns.has_duplicates:
        raise ValueError("Для отслеживания строк нужны уникальные имена столбцов")
    # Включаем порядок и наименования колонок, чтобы смена схемы не смешала записи.
    keys = tuple(str(x) for x in df.columns)
    if len(set(keys)) != len(keys):
        raise ValueError("Столбцы различаются только типом названия")
    # Exact scalar encoding: close floating-point rows cannot collide through rounding.
    rows = ([scalar(v) for v in row] for row in df.itertuples(index=False, name=None))
    schema = json.dumps(keys, ensure_ascii=False, separators=(',', ':'))
    return [sha256((schema + '\0' + json.dumps(row, ensure_ascii=False,
                   separators=(',', ':'), default=str)).encode('utf-8')).hexdigest() for row in rows]


class RowLineage:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage
        with storage._conn() as db:
            db.executescript('''
              CREATE TABLE IF NOT EXISTS row_lineage (
                 dataset_id TEXT NOT NULL, version INTEGER NOT NULL,
                 row_position INTEGER NOT NULL, row_id TEXT NOT NULL,
                 fingerprint TEXT NOT NULL, status TEXT NOT NULL,
                 PRIMARY KEY(dataset_id,version,row_position),
                 UNIQUE(dataset_id,version,row_id),
                 FOREIGN KEY(dataset_id) REFERENCES datasets(id));
              CREATE INDEX IF NOT EXISTS ix_row_lineage_version
                ON row_lineage(dataset_id,version);
            ''')

    def snapshot(self, project_id: str, dataset_id: str, version: int | None = None) -> list[dict]:
        meta = self.storage.get_dataset(project_id,dataset_id)
        number = meta['current_version'] if version is None else int(version)
        if number < 1 or number > meta['current_version']:
            raise KeyError('Неизвестная версия таблицы')
        with self.storage._conn() as db:
            rows = db.execute('SELECT * FROM row_lineage WHERE dataset_id=? AND version=? '
                              'ORDER BY row_position',(_uuid(dataset_id),number)).fetchall()
        if rows:
            return [dict(x) for x in rows]
        # Догружаем предыдущую версию, даже если в 0.4 метаданные ещё не велись.
        older = self.snapshot(project_id,dataset_id,number-1) if number>1 else []
        current_df = self.storage.load_dataset(project_id,dataset_id,number)
        fps = _fingerprints(current_df)
        occurrences = Counter(fps)
        # Recompute old fingerprints in memory, preserving historical UUIDs and rows.
        # A legacy rounded fingerprint must never be used to link a new record.
        prev_fps = _fingerprints(self.storage.load_dataset(project_id, dataset_id, number-1)) if older else []
        prev_counts = Counter(prev_fps)
        prev_unique = {fp: r['row_id'] for fp, r in zip(prev_fps, older) if prev_counts[fp] == 1 and r['status'] != 'duplicate_ambiguous'}
        batch = []
        for pos, fp in enumerate(fps):
            if number > 1 and occurrences[fp] == 1 and fp in prev_unique:
                rid, status = prev_unique[fp], 'preserved'
            else:
                rid = str(uuid4())
                status = ('duplicate_ambiguous' if occurrences[fp] > 1 or
                          (number > 1 and prev_counts[fp] > 1) else
                          'initial' if number == 1 else 'new_or_modified')
            batch.append((str(_uuid(dataset_id)),number,pos,rid,fp,status))
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT COUNT(*) AS n FROM row_lineage WHERE dataset_id=? AND version=?',
                                  (_uuid(dataset_id),number)).fetchone()['n']
            if not existing:
                db.executemany('INSERT INTO row_lineage VALUES (?,?,?,?,?,?)',batch)
            rows = db.execute('SELECT * FROM row_lineage WHERE dataset_id=? AND version=? '
                              'ORDER BY row_position',(_uuid(dataset_id),number)).fetchall()
        return [dict(x) for x in rows]

    def compare(self, project_id: str, dataset_id: str, old_version: int,
                new_version: int) -> dict:
        if old_version >= new_version:
            raise ValueError('Укажите возрастающие номера версий')
        before = self.snapshot(project_id,dataset_id,old_version)
        after = self.snapshot(project_id,dataset_id,new_version)
        ids_before = {r['row_id'] for r in before}
        ids_after = {r['row_id'] for r in after}
        return {'old_version':old_version,'new_version':new_version,
                'preserved':len(ids_before & ids_after),
                'disappeared_or_modified':len(ids_before-ids_after),
                'new_or_unmatched':len(ids_after-ids_before),
                'ambiguous':sum(r['status']=='duplicate_ambiguous' for r in after),
                'rows_before':len(before),'rows_after':len(after)}
