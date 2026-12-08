"""Консервативная проверка идентификаторов перед статистическим анализом.

Не заменяет определение статистических ролей: предупреждает о потенциальном
использовании ключей пациента/записи в качестве непрерывных измерений.
"""
from __future__ import annotations
import re
import pandas as pd

EXACT = {'id', 'idx', 'uuid', 'guid', 'patient', 'participant', 'subject', 'record',
         'patient_id', 'participant_id', 'subject_id', 'record_id', 'person_id',
         'пациент', 'участник', 'испытуемый', 'испытуемого', 'фио', 'идентификатор',
         'номер', 'номер пациента', 'код пациента', 'id пациента', 'id пациента/визита'}
ID_TOKEN = re.compile(r'(^|[\s_\-/])(id|uuid|guid|identifier|фио|идентификатор)(?=$|[\s_\-/])', re.I)
LEADING_ZEROS = re.compile(r'^[-+]?0\d+$')


def identifier_hints(df: pd.DataFrame) -> dict[str, str]:
    """Возвращает причины для подозрительных ключевых переменных."""
    out = {}
    for col in df.columns:
        s = df[col].dropna()
        if s.empty:
            continue
        name = str(col).strip().casefold()
        unique = s.nunique(dropna=True)
        distinct_ratio = unique / max(len(s), 1)
        as_text = s.astype('string').str.strip()
        zero_codes = bool(as_text.str.match(LEADING_ZEROS, na=False).any())
        if zero_codes:
            out[str(col)] = 'Встречаются коды с ведущими нулями; столбец может содержать идентификаторы.'
        elif (name in EXACT or ID_TOKEN.search(name)) and (distinct_ratio >= .75 or name in {'фио', 'id', 'uuid', 'guid'}):
            out[str(col)] = 'Название и уникальность значений указывают на идентификатор наблюдения.'
    return out


def check_analysis_identifiers(df: pd.DataFrame, plan: dict, *, confirmed: bool = False) -> list[str]:
    suspicious = identifier_hints(df)
    selected = [c for c in plan.get('columns', []) if c in suspicious]
    if selected and not confirmed:
        raise ValueError('В анализ выбраны вероятные идентификаторы: ' + ', '.join(selected) +
                         '. Используйте исследовательские показатели или явно подтвердите анализ кодов.')
    return selected
