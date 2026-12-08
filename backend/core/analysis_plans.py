"""Воспроизводимые параметры исследования (без Streamlit и выполнения JSON-кода).

V2: колонки, роли, фильтр, парность, тип графика и выбранный алгоритм
(тест по-прежнему выбирается stats_tests.run_test). Сравнение результатов
с предыдущим запуском требует той же версии входных данных.
"""
from __future__ import annotations

import math
import pandas as pd

from modules import profiling as P, recommend as R, stats_tests as S

FILTER_MODES = {"all", "rows", "range", "values"}


def normalized_plan(spec: dict, df: pd.DataFrame) -> dict:
    if not isinstance(spec, dict):
        raise TypeError("Настройки исследования должны быть объектом")
    cols = spec.get("columns", [])
    if not isinstance(cols, list) or not 1 <= len(cols) <= 4 or len(set(cols)) != len(cols):
        raise ValueError("Нужно от 1 до 4 разных переменных")
    if any(not isinstance(c, str) or c not in df.columns for c in cols):
        raise ValueError("В настройках есть отсутствующие столбцы")
    roles = spec.get("roles", {})
    if not isinstance(roles, dict) or any(k not in df.columns or v not in P.ROLE_LABELS for k, v in roles.items()):
        raise ValueError("Некорректные статистические роли переменных")
    filtr = spec.get("row_filter", {"mode": "all"})
    if not isinstance(filtr, dict) or filtr.get("mode") not in FILTER_MODES:
        raise ValueError("Недопустимый фильтр")
    mode = filtr["mode"]
    out_filter = {"mode": mode}
    if mode == "rows":
        # Номера 0-based, как в интерфейсе фильтра; по исходному DataFrame.
        numbers = filtr.get("rows", [])
        if not isinstance(numbers, list) or any(type(n) is not int or n < 0 or n >= len(df) for n in numbers):
            raise ValueError("Неверные номера строк в фильтре")
        out_filter["rows"] = sorted(set(numbers))
    if mode in {"range", "values"}:
        column = filtr.get("column")
        if not isinstance(column, str) or column not in df.columns:
            raise ValueError("В фильтре отсутствует столбец")
        out_filter["column"] = column
        if mode == "range":
            try:
                low, high = float(filtr["lower"]), float(filtr["upper"])
            except (KeyError, ValueError, TypeError):
                raise ValueError("Задайте числовые границы фильтра") from None
            if not math.isfinite(low) or not math.isfinite(high) or low > high:
                raise ValueError("Некорректный числовой диапазон")
            if not pd.api.types.is_numeric_dtype(df[column]):
                raise ValueError("Диапазон применим только к числовому столбцу")
            data = pd.to_numeric(df[column], errors="coerce").dropna()
            if data.empty or low < float(data.min()) or high > float(data.max()):
                raise ValueError("Диапазон выходит за пределы исходной таблицы")
            if pd.api.types.is_integer_dtype(df[column]) and not (low.is_integer() and high.is_integer()):
                raise ValueError("Для целочисленного столбца используйте целые границы")
            out_filter.update(lower=low, upper=high)
        else:
            vals = filtr.get("values", [])
            if not isinstance(vals, list) or any(not isinstance(v, str) for v in vals):
                raise ValueError("Значения фильтра должны быть текстом")
            available = set(df[column].dropna().astype(str).unique())
            if any(v not in available for v in vals):
                raise ValueError("Фильтр содержит отсутствующие значения")
            out_filter["values"] = list(dict.fromkeys(vals))
    if spec.get("schema_version", 2) not in (1, 2):
        raise ValueError("Неизвестная версия сценария анализа")
    if spec.get("test_mode", "auto") != "auto":
        raise ValueError("Поддерживается только автоматический подбор статистического теста")
    if float(spec.get("alpha", S.ALPHA)) != S.ALPHA:
        raise ValueError("Используется фиксированный уровень значимости из stats_tests")
    paired = spec.get("paired", False)
    if not isinstance(paired, bool):
        raise ValueError("Параметр парности должен быть логическим")
    chart = spec.get("chart")
    if chart is not None and not isinstance(chart, str):
        raise ValueError("Тип графика должен быть строкой")
    return {"schema_version": 2, "columns": cols, "roles": dict(roles),
            "row_filter": out_filter, "paired": paired, "chart": chart,
            "test_mode": "auto", "alpha": S.ALPHA}


def filtered_frame(df: pd.DataFrame, filter_spec: dict) -> pd.DataFrame:
    mode = filter_spec["mode"]
    if mode == "rows":
        return df.iloc[filter_spec["rows"]]
    if mode == "range":
        return df.loc[pd.to_numeric(df[filter_spec["column"]], errors="coerce")
                      .between(filter_spec["lower"], filter_spec["upper"]).fillna(False)]
    if mode == "values":
        selected = filter_spec["values"]
        return df[df[filter_spec["column"]].astype(str).isin(selected)] if selected else df
    return df


def run_analysis_plan(df: pd.DataFrame, spec: dict) -> dict:
    """Снова вычислить статистику без UI, с зарегистрированными параметрами."""
    plan = normalized_plan(spec, df)
    profiles = P.apply_overrides(P.classify(df), plan["roles"])
    cols = plan["columns"]
    if any(profiles[c].kind == "skip" for c in cols):
        raise ValueError("Одна из переменных исключена статистической ролью")
    kinds = {c: profiles[c].kind for c in cols}
    ordered = P.canonical_order(cols, kinds)
    frame = P.build_frame(filtered_frame(df, plan["row_filter"]), profiles, ordered)
    if len(frame) < 3:
        raise ValueError("Недостаточно полных наблюдений для анализа")
    if plan["paired"] and (len(ordered) != 2 or any(kinds[c] != "num" for c in ordered)):
        raise ValueError("Парность допускается только для двух числовых переменных")
    result = S.run_test(frame, ordered, kinds, paired=plan["paired"])
    fig = None
    chart = plan["chart"]
    if chart is not None:
        context, recommendations = R.recommend(frame, ordered, kinds, profiles)
        if chart not in {r.chart for r in recommendations}:
            raise ValueError("Указанный график не применим к данным")
        fig = R.render(chart, frame, ordered, kinds, context)
    return {"plan": plan, "frame": frame, "result": result, "figure": fig,
            "n": len(frame), "columns": ordered}
