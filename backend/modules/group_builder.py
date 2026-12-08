"""Пользовательские группы для сравнения графиков, без изменения исходной таблицы."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd


SOURCES = {"conditions": "По условиям", "rows": "По номерам строк", "columns": "По столбцам"}
OPS = {"eq": "Равно", "ne": "Не равно", "between": "В диапазоне", "contains": "Содержит текст",
       "missing": "Пусто", "filled": "Заполнено"}


def parse_rows(spec: str, total: int) -> tuple[set[int], list[str]]:
    """Номера с 1, диапазоны включительно; возвращает позиции с 0 и ошибки."""
    selected, bad = set(), []
    for token in re.split(r"[,;]", spec):
        token = token.strip()
        if not token:
            continue
        match = re.fullmatch(r"(\d+)\s*-\s*(\d+)", token)
        try:
            if match:
                lo, hi = int(match[1]), int(match[2])
                if not 1 <= lo <= hi:
                    raise ValueError
                if lo <= total:
                    selected.update(range(lo - 1, min(hi, total)))
            else:
                index = int(token)
                if index < 1:
                    raise ValueError
                if index <= total:
                    selected.add(index - 1)
        except ValueError:
            bad.append(token)
    return selected, bad


def _to_number(value: str) -> float | None:
    try:
        result = float(str(value).strip().replace(",", "."))
        return result if np.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def condition_mask(df: pd.DataFrame, condition: dict) -> pd.Series:
    """Проверка условия с явно определённой семантикой пропусков."""
    column = condition["column"]
    if column not in df.columns:
        raise ValueError(f"Нет столбца «{column}»")
    series = df[column]
    op = condition["operator"]
    if op == "missing":
        return series.isna() | series.astype("string").str.strip().eq("").fillna(False)
    if op == "filled":
        return ~condition_mask(df, {"column": column, "operator": "missing"})

    value = str(condition.get("value", ""))
    if op == "contains":
        if not value:
            raise ValueError(f"Укажите искомый текст для «{column}»")
        return series.astype("string").str.contains(value, case=False, regex=False, na=False).fillna(False)

    numeric = pd.to_numeric(series.astype("string").str.replace(",", ".", regex=False), errors="coerce")
    nonmissing = series.notna()
    numeric_type = pd.api.types.is_numeric_dtype(series)
    if op == "between":
        lo, hi = _to_number(condition.get("lower", "")), _to_number(condition.get("upper", ""))
        if lo is None or hi is None or lo > hi:
            raise ValueError(f"Некорректный числовой диапазон для «{column}»")
        return numeric.between(lo, hi).fillna(False)
    if op not in ("eq", "ne"):
        raise ValueError(f"Неизвестное условие: {op}")
    if not value.strip():
        raise ValueError(f"Укажите значение для «{column}»")
    v = _to_number(value)
    if numeric_type and v is None:
        match = pd.Series(False, index=df.index)
    elif v is not None and (numeric_type or numeric.notna().sum() == nonmissing.sum()):
        match = numeric.eq(v).fillna(False)
    else:
        match = series.astype("string").str.strip().eq(value.strip()).fillna(False)
    return (match if op == "eq" else ~match) & nonmissing


def group_mask(df: pd.DataFrame, spec: dict, total_rows: int) -> pd.Series:
    """Маска по индексу исходного DataFrame; строковые диапазоны — номера в полной таблице."""
    source = spec["source"]
    if source == "ids":
        from core.identity_manager import ID_COLUMNS
        tier = spec.get("id_tier")
        if tier not in ID_COLUMNS or ID_COLUMNS[tier] not in df.columns:
            raise ValueError("Недоступны проверенные идентификаторы наблюдений для этой версии")
        members = spec.get("member_ids")
        if (not isinstance(members, list) or not members or len(members) != len(set(members))
                or any(not isinstance(m, str) for m in members)):
            raise ValueError("Некорректные ID зафиксированной группы")
        col = ID_COLUMNS[tier]
        if not df[col].is_unique:
            raise ValueError("Служебный ID не уникален — проверить состав группы невозможно")
        return df[col].isin(members)
    if source == "columns":
        return pd.Series(True, index=df.index)
    if source == "rows":
        rows, bad = parse_rows(spec.get("rows", ""), total_rows)
        if bad:
            raise ValueError("Некорректные номера строк: " + ", ".join(bad))
        return pd.Series(df.index.isin(rows), index=df.index)
    if source == "conditions":
        conditions = spec.get("conditions", [])
        if not conditions:
            raise ValueError("В группе нет условий")
        masks = [condition_mask(df, c) for c in conditions]
        result = masks[0]
        for mask in masks[1:]:
            result = (result & mask) if spec.get("join", "and") == "and" else (result | mask)
        return result.fillna(False)
    raise ValueError(f"Неизвестный способ формирования группы: {source}")


def build_overlay_frame(df_view: pd.DataFrame, specs: list[dict], profiles: dict,
                        total_rows: int) -> tuple[pd.DataFrame, list[str]]:
    """Объединяет несколько групп в три колонки без мутации исходных данных."""
    from modules.profiling import build_frame

    pieces, warnings = [], []
    for spec in specs:
        name = spec["name"]
        try:
            selected = df_view.loc[group_mask(df_view, spec, total_rows)]
            x, y = spec["x"], spec["y"]
            if x == y or x not in selected or y not in selected:
                raise ValueError("Нужны два разных существующих столбца X и Y")
            prepared = build_frame(selected, profiles, [x, y])
            if prepared.empty:
                warnings.append(f"«{name}»: нет полных наблюдений после отбора")
                continue
            part = prepared[[x, y]].rename(columns={x: "X", y: "Y"}).copy()
            part.insert(0, "Группа", name)
            pieces.append(part)
        except (ValueError, TypeError, KeyError) as e:
            warnings.append(f"«{name}»: {e}")
    return (pd.concat(pieces, ignore_index=True) if pieces
            else pd.DataFrame(columns=["Группа", "X", "Y"])), warnings


def validate_imported_groups(items: object, df: pd.DataFrame, numeric_cols: list[str]) -> list[dict]:
    """Проверяет импортируемые определения; ничего не исполняет и не меняет."""
    if not isinstance(items, list) or not 1 <= len(items) <= 12:
        raise ValueError("Нужен список из 1–12 групп")
    result, names = [], set()
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Группа {i}: неверный формат")
        name = item.get("name")
        x, y = item.get("x"), item.get("y")
        source = item.get("source")
        if not isinstance(name, str) or not name.strip() or len(name) > 100 or name.strip() in names:
            raise ValueError(f"Группа {i}: пустое, повторяющееся или слишком длинное имя")
        if x not in numeric_cols or y not in numeric_cols or x == y:
            raise ValueError(f"Группа «{name}»: X/Y должны быть различными числовыми столбцами")
        if source not in SOURCES:
            raise ValueError(f"Группа «{name}»: неизвестный способ формирования")
        spec = {"id": f"group_{i}", "name": name.strip(), "source": source, "x": x, "y": y}
        if source == "rows":
            rows_text = item.get("rows", "")
            if not isinstance(rows_text, str):
                raise ValueError(f"Группа «{name}»: список строк должен быть текстом")
            rows, bad = parse_rows(rows_text, len(df))
            if bad or not rows:
                raise ValueError(f"Группа «{name}»: некорректные номера строк")
            spec["rows"] = rows_text
        elif source == "conditions":
            conds = item.get("conditions", [])
            join = item.get("join", "and")
            if not isinstance(conds, list) or not 1 <= len(conds) <= 6 or join not in ("and", "or"):
                raise ValueError(f"Группа «{name}»: некорректное объединение условий")
            safe_conditions = []
            for c in conds:
                if not isinstance(c, dict) or c.get("column") not in df.columns or c.get("operator") not in OPS:
                    raise ValueError(f"Группа «{name}»: неизвестная колонка или операция")
                safe_conditions.append({k: c[k] for k in ("column", "operator", "value", "lower", "upper") if k in c})
            spec["join"], spec["conditions"] = join, safe_conditions
            group_mask(df, spec, len(df))
        result.append(spec)
        names.add(name.strip())
    return result
