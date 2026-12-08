"""Проверяемый анализ >=3 визитов одних пациентов (complete-case Friedman).

Не заменяет смешанные модели: предполагаются одни и те же пациенты на всех
выбранных визитах, по одному измерению на пациента и визит. Не идентифицирует
пациентов по ФИО; требует ранее подтверждённой схемы ключей.
Данные не мутируются, идентификаторы пациентов не попадают в результаты.
"""
from __future__ import annotations

from itertools import combinations
import math

import numpy as np
import pandas as pd
from scipy import stats

from .identity_manager import _rows, audit_identifiers, validate_spec
from .longitudinal import _numeric, available_visits

MULTI_METHODS = {"friedman": "Критерий Фридмана (3+ повторных визита)"}
MAX_VISITS = 12


def normalized_repeated_plan(df: pd.DataFrame, identity_spec: dict, plan: dict) -> dict:
    """Чёткое описание выборки и метода; порядок визитов сохраняется."""
    schema = validate_spec(df, identity_spec)
    if not schema["visit"]:
        raise ValueError("Необходимо задать ключ визита")
    if not isinstance(plan, dict):
        raise TypeError("План анализа должен быть словарём")
    outcome = plan.get("outcome")
    if not isinstance(outcome, str) or outcome not in df.columns:
        raise ValueError("Укажите существующий показатель")
    if outcome in {column for cols in schema.values() for column in cols}:
        raise ValueError("Ключ пациента/визита нельзя выбирать как показатель")
    visits = plan.get("visits")
    if not isinstance(visits, list) or not 3 <= len(visits) <= MAX_VISITS:
        raise ValueError(f"Требуется от 3 до {MAX_VISITS} выбранных визитов")
    if any(not isinstance(v, list) or len(v) != len(schema["visit"]) or
           any(not isinstance(part, str) or not part.strip() for part in v) for v in visits):
        raise ValueError("Некорректный составной ключ визита")
    if len({tuple(v) for v in visits}) != len(visits):
        raise ValueError("Нельзя выбирать один и тот же визит дважды")
    available = {tuple(v) for v in available_visits(df, schema)}
    if not all(tuple(v) in available for v in visits):
        raise ValueError("Некоторых выбранных визитов нет в таблице")
    if plan.get("method") != "friedman":
        raise ValueError("Для 3+ визитов пока реализован только критерий Фридмана")
    posthoc = plan.get("posthoc", False)
    if not isinstance(posthoc, bool):
        raise ValueError("Параметр попарных сравнений должен быть логическим")
    return {"schema_version": 1, "outcome": outcome,
            "visits": [list(v) for v in visits], "method": "friedman", "posthoc": posthoc}


def _holm_adjust(pvalues: list[float]) -> list[float]:
    """Поправка Холма для всех сравнений; монотонность скорректированных p."""
    if not pvalues:
        return []
    n = len(pvalues)
    order = np.argsort(np.asarray(pvalues))
    result = [0.] * n
    prev = 0.
    for rank, index in enumerate(order):
        prev = max(prev, (n-rank) * pvalues[int(index)])
        result[int(index)] = float(min(1., prev))
    return result


def repeated_visit_analysis(df: pd.DataFrame, identity_spec: dict, plan: dict) -> dict:
    """Friedman по полным блокам. Неполные блоки явно подсчитываются и исключаются."""
    chosen = normalized_repeated_plan(df, identity_spec, plan)
    schema = validate_spec(df, identity_spec)
    audit = audit_identifiers(df, schema)
    if not audit["valid"]:
        raise ValueError("Схема идентификаторов не прошла аудит: " + "; ".join(audit["warnings"]))
    patient_keys = _rows(df, schema["patient"])
    visit_keys = _rows(df, schema["visit"])
    keys = [tuple(v) for v in chosen["visits"]]
    key_set = set(keys)
    selected_mask = pd.Series([v in key_set for v in visit_keys], index=df.index)
    selected_outcome = df.loc[selected_mask, chosen["outcome"]]
    if pd.api.types.is_numeric_dtype(selected_outcome):
        # Не преобразуем исходные float в текст и обратно: округление способно
        # изменить равенство рангов и p-значения Уилкоксона.
        numeric = pd.to_numeric(selected_outcome, errors="coerce")
        invalid = int((selected_outcome.notna() & ~np.isfinite(numeric.fillna(0).astype(float))).sum())
    else:
        numeric, invalid = _numeric(selected_outcome)
    if invalid:
        raise ValueError(f"В выбранных визитах {invalid} некорректных числовых значений")
    if len(numeric) != int(selected_mask.sum()):
        raise RuntimeError("Нарушено соответствие строк и результатов")
    patient_values: dict[tuple[str, ...], dict[tuple[str, ...], float | None]] = {}
    duplicates = 0
    for person, visit, value in zip((p for p, flag in zip(patient_keys, selected_mask) if flag),
                                    (v for v, flag in zip(visit_keys, selected_mask) if flag),
                                    numeric):
        record = patient_values.setdefault(person, {})
        if visit in record:
            duplicates += 1
        else:
            record[visit] = float(value) if pd.notna(value) else None
    if duplicates:
        raise ValueError(f"Найдено {duplicates} повторных записей пациента на одном визите. "
                         "Нужно отдельно определить правило обработки дублей")

    complete = []
    n_incomplete = 0
    n_missing_outcome = 0
    for person_visits in patient_values.values():
        if any(visit not in person_visits for visit in keys):
            n_incomplete += 1
        elif any(person_visits[visit] is None for visit in keys):
            n_missing_outcome += 1
        else:
            complete.append([person_visits[visit] for visit in keys])
    n = len(complete)
    k = len(keys)
    if n < 3:
        raise ValueError(f"Недостаточно пациентов с полными значениями всех визитов: {n}, требуется минимум 3")
    data = np.asarray(complete, dtype=float)  # shape (patient, visit)
    if pd.api.types.is_bool_dtype(selected_outcome) or len(np.unique(data)) <= 2:
        raise ValueError("Для бинарного показателя критерий Фридмана не подходит: "
                         "рассмотрите критерий Кохрана Q для повторных бинарных измерений")
    if not np.isfinite(data).all():
        raise ValueError("Значения содержат бесконечность или переполнение")
    if np.all(np.ptp(data, axis=1) == 0):
        raise ValueError("У всех пациентов одинаковые значения между визитами; "
                         "критерий Фридмана вырожден")
    result = stats.friedmanchisquare(*(data[:, idx] for idx in range(k)))
    statistic = float(result.statistic)
    p_value = float(result.pvalue)
    if not math.isfinite(statistic) or not math.isfinite(p_value):
        raise ValueError("Критерий Фридмана не смог вычислить конечный результат")
    kendall_w = statistic / (n * (k-1))
    if not 0 <= kendall_w <= 1 + 1e-9:
        raise ValueError("Получен некорректный размер эффекта Kendall W")
    warnings = ["Критерий Фридмана использует только пациентов с полными данными на всех выбранных визитах",
                "p критерия Фридмана основано на асимптотическом распределении χ² и требует осторожности при малом n",
                "Значимые различия не доказывают причинное влияние времени или вмешательства"]
    if n < 10:
        warnings.append("Меньше 10 полных блоков: оценка значимости может быть нестабильной")
    if n_incomplete or n_missing_outcome:
        warnings.append(f"Исключены {n_incomplete + n_missing_outcome} пациентов "
                        "из-за отсутствующих визитов или показателей")
    pairwise = []
    if chosen["posthoc"]:
        raw_p = []
        for i, j in combinations(range(k), 2):
            differences = data[:, j] - data[:, i]
            if np.all(differences == 0):
                st_value, p = 0., 1.
                method = "degenerate"
            else:
                nonzero = differences[differences != 0]
                no_ties = len(np.unique(np.abs(nonzero))) == len(nonzero)
                # SciPy auto may trigger a slow permutation test for ties.
                # Exact only when the no-ties/no-zeros assumptions apply.
                # 'approx' работает как минимум начиная с SciPy 1.14,
                # в отличие от нового имени 'asymptotic' (на некоторых версиях).
                method = "exact" if n <= 50 and no_ties and len(nonzero) == n else "approx"
                test = stats.wilcoxon(differences, zero_method="wilcox",
                                      alternative="two-sided", method=method)
                st_value, p = float(test.statistic), float(test.pvalue)
            raw_p.append(p)
            pairwise.append({"first_visit": list(keys[i]),
                             "second_visit": list(keys[j]), "n": n,
                             "mean_difference": float(np.mean(differences)),
                             "statistic": st_value, "p_raw": p,
                             "p_method": method})
        for record, corrected in zip(pairwise, _holm_adjust(raw_p)):
            record["p_holm"] = corrected
        warnings.append("Попарные тесты Уилкоксона рассчитаны на той же полной выборке; p исправлены методом Холма")
        if any(row["p_method"] == "approx" for row in pairwise):
            warnings.append("При совпадающих рангах или нулевых разностях использована асимптотическая "
                            "аппроксимация Уилкоксона; для малых выборок p может быть неточным")
    return {
        "format": 1, "method": "friedman", "outcome": chosen["outcome"],
        "visits": chosen["visits"], "posthoc_requested": chosen["posthoc"],
        "n_selected_rows": int(selected_mask.sum()), "n_patients_any_selected": len(patient_values),
        "n_complete_patients": n, "n_incomplete_visits": n_incomplete,
        "n_missing_outcome": n_missing_outcome, "n_visits": k,
        "per_visit": [{"visit": list(key), "mean": float(np.mean(data[:, i])),
                       "median": float(np.median(data[:, i])),
                       "sd": float(np.std(data[:, i], ddof=1))} for i, key in enumerate(keys)],
        "statistic": statistic, "p": p_value, "kendall_w": float(min(1, kendall_w)),
        "posthoc": pairwise, "warnings": warnings,
    }
