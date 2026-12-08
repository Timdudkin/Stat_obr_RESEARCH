"""Preview-first quality helpers: suggestions, human-readable types and imputation.

Never mutate the caller's DataFrame; commit must be guarded by the current version
and a token derived from the exact preview configuration.
"""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pandas as pd

from core.analysis_safety import identifier_hints
from core.descriptive_studio import _types


def friendly_types(frame: pd.DataFrame) -> list[dict]:
    items = _types(frame)
    for item in items:
        n = item['unique']
        kind = item['kind']
        raw = item['dtype']
        if kind == 'identifier':
            label = 'Идентификатор (не измерение)'
        elif kind == 'numeric':
            label = 'Количественный · дискретный' if raw.startswith(('int', 'Int')) else 'Количественный · непрерывный'
        elif n == 2:
            label = 'Качественный · бинарный (2 категории)'
        else:
            label = 'Качественный · категориальный'
        item['friendly_type'] = label
        item['type_explanation'] = ('Предположение программы. Проверьте шкалу перед расчётами.'
                                    ' Числовые коды групп не всегда являются количественными данными.')
    return items


def _missing(series: pd.Series) -> pd.Series:
    missing = series.isna()
    if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
        missing |= series.astype('string').str.strip().eq('').fillna(False)
    if pd.api.types.is_numeric_dtype(series):
        missing |= ~np.isfinite(pd.to_numeric(series, errors='coerce').astype(float))
    return missing.fillna(False)


def suggest_values(frame: pd.DataFrame, column: str, query: str = '', limit: int = 40) -> list[dict]:
    if column not in frame.columns:
        raise ValueError('Столбец не найден')
    if limit < 1 or limit > 100:
        raise ValueError('Допустимый размер подсказок: 1–100')
    s = frame[column]
    values = s.loc[~_missing(s)].astype('string')
    counts = values.value_counts(dropna=True)
    query = str(query or '').casefold().strip()
    if query:
        counts = counts[[query in str(value).casefold() for value in counts.index]]
    return [{'value': str(value), 'count': int(count)} for value, count in counts.head(limit).items()]


def imputation_preview(frame: pd.DataFrame, spec: dict, *, dataset_id: str, version: int) -> dict:
    if not isinstance(spec, dict):
        raise ValueError('Нужны настройки заполнения')
    column = spec.get('column')
    method = spec.get('method')
    if column not in frame.columns:
        raise ValueError('Выберите существующий столбец')
    if method not in ('mean', 'median', 'mode', 'constant'):
        raise ValueError('Выберите среднее, медиану, моду или указанное значение')
    series = frame[column]
    mask = _missing(series)
    count = int(mask.sum())
    if count == 0:
        raise ValueError('В этом столбце нет пропусков')
    nonempty = series.loc[~mask]
    numeric = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
    role = next((x for x in friendly_types(frame) if x['name'] == column), None)
    if method in ('mean', 'median') and (not numeric or role['kind'] != 'numeric'):
        raise ValueError('Среднее и медиана допустимы только для количественных показателей. Проверьте шкалу.')
    if role['kind'] == 'identifier' and method != 'constant':
        raise ValueError('Автоматически заполнять идентификаторы нельзя')
    warning = 'Заполненные значения искусственные: это может уменьшить разброс и исказить p-value. Обоснуйте метод в отчёте.'
    if method in ('mean', 'median'):
        valid = pd.to_numeric(nonempty, errors='coerce').astype(float)
        if valid.empty or not bool(np.isfinite(valid.to_numpy()).all()):
            raise ValueError('Есть нечисловые или бесконечные значения; исправьте их перед заполнением')
        value = float(valid.mean() if method == 'mean' else valid.median())
        if not math.isfinite(value):
            raise ValueError('Невозможно рассчитать значение для заполнения')
    elif method == 'mode':
        counts = nonempty.value_counts(dropna=True)
        if counts.empty:
            raise ValueError('Нет наблюдений для вычисления моды')
        if sum(counts == counts.iloc[0]) > 1:
            raise ValueError('Несколько равных мод: выберите значение вручную')
        value = counts.index[0]
    else:
        if spec.get('value') is None or str(spec['value']).strip() == '':
            raise ValueError('Введите значение для заполнения')
        value = spec['value']
        if numeric:
            try:
                value = float(str(value).strip().replace(',', '.'))
            except ValueError as ex:
                raise ValueError('Для числового столбца требуется число') from ex
            if not math.isfinite(value):
                raise ValueError('Значение должно быть конечным числом')
    work = frame.copy(deep=True)
    if numeric and not isinstance(value, (int, float, np.number)):
        raise ValueError('Некорректное числовое значение')
    if numeric and pd.api.types.is_integer_dtype(work[column]) and not float(value).is_integer():
        work[column] = work[column].astype('float64')
    # pandas string extension columns require text values.
    if pd.api.types.is_string_dtype(work[column]) and not numeric:
        value = str(value)
    work.loc[mask, column] = value
    canonical = {'dataset_id': dataset_id, 'version': version, 'column': column,
                 'method': method, 'value': spec.get('value') if method == 'constant' else None}
    token = hashlib.sha256(json.dumps(canonical, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()
    sample = [{'row': int(i+1), 'before': None, 'after': str(value)} for i in np.flatnonzero(mask.to_numpy())[:15]]
    result_value = value.item() if isinstance(value, np.generic) else value
    return {'column': column, 'method': method, 'value': result_value, 'changed': count,
            'sample': sample, 'version': version, 'token': token, 'warning': warning,
            '_frame': work}
