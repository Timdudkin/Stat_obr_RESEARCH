"""Exact snapshot/JSON transport; no pickle or lossy pandas JSON writer."""
from datetime import date, datetime, timedelta
import json
import math
import re

import numpy as np
import pandas as pd

JS_MAX_INTEGER = 2**53 - 1


def scalar(value, *, browser=False):
    if value is pd.NA or value is pd.NaT:
        return None if browser else {'$missing': 'NA' if value is pd.NA else 'NaT'}
    if value is None:
        return None
    if isinstance(value, (np.integer, np.floating, np.bool_)):
        value = value.item()
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return str(value) if browser and abs(value) > JS_MAX_INTEGER else value
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        return None if browser else {'$float': repr(value)}
    if isinstance(value, str):
        return value
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat() if browser else {'$date': value.isoformat(), '$type': 'timestamp' if isinstance(value, pd.Timestamp) else 'datetime' if isinstance(value, datetime) else 'date'}
    if isinstance(value, (pd.Timedelta, timedelta)):
        return str(value) if browser else {'$duration': int(pd.Timedelta(value).value)}
    raise ValueError(f'Неподдерживаемый тип значения: {type(value).__name__}')


def records(frame):
    names = [str(c) for c in frame.columns]
    return [dict(zip(names, (scalar(v, browser=True) for v in row))) for row in frame.itertuples(index=False, name=None)]


def _decode(value):
    if not isinstance(value, dict):
        return value
    if set(value) == {'$missing'} and value['$missing'] in ('NA', 'NaT'):
        return pd.NA if value['$missing'] == 'NA' else pd.NaT
    if set(value) == {'$float'} and value['$float'] in ('nan', 'inf', '-inf'):
        return float(value['$float'])
    if set(value) == {'$date', '$type'}:
        return {'timestamp': pd.Timestamp, 'datetime': datetime.fromisoformat, 'date': date.fromisoformat}[value['$type']](value['$date'])
    if set(value) == {'$duration'}:
        return pd.Timedelta(value['$duration'], unit='ns')
    raise ValueError('Некорректное значение в снимке')


def encode_frame(frame):
    if frame.columns.has_duplicates or not all(isinstance(c, str) for c in frame.columns):
        raise ValueError('Для точного снимка нужны уникальные строковые имена столбцов')
    columns = []
    for name in frame:
        series = frame[name]
        dtype = str(series.dtype)
        if isinstance(series.dtype, pd.CategoricalDtype):
            raise ValueError('Категориальный dtype не поддерживается точным JSON; преобразуйте столбец явно')
        columns.append({'name': name, 'dtype': dtype, 'values': [scalar(v) for v in series]})
    return json.dumps({'format': 2, 'rows': len(frame), 'columns': columns}, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')


def decode_frame(payload):
    doc = json.loads(payload)
    if doc.get('format') != 2 or type(doc.get('rows')) is not int or doc['rows'] < 0:
        raise ValueError('Некорректный точный снимок')
    data = {}
    for col in doc['columns']:
        name, dtype = col['name'], col['dtype']
        if not isinstance(name, str) or name in data or len(col['values']) != doc['rows']:
            raise ValueError('Некорректная структура снимка')
        if not re.fullmatch(r'(?:object|string|bool|boolean|u?int(?:8|16|32|64)|U?Int(?:8|16|32|64)|float(?:16|32|64)|Float(?:32|64)|datetime64\[(?:s|ms|us|ns)(?:, [^\]]+)?\]|timedelta64\[(?:s|ms|us|ns)\])', dtype):
            raise ValueError(f'Неподдерживаемый тип столбца: {dtype}')
        data[name] = pd.Series([_decode(v) for v in col['values']], dtype=dtype)
    return pd.DataFrame(data, index=range(doc['rows']))


def verify_frame(original, restored):
    """Reject rather than silently round, including dtype and signed zero."""
    try:
        pd.testing.assert_frame_equal(original.reset_index(drop=True), restored, check_exact=True)
        for name in original:
            if pd.api.types.is_float_dtype(original[name].dtype):
                a = original[name].to_numpy(dtype=np.float64, na_value=np.nan)
                b = restored[name].to_numpy(dtype=np.float64, na_value=np.nan)
                valid = ~np.isnan(a)
                if not np.array_equal(a[valid].view(np.uint64), b[valid].view(np.uint64)):
                    raise AssertionError('float bits differ')
    except AssertionError as exc:
        raise ValueError('Снимок не сохраняет точные значения или типы. Запись отменена.') from exc
