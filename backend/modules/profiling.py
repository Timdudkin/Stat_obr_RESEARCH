"""Определение статистической роли каждой колонки (не путать с dtype)."""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

ROLE_LABELS = {
    "continuous": "Непрерывная",
    "count": "Счётная",
    "ordinal": "Порядковая",
    "binary": "Бинарная",
    "nominal": "Номинальная",
    "datetime": "Дата/время",
    "identifier": "Идентификатор",
    "text": "Текст / слишком много категорий",
    "constant": "Константа",
    "empty": "Пустая",
}
ROLE_KIND = {
    "continuous": "num", "count": "num", "ordinal": "ord",
    "binary": "cat", "nominal": "cat", "datetime": "time",
}  # остальные роли -> "skip" (в анализе не участвуют)
KIND_ORDER = {"time": 0, "cat": 1, "ord": 2, "num": 3}

_ID_HINT = re.compile(r"(^|[\s_\-])(id|idx|index|guid|uuid|№|номер|код)($|[\s_\-])", re.I)
_DATE_RE = re.compile(r"^\s*\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}([ T]\d{1,2}:\d{2}(:\d{2})?)?\s*$")


@dataclass
class ColumnProfile:
    name: str
    role: str
    n_valid: int
    n_missing: int
    n_unique: int
    note: str = ""
    auto_role: str = ""

    @property
    def kind(self) -> str:
        return ROLE_KIND.get(self.role, "skip")


# ----------------------------------------------------------------------------
# Преобразования
# ----------------------------------------------------------------------------
def _is_text(s: pd.Series) -> bool:
    return s.dtype == object or pd.api.types.is_string_dtype(s) or isinstance(s.dtype, pd.CategoricalDtype)


def _is_number(s: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)


def to_num(s: pd.Series) -> pd.Series:
    txt = s.astype(str).str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(txt, errors="coerce").astype("float64")


def to_datetime(s: pd.Series) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(s, errors="coerce", dayfirst=True, format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(s, errors="coerce", dayfirst=True)


def _looks_like_date(nn: pd.Series) -> bool:
    sample = nn.astype(str).head(200)
    return len(sample) > 0 and sample.str.match(_DATE_RE).mean() >= 0.9


def labels(s: pd.Series) -> pd.Series:
    """Категории как строки ('1', а не '1.0'); пропуски остаются NaN."""
    if _is_number(s):
        x = pd.to_numeric(s, errors="coerce")
        if x.notna().any() and (x.dropna() % 1 == 0).all():
            return x.astype("Int64").astype(str).where(x.notna())
    return s.astype(str).str.strip().where(s.notna())


# ----------------------------------------------------------------------------
# Классификация
# ----------------------------------------------------------------------------
def classify_series(name: str, s: pd.Series) -> ColumnProfile:
    nn = s.dropna()
    if _is_text(s):
        nn = nn[nn.astype(str).str.strip() != ""]
    n_valid, n_missing = len(nn), len(s) - len(nn)
    try:
        n_unique = int(nn.nunique())
    except TypeError:  # списки/словари
        nn = nn.astype(str)
        n_unique = int(nn.nunique())

    def mk(role, note=""):
        return ColumnProfile(name, role, n_valid, n_missing, n_unique, note, role)

    if n_valid == 0:
        return mk("empty", "все значения пропущены")
    if n_unique == 1:
        return mk("constant", "одно и то же значение во всех строках")
    if pd.api.types.is_datetime64_any_dtype(s):
        return mk("datetime")
    if pd.api.types.is_bool_dtype(s) or n_unique == 2:
        return mk("binary")

    is_num, x, note = _is_number(s), None, ""
    if is_num:
        x = nn.astype(float)
    elif _is_text(s):
        if _looks_like_date(nn):
            if to_datetime(nn).notna().mean() >= 0.9:
                return mk("datetime", "даты, записанные как текст")
        else:
            conv = to_num(nn)
            if conv.notna().mean() >= 0.95:
                is_num, x, note = True, conv.dropna(), "числа, записанные как текст"

    if is_num:
        integer_like = bool(np.all(np.isclose(x, np.round(x))))
        if (integer_like and n_valid >= 20 and n_unique / n_valid >= 0.98
                and (_ID_HINT.search(name) or x.is_monotonic_increasing or x.is_monotonic_decreasing)):
            return mk("identifier", "почти все значения уникальны, похоже на номер/ID")
        if integer_like and n_unique <= 7:
            return mk("ordinal", "мало уровней: шкала или категории? Проверьте роль")
        if integer_like and x.min() >= 0 and n_unique > 7 and x.skew() > 1 and x.mean() < 30:
            return mk("count", "целые неотрицательные, правая асимметрия")
        return mk("continuous", note)

    ratio = n_unique / n_valid
    if n_valid >= 20 and ratio >= 0.9:
        return mk("text", "почти все значения уникальны")
    if n_unique <= 30:
        return mk("nominal", note)
    return mk("text", f"{n_unique} категорий, слишком много для анализа")


def classify(df: pd.DataFrame) -> dict:
    return {c: classify_series(str(c), df[c]) for c in df.columns}


def apply_overrides(profiles: dict, overrides: dict) -> dict:
    out = dict(profiles)
    for col, role in overrides.items():
        if col in out and role in ROLE_LABELS and out[col].role != role:
            p = out[col]
            out[col] = replace(p, role=role, note=(p.note + " " if p.note else "") + "(роль задана вручную)")
    return out


def canonical_order(cols, kinds) -> list:
    """Стабильная сортировка: время < категории < порядковые < числа."""
    return sorted(cols, key=lambda c: KIND_ORDER.get(kinds[c], 9))


# ----------------------------------------------------------------------------
# Подготовка данных под роль
# ----------------------------------------------------------------------------
def prepare_series(s: pd.Series, prof: ColumnProfile) -> pd.Series:
    k = prof.kind
    if k == "num":
        return (s if _is_number(s) else to_num(s)).astype("float64")
    if k == "ord":
        x = s if _is_number(s) else to_num(s)
        if s.notna().sum() and x.notna().sum() / s.notna().sum() >= 0.95:
            return x.astype("float64")
        cats = sorted(s.dropna().astype(str).unique())  # порядок по алфавиту: предупреждаем в UI
        codes = pd.Categorical(s.astype(str).where(s.notna()), categories=cats).codes.astype("float64")
        codes[codes < 0] = np.nan
        return pd.Series(codes, index=s.index)
    if k == "time":
        return s if pd.api.types.is_datetime64_any_dtype(s) else to_datetime(s)
    if k == "cat":
        return labels(s)
    raise ValueError(f"Колонка '{prof.name}' с ролью «{ROLE_LABELS[prof.role]}» не участвует в анализе")


def build_frame(df: pd.DataFrame, profiles: dict, cols) -> pd.DataFrame:
    """Подготовленные колонки, только полные строки по выбранным колонкам."""
    data = {}
    for c in cols:
        ser = prepare_series(df[c].reset_index(drop=True), profiles[c])
        if isinstance(ser, np.ndarray):
            ser = pd.Series(ser)
        data[c] = ser
    frame = pd.DataFrame(data)
    frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
    return frame.reset_index(drop=True)
