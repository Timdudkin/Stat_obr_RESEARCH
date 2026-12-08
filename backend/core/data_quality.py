"""Неразрушающая подготовка массовых замен и числовых лимитов.
Все операции вызываются сначала в режиме preview, затем с той же версией
повторно вычисляются сервером перед commit. Исходный DataFrame не меняется.
"""
from __future__ import annotations
import math
import numpy as np
import pandas as pd
from core.cell_editor import _convert


def _eq(series: pd.Series, original) -> pd.Series:
    if original is None or str(original).strip().casefold() in ('nan','null','<пусто>'):
        return series.isna() | series.astype('string').str.strip().eq('').fillna(False)
    val = str(original).strip()
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        try:
            n=float(val.replace(',','.'))
            if math.isfinite(n): return series.eq(n).fillna(False)
        except ValueError: pass
    return series.astype('string').str.strip().eq(val).fillna(False)


def replacement_preview(df: pd.DataFrame, rules: list[dict]):
    if not isinstance(rules, list) or not 1<=len(rules)<=50:
        raise ValueError('Укажите от одного до 50 правил замены')
    work=df.copy(deep=True)
    report=[]
    total=0
    for i, rule in enumerate(rules):
        if not isinstance(rule,dict):
            raise ValueError('Каждое правило должно быть объектом')
        col=rule.get('column')
        if col not in work.columns: raise ValueError(f'Отсутствует столбец {col}')
        mask=_eq(work[col],rule.get('old'))
        n=int(mask.sum())
        raw_new=rule.get('new')
        if raw_new is not None and not isinstance(raw_new,str):
            raise ValueError('Новое значение должно быть строкой или null')
        if raw_new is None or (isinstance(raw_new,str) and raw_new.strip().casefold()=='nan'):
            val=pd.NA
        else:
            val=_convert(work[col],raw_new)
        if n:
            if val is pd.NA and pd.api.types.is_integer_dtype(work[col]):
                work[col]=work[col].astype('Int64')
            elif val is pd.NA and pd.api.types.is_bool_dtype(work[col]):
                work[col]=work[col].astype('boolean')
            work.loc[mask,col]=val
        total+=n
        report.append({'rule':i+1,'column':col,'old':rule.get('old'), 'new':raw_new,'affected':n})
    return {'frame':work,'total':total,'rules':report}


def limits_preview(df: pd.DataFrame, bounds: dict):
    if not isinstance(bounds,dict) or not 1<=len(bounds)<=100:
        raise ValueError('Задайте границы для 1–100 столбцов')
    work=df.copy(deep=True)
    report=[]
    total=0
    for col,limits in bounds.items():
        if col not in work.columns or not pd.api.types.is_numeric_dtype(work[col]):
            raise ValueError(f'Числовой столбец «{col}» не найден')
        if not isinstance(limits,dict): raise ValueError('Границы должны быть объектом')
        try:
            low=float(str(limits['low']).replace(',','.'));high=float(str(limits['high']).replace(',','.'))
        except (KeyError,TypeError,ValueError):
            raise ValueError('Требуются числовые границы low/high') from None
        if not math.isfinite(low) or not math.isfinite(high) or low>high:
            raise ValueError('Границы должны быть конечными и упорядоченными')
        mask=((work[col]<low)|(work[col]>high)).fillna(False)
        n=int(mask.sum())
        if n:
            if pd.api.types.is_integer_dtype(work[col]): work[col]=work[col].astype('Int64')
            work.loc[mask,col]=pd.NA
        total+=n
        report.append({'column':col,'low':low,'high':high,'affected':n})
    return {'frame':work,'total':total,'bounds':report}
