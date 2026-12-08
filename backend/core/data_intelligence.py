"""Version-aware, user-confirmed variable dictionary + descriptive profile.

Roles are metadata, not a substitute for validated subject/visit IDs.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from core.analysis_safety import identifier_hints
from core.project_storage import ProjectStorage, ConflictError

ROLES = {'identifier', 'outcome', 'factor', 'covariate', 'time', 'text', 'other'}


def _profile(df: pd.DataFrame) -> list[dict]:
    hints = identifier_hints(df)
    result = []
    for column in df.columns:
        name = str(column)
        s = df[column]
        numbers = pd.to_numeric(s, errors='coerce')
        finite = (numbers[np.isfinite(numbers.astype(float))]
                  if name not in hints and pd.api.types.is_numeric_dtype(numbers) else pd.Series(dtype=float))
        guess = 'identifier' if name in hints else ('outcome' if pd.api.types.is_numeric_dtype(s) else 'factor')
        result.append({'name': name, 'dtype': str(s.dtype), 'n': len(df), 'missing': int(s.isna().sum()),
                       'unique': int(s.nunique(dropna=True)), 'suggested_role': guess,
                       'identifier_warning': hints.get(name),
                       'mean': float(finite.mean()) if len(finite) else None,
                       'minimum': float(finite.min()) if len(finite) else None,
                       'maximum': float(finite.max()) if len(finite) else None})
    return result


class DataDictionary:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage
        with storage._conn() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS data_dictionaries (
                dataset_id TEXT PRIMARY KEY,
                revision INTEGER NOT NULL,
                source_version INTEGER NOT NULL,
                fields_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(dataset_id) REFERENCES datasets(id))''')
            db.execute('''CREATE TABLE IF NOT EXISTS data_dictionary_revisions (
                dataset_id TEXT NOT NULL, revision INTEGER NOT NULL, source_version INTEGER NOT NULL,
                fields_json TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY(dataset_id, revision), FOREIGN KEY(dataset_id) REFERENCES datasets(id))''')

    def get(self, pid: str, did: str) -> dict:
        ds = self.storage.get_dataset(pid, did)
        df = self.storage.load_dataset(pid, did)
        with self.storage._conn() as db:
            row = db.execute('SELECT * FROM data_dictionaries WHERE dataset_id=?', (did,)).fetchone()
        fields = json.loads(row['fields_json']) if row else {}
        removed = [key for key in fields if key not in df.columns]
        changed = [key for key, entry in fields.items() if key in df.columns
                   and entry.get('source_dtype') not in (None, str(df[key].dtype))]
        return {'dataset_id': did, 'version': ds['current_version'], 'revision': int(row['revision']) if row else 0,
                'source_version': int(row['source_version']) if row else None,
                'needs_review': bool(removed or changed), 'unavailable_fields': removed, 'dtype_changed_fields': changed,
                'fields': fields, 'profile': _profile(df)}

    def update(self, pid: str, did: str, body: dict) -> dict:
        ds = self.storage.get_dataset(pid, did)
        df = self.storage.load_dataset(pid, did)
        expected = body.get('expected_revision')
        if not isinstance(expected, int) or isinstance(expected, bool) or expected < 0:
            raise ValueError('Укажите ревизию словаря')
        if body.get('source_version') != ds['current_version']:
            raise ConflictError('Таблица изменена: обновите сведения перед сохранением словаря')
        name = body.get('column')
        if not isinstance(name, str) or name not in df.columns:
            raise ValueError('Выберите существующий столбец')
        entry = body.get('entry')
        if not isinstance(entry, dict) or set(entry) - {'role', 'label', 'unit', 'description'}:
            raise ValueError('Недопустимые поля паспорта переменной')
        role = entry.get('role')
        if role not in ROLES:
            raise ValueError('Неизвестная роль переменной')
        normalized = {'role': role}
        for key, maximum in (('label', 160), ('unit', 40), ('description', 600)):
            val = entry.get(key, '')
            if not isinstance(val, str) or len(val) > maximum:
                raise ValueError(f'Некорректное поле {key}')
            normalized[key] = val.strip()
        normalized['source_dtype'] = str(df[name].dtype)
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')  # serialize concurrent writers before read-check-write
            current_ds = db.execute('SELECT current_version FROM datasets WHERE id=? AND project_id=?', (did, pid)).fetchone()
            if current_ds is None or current_ds['current_version'] != ds['current_version']:
                raise ConflictError('Данные изменились; обновите паспорт переменных')
            r = db.execute('SELECT revision, fields_json FROM data_dictionaries WHERE dataset_id=?', (did,)).fetchone()
            current = int(r['revision']) if r else 0
            if current != expected:
                raise ConflictError('Словарь изменён в другом окне: загрузите новую ревизию')
            fields = json.loads(r['fields_json']) if r else {}
            fields[name] = normalized
            stamp = datetime.now(timezone.utc).isoformat()
            db.execute('''INSERT INTO data_dictionaries(dataset_id,revision,source_version,fields_json,updated_at)
                          VALUES(?,?,?,?,?) ON CONFLICT(dataset_id) DO UPDATE SET
                          revision=excluded.revision,source_version=excluded.source_version,
                          fields_json=excluded.fields_json,updated_at=excluded.updated_at''',
                       (did, current+1, ds['current_version'], json.dumps(fields, ensure_ascii=False), stamp))
            db.execute('''INSERT INTO data_dictionary_revisions(dataset_id, revision, source_version, fields_json, updated_at)
                          VALUES(?,?,?,?,?)''', (did,current+1,ds['current_version'],json.dumps(fields,ensure_ascii=False),stamp))
        return self.get(pid, did)

    def history(self, pid: str, did: str) -> list[dict]:
        self.storage.get_dataset(pid, did)
        with self.storage._conn() as db:
            rows = db.execute('''SELECT revision, source_version, fields_json, updated_at
                                 FROM data_dictionary_revisions WHERE dataset_id=? ORDER BY revision DESC''', (did,)).fetchall()
        return [{'revision':int(r['revision']), 'source_version':int(r['source_version']),
                 'fields':json.loads(r['fields_json']), 'updated_at':r['updated_at']} for r in rows]
