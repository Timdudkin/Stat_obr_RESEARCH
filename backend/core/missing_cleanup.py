"""Controlled exclusion of rows containing missing cells.

No mutation in preview; commit belongs to OperationManager and an immutable version.
"""
from __future__ import annotations

from hashlib import sha256
import json

import pandas as pd


def _validate(df: pd.DataFrame, spec: dict) -> tuple[list[str], str, bool]:
    if not isinstance(spec, dict):
        raise ValueError('Нужны настройки удаления пропусков')
    columns = spec.get('columns')
    if not isinstance(columns, list) or not columns or len(columns) > len(df.columns):
        raise ValueError('Выберите один или несколько столбцов для проверки пропусков')
    if any(not isinstance(c, str) for c in columns) or len(columns) != len(set(columns)):
        raise ValueError('Столбцы должны быть уникальными')
    if any(c not in df.columns for c in columns):
        raise ValueError('Выбранный столбец отсутствует в таблице')
    mode = spec.get('mode', 'any')
    if mode not in {'any', 'all'}:
        raise ValueError('Режим: any (хотя бы один пропуск) или all (все значения пропущены)')
    include_blank = spec.get('include_blank', True)
    if not isinstance(include_blank, bool):
        raise ValueError('include_blank должен быть логическим значением')
    return columns, mode, include_blank


def cleanup_preview(df: pd.DataFrame, spec: dict, *, dataset_id: str, version: int) -> dict:
    columns, mode, include_blank = _validate(df, spec)
    cells = df[columns].isna().copy()
    if include_blank:
        for c in columns:
            if pd.api.types.is_object_dtype(df[c]) or pd.api.types.is_string_dtype(df[c]):
                cells[c] = cells[c] | df[c].astype('string').str.strip().eq('').fillna(False)
    selection = cells.any(axis=1) if mode == 'any' else cells.all(axis=1)
    positions = [int(x) for x in range(len(df)) if bool(selection.iloc[x])]
    # The digest commits to dataset, source version, spec and EXACT row positions.
    canonical = {'dataset_id': dataset_id, 'version': int(version), 'columns': columns,
                 'mode': mode, 'include_blank': include_blank, 'positions': positions}
    token = sha256(json.dumps(canonical, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode()).hexdigest()
    sample = []
    for pos in positions[:30]:
        missing_columns = [c for c in columns if bool(cells.iloc[pos][c])]
        sample.append({'position': pos, 'row': pos + 1, 'missing_columns': missing_columns})
    return {'version': int(version), 'total': len(df), 'removed': len(positions),
            'remaining': len(df)-len(positions), 'columns': columns, 'mode': mode,
            'include_blank': include_blank, 'sample': sample, 'sample_truncated': len(positions)>30,
            'token': token, '_positions': positions}


def without_positions(df: pd.DataFrame, positions: list[int]) -> pd.DataFrame:
    if not positions:
        return df.copy(deep=True)
    keep = pd.Series(True, index=range(len(df)))
    keep.iloc[positions] = False
    return df.iloc[keep.to_numpy()].reset_index(drop=True).copy(deep=True)
