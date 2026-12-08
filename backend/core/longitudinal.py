"""Проверяемое сравнение двух визитов одних и тех же участников.

Вход: Long-format DataFrame и ЯВНО подтверждённая схема ключей пациента/визита.
Не пытается угадывать пары по ФИО/порядку строк, НЕ усредняет дубли и НЕ
переводит повторные измерения в независимые группы. Анализ не меняет данные.
"""
from __future__ import annotations

import json
import math
from collections import Counter

import numpy as np
import pandas as pd
from scipy import stats

from .identity_manager import _rows, audit_identifiers, validate_spec

METHODS = {"paired_t": "Парный t-критерий", "wilcoxon": "Критерий Уилкоксона"}


def available_visits(df: pd.DataFrame, identity_spec: dict) -> list[list[str]]:
    """Уникальные составные значения ключа визита, без привязки к номеру строки."""
    scheme = validate_spec(df, identity_spec)
    if not scheme["visit"]:
        raise ValueError("Для парного анализа необходим ключ визита")
    visits = _rows(df, scheme["visit"])
    return [list(key) for key in sorted({key for key in visits if key is not None})]


def normalized_paired_plan(df: pd.DataFrame, identity_spec: dict, spec: dict) -> dict:
    """План должен быть JSON-сериализуемым и однозначно определять сравнение."""
    scheme = validate_spec(df, identity_spec)
    if not scheme["visit"]:
        raise ValueError("Нужны проверенные ключи пациента и визита")
    if not isinstance(spec, dict):
        raise TypeError("План анализа должен быть словарём")
    outcome = spec.get("outcome")
    if not isinstance(outcome, str) or outcome not in df.columns:
        raise ValueError("Укажите существующий числовой показатель")
    if outcome in {x for cols in scheme.values() for x in cols}:
        raise ValueError("Ключевые столбцы нельзя анализировать как результат измерения")
    selected = []
    for field in ("baseline", "followup"):
        value = spec.get(field)
        if not isinstance(value, list) or len(value) != len(scheme["visit"]) or any(
            not isinstance(x, str) or not x.strip() for x in value
        ):
            raise ValueError(f"Неверный составной ключ визита: {field}")
        selected.append(value)
    if selected[0] == selected[1]:
        raise ValueError("Для сравнения требуются два разных визита")
    observed = available_visits(df, scheme)
    if any(value not in observed for value in selected):
        raise ValueError("Выбранный визит отсутствует в данных")
    method = spec.get("method")
    if method not in METHODS:
        raise ValueError("Нужно явно выбрать статистический метод")
    return {"schema_version": 1, "outcome": outcome, "baseline": selected[0],
            "followup": selected[1], "method": method}


def _numeric(series: pd.Series) -> tuple[pd.Series, int]:
    """Различаем пропуск и нераспознанное число; десятичная запятая допустима."""
    text = series.astype("string").str.strip().str.replace(",", ".", regex=False)
    missing = series.isna() | text.eq("").fillna(False)
    numeric = pd.to_numeric(text.mask(missing), errors="coerce")
    invalid = (~missing & (~numeric.notna() | ~np.isfinite(numeric.fillna(0).astype(float)))).fillna(False)
    return numeric, int(invalid.sum())


def paired_visit_analysis(df: pd.DataFrame, identity_spec: dict, plan: dict) -> dict:
    """Сопоставить пациента с собой; блокировать повторные строки на один визит.

    В результирующем dict — только агрегаты, без идентификаторов/ФИО пациента.
    """
    parsed = normalized_paired_plan(df, identity_spec, plan)
    scheme = validate_spec(df, identity_spec)
    audit = audit_identifiers(df, scheme)
    if not audit["valid"]:
        raise ValueError("Схема ID не прошла проверку: " + "; ".join(audit["warnings"]))
    patients = _rows(df, scheme["patient"])
    visits = _rows(df, scheme["visit"])
    b, f = tuple(parsed["baseline"]), tuple(parsed["followup"])
    target = {b, f}
    values, bad_numeric = _numeric(df[parsed["outcome"]])
    if bad_numeric:
        raise ValueError(f"В показателе найдено {bad_numeric} некорректных чисел. Исправьте данные перед расчётом")
    pairs: dict[tuple[str, ...], dict] = {}
    duplicate_pairs = 0
    selected_rows = 0
    for patient, visit, outcome in zip(patients, visits, values):
        if visit not in target:
            continue
        selected_rows += 1
        slots = pairs.setdefault(patient, {})
        if visit in slots:
            duplicate_pairs += 1
        else:
            slots[visit] = float(outcome) if pd.notna(outcome) else None
    if duplicate_pairs:
        raise ValueError(
            f"Найдено {duplicate_pairs} повторных записей для одного пациента и визита. "
            "Без явного правила агрегации парный тест недопустим"
        )
    baseline_only = followup_only = missing_values = 0
    before, after = [], []
    for slots in pairs.values():
        if b not in slots:
            followup_only += 1
        elif f not in slots:
            baseline_only += 1
        elif slots[b] is None or slots[f] is None:
            missing_values += 1
        else:
            before.append(slots[b])
            after.append(slots[f])
    n = len(before)
    if n < 3:
        raise ValueError(f"Недостаточно полных пар: {n}. Для теста требуется минимум 3")
    a, z = np.asarray(before, dtype=float), np.asarray(after, dtype=float)
    diff = z - a
    if not np.isfinite(diff).all():
        raise ValueError("Переполнение числовых значений при вычислении разностей")
    sd = float(np.std(diff, ddof=1))
    mean_diff = float(np.mean(diff))
    median_diff = float(np.median(diff))
    warnings = []
    if n < 10:
        warnings.append("Меньше 10 полных пар: оценка неопределённости может быть нестабильной")
    excluded = baseline_only + followup_only + missing_values
    if excluded:
        warnings.append(f"Не вошли в парный тест {excluded} участников: отсутствует визит или значение")
    if parsed["method"] == "paired_t":
        if sd == 0:
            raise ValueError("Разности между визитами постоянны; t-критерий неприменим без разброса разностей")
        computed = stats.ttest_rel(z, a)
        se = sd / math.sqrt(n)
        half = float(stats.t.ppf(0.975, n - 1)) * se
        confidence = [mean_diff - half, mean_diff + half]
        effect = mean_diff / sd  # Cohen's dz; НЕ независимый Cohen d
        statistic = float(computed.statistic)
        p_value = float(computed.pvalue)
        warnings.append("Парный t-критерий предполагает приблизительную нормальность разностей, не каждого визита")
    else:
        if np.all(diff == 0):
            statistic, p_value = 0.0, 1.0
            warnings.append("Все разности равны нулю; p=1 дано для описания, тест вырожден")
        else:
            computed = stats.wilcoxon(diff, zero_method="wilcox", alternative="two-sided", method="auto")
            statistic, p_value = float(computed.statistic), float(computed.pvalue)
        confidence = None
        effect = None
        warnings.append("Критерий Уилкоксона проверяет симметричное распределение парных разностей вокруг нуля")
    return {
        "format": 1, "method": parsed["method"], "outcome": parsed["outcome"],
        "baseline": parsed["baseline"], "followup": parsed["followup"],
        "n_rows_selected": selected_rows, "n_patients_selected": len(pairs),
        "n_complete_pairs": n, "n_baseline_only": baseline_only,
        "n_followup_only": followup_only, "n_missing_outcome": missing_values,
        "baseline_mean": float(np.mean(a)), "followup_mean": float(np.mean(z)),
        "mean_change": mean_diff, "median_change": median_diff,
        "sd_change": sd, "statistic": statistic, "p": p_value,
        "mean_change_ci95": confidence, "cohen_dz": effect,
        "warnings": warnings,
    }
