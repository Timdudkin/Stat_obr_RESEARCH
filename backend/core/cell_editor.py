"""Аудируемые точечные правки по существующим UUID строк в заданной версии.

UUID относятся к записи, НЕ к личности человека. Новые снимки, события и lineage
пишутся в одной транзакции метаданных; старые снимки никогда не меняются.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from core.project_storage import ProjectStorage, ConflictError, _uuid, _now
from core.row_lineage import RowLineage, _fingerprints


def _jsonable(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value,(np.integer,np.floating,np.bool_)):
        value=value.item()
    if isinstance(value,(list,dict,tuple,set)):
        raise ValueError('Редактирование ячеек со сложными объектами пока не поддерживается')
    if pd.isna(value):
        return None
    if isinstance(value,pd.Timestamp):
        return value.isoformat()
    return value if isinstance(value,(str,int,float,bool)) else str(value)


def _convert(series: pd.Series, raw: Any) -> Any:
    if raw is None:
        return pd.NA
    if not isinstance(raw,str):
        raise ValueError('Новое значение должно быть строкой или null (пропуск)')
    if pd.api.types.is_bool_dtype(series.dtype):
        val=raw.strip().casefold()
        if val in ('true','1','да'):
            return True
        if val in ('false','0','нет'):
            return False
        raise ValueError('Для логического столбца допустимы 1/0, да/нет')
    if pd.api.types.is_integer_dtype(series.dtype):
        if not re.fullmatch(r'[+-]?\d+',raw.strip()):
            raise ValueError('Для целочисленного столбца необходимо целое число')
        return int(raw.strip())
    if pd.api.types.is_float_dtype(series.dtype):
        try:
            val=float(raw.strip().replace(',','.'))
        except (ValueError,OverflowError):
            raise ValueError('Требуется вещественное число') from None
        if not math.isfinite(val):
            raise ValueError('Бесконечность и NaN вводятся только как пропуск')
        return val
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        raise ValueError('Редактирование дат в этой версии не поддерживается')
    if isinstance(series.dtype,pd.CategoricalDtype):
        raise ValueError('Редактирование категориального dtype пока не поддерживается')
    return raw


@dataclass
class PreparedEdits:
    frame: pd.DataFrame
    changes: list[dict]
    lineage: list[tuple]
    version: int


class ControlledCellEditor:
    def __init__(self, storage: ProjectStorage):
        self.storage=storage
        self.lineage=RowLineage(storage)
        with storage._conn() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS cell_edit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id TEXT NOT NULL, source_version INTEGER NOT NULL,
                target_version INTEGER NOT NULL, row_id TEXT NOT NULL,
                column_name TEXT NOT NULL, old_json TEXT NOT NULL,
                new_json TEXT NOT NULL, created_at TEXT NOT NULL,
                FOREIGN KEY(dataset_id) REFERENCES datasets(id))''')
            db.execute('CREATE INDEX IF NOT EXISTS ix_cell_edit_history '
                       'ON cell_edit_events(dataset_id,target_version)')

    def prepare(self, project_id: str, dataset_id: str, expected_version: int,
                edits: list[dict]) -> PreparedEdits:
        meta=self.storage.get_dataset(project_id,dataset_id)
        if meta['current_version']!=expected_version:
            raise ConflictError('Таблица изменилась; обновите список строк перед правкой')
        if not isinstance(edits,list) or not 1<=len(edits)<=500:
            raise ValueError('За один раз можно изменить от 1 до 500 ячеек')
        original=self.storage.load_dataset(project_id,dataset_id,expected_version)
        previous=self.lineage.snapshot(project_id,dataset_id,expected_version)
        by_id={r['row_id']:r['row_position'] for r in previous}
        result=original.reset_index(drop=True).copy()
        changes=[]
        seen=set()
        for item in edits:
            if not isinstance(item,dict):
                raise ValueError('Некорректный формат изменения')
            row_id=item.get('row_id')
            column=item.get('column')
            if row_id not in by_id or column not in result.columns:
                raise ValueError('Строка или столбец не найдены в выбранной версии')
            if (row_id,column) in seen:
                raise ValueError('Для одной ячейки задано несколько изменений')
            seen.add((row_id,column))
            pos=by_id[row_id]
            col_pos=result.columns.get_loc(column)
            before=result.iat[pos,col_pos]
            value=_convert(result[column],item.get('value'))
            if _jsonable(before)==_jsonable(value):
                continue
            if value is pd.NA and pd.api.types.is_integer_dtype(result[column]):
                result[column]=result[column].astype('Int64')
            if value is pd.NA and pd.api.types.is_bool_dtype(result[column]):
                result[column]=result[column].astype('boolean')
            result.iat[pos,col_pos]=value
            changes.append({'row_id':row_id,'row_position':pos,'column':column,
                            'old':_jsonable(before),'new':_jsonable(value)})
        if not changes:
            raise ValueError('Не обнаружено реальных изменений')
        modified={c['row_position'] for c in changes}
        fps=_fingerprints(result)
        lineage=[(str(_uuid(dataset_id)),expected_version+1,pos,
                  previous[pos]['row_id'],fp,'edited' if pos in modified else 'preserved')
                 for pos,fp in enumerate(fps)]
        return PreparedEdits(result,changes,lineage,expected_version)

    def apply(self, project_id: str, dataset_id: str, expected_version: int,
              edits: list[dict], description: str = '') -> dict:
        prepared=self.prepare(project_id,dataset_id,expected_version,edits)
        name=(description or 'Контролируемое редактирование ячеек').strip()
        if len(name)>200:
            raise ValueError('Слишком длинное описание операции')
        def finalize(db,new_version):
            dsid=_uuid(dataset_id)
            if new_version!=expected_version+1:
                raise ConflictError('Несоответствие номера версии')
            db.executemany('INSERT INTO row_lineage '
                           '(dataset_id,version,row_position,row_id,fingerprint,status) '
                           'VALUES (?,?,?,?,?,?)',prepared.lineage)
            now=_now()
            db.executemany('''INSERT INTO cell_edit_events
                (dataset_id,source_version,target_version,row_id,column_name,
                 old_json,new_json,created_at) VALUES (?,?,?,?,?,?,?,?)''',
                [(dsid,expected_version,new_version,c['row_id'],c['column'],
                  json.dumps(c['old'],ensure_ascii=False),
                  json.dumps(c['new'],ensure_ascii=False),now) for c in prepared.changes])
        version=self.storage.commit_dataset(project_id,dataset_id,prepared.frame,name,
                                           expected_version,finalize=finalize)
        return {'version':version,'changes':prepared.changes,'count':len(prepared.changes)}

    def history(self, project_id: str, dataset_id: str, limit: int = 100) -> list[dict]:
        self.storage.get_dataset(project_id,dataset_id)
        if not 1<=limit<=1000:
            raise ValueError('Недопустимый размер журнала')
        with self.storage._conn() as db:
            records=db.execute('SELECT * FROM cell_edit_events WHERE dataset_id=? '
                               'ORDER BY id DESC LIMIT ?',(_uuid(dataset_id),limit)).fetchall()
        return [{**dict(r),'old':json.loads(r['old_json']),
                 'new':json.loads(r['new_json'])} for r in records]
