"""Массовый анализ пересекающихся признаков патологии и стабилометрии.

Чистые расчёты отдельно от Streamlit; каждый вопрос — бинарный признак > 0.
Результаты являются ассоциациями, а не причинно-следственными выводами.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
import re


def add_open_closed_deltas(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Виртуальные Δ=закрытые−открытые для пар колонок (о)/(з), (o)/(з)."""
    result = df.copy()
    delta_columns = []
    pairs = {}
    for name in df.columns:
        text = str(name)
        opened = re.search(r"\([оo]\)", text, flags=re.IGNORECASE)
        closed = re.search(r"\([зz]\)", text, flags=re.IGNORECASE)
        if opened:
            key = text[:opened.start()] + "(*)" + text[opened.end():]
            pairs.setdefault(key, {})["open"] = name
        elif closed:
            key = text[:closed.start()] + "(*)" + text[closed.end():]
            pairs.setdefault(key, {})["closed"] = name
    for key, pair in pairs.items():
        if "open" not in pair or "closed" not in pair:
            continue
        name = f"Δ {key.replace('(*)', '(з−о)')}"
        if name in result.columns:
            continue
        result[name] = (pd.to_numeric(df[pair["closed"]], errors="coerce")
                        - pd.to_numeric(df[pair["open"]], errors="coerce"))
        delta_columns.append(name)
    return result, delta_columns


def presence(series: pd.Series) -> pd.Series:
    """1/True/положительное число = есть признак; 0/False = нет; иначе NA."""
    converted = pd.to_numeric(series, errors="coerce")
    textual = series.astype("string").str.strip().str.casefold()
    converted = converted.mask(textual.isin(["да", "есть", "yes", "true"]), 1)
    converted = converted.mask(textual.isin(["нет", "отсутствует", "no", "false"]), 0)
    return (converted > 0).where(converted.notna()).astype("boolean")


def audit_encodings(df: pd.DataFrame, pathologies: list[str]) -> pd.DataFrame:
    """Перед анализом проверяет, что ноль/положительные числа осмысленны."""
    result = []
    for column in pathologies:
        raw = df[column]
        flag = presence(raw)
        valid = flag.notna()
        positive_numeric = pd.to_numeric(raw, errors="coerce")
        distinct_positive = sorted(positive_numeric[positive_numeric > 0].dropna().unique())
        undecoded = int((raw.notna() & ~valid).sum())
        yes = int(flag.eq(True).sum())
        no = int(flag.eq(False).sum())
        issues = []
        if undecoded:
            issues.append(f"Нераспознанных ответов: {undecoded}")
        if len(distinct_positive) > 1:
            issues.append("Есть несколько положительных кодов — проверьте их смысл")
        if yes < 8 or no < 8:
            issues.append("Малая группа (менее 8)")
        result.append({"Признак": column, "Есть": yes, "Нет": no,
                       "Пропуск/неизвестно": int((~valid).sum()),
                       "Положительные коды": ", ".join(map(str, distinct_positive[:8])),
                       "Статус": "Проверить" if issues else "OK",
                       "Комментарий": "; ".join(issues)})
    return pd.DataFrame(result)


def _effect_summary(values_a: np.ndarray, values_b: np.ndarray) -> tuple[float, float]:
    effect = float(np.mean(values_a) - np.mean(values_b))
    if len(values_a) < 2 or len(values_b) < 2:
        return effect, np.nan
    p = float(stats.ttest_ind(values_a, values_b, equal_var=False).pvalue)
    return effect, p


def diagnose_level(df: pd.DataFrame, pathology: str, outcome: str) -> dict:
    """Leave-one-out устойчивость разности средних; не является расчётом мощности."""
    flag = presence(df[pathology])
    y = pd.to_numeric(df[outcome], errors="coerce")
    a = y[flag.eq(True).fillna(False)].dropna().to_numpy(dtype=float)
    b = y[flag.eq(False).fillna(False)].dropna().to_numpy(dtype=float)
    if len(a) < 5 or len(b) < 5:
        return {"Предупреждение": "Мало наблюдений для анализа устойчивости"}
    effect, original_p = _effect_summary(a, b)
    effects, p_values = [], []
    for current, opposite in ((a, b), (b, a)):
        for idx in range(len(current)):
            reduced = np.delete(current, idx)
            aa, bb = (reduced, opposite) if current is a else (opposite, reduced)
            value, p = _effect_summary(aa, bb)
            effects.append(value)
            p_values.append(p)
    max_change = max(abs(v - effect) for v in effects)
    relative = max_change / abs(effect) if abs(effect) > 1e-12 else np.nan
    return {"Разница средних": effect, "p исходное": original_p,
            "Мин. эффект без одной записи": float(min(effects)),
            "Макс. эффект без одной записи": float(max(effects)),
            "Макс. изменение эффекта, %": 100 * relative,
            "Смена знака": bool(min(effects) * max(effects) <= 0),
            "Наибольший p без одной записи": float(np.nanmax(p_values)),
            "Предупреждение": "Влияние отдельных наблюдений" if
            (relative > 0.25 or min(effects) * max(effects) <= 0) else "Не выявлено выраженной чувствительности"}


def diagnose_slope(df: pd.DataFrame, pathology: str, xcol: str, ycol: str) -> dict:
    """Диагностика качества ANCOVA и влияние удаления каждой записи.

    Выводы по значимости BH после удаления точки не пересчитываются:
    это стресс-тест устойчивости коэффициента, а не новое исследование.
    """
    flag = presence(df[pathology])
    x = pd.to_numeric(df[xcol], errors="coerce")
    y = pd.to_numeric(df[ycol], errors="coerce")
    mask = x.notna() & y.notna() & flag.notna()
    xx = x[mask].to_numpy(dtype=float)
    yy = y[mask].to_numpy(dtype=float)
    gg = flag[mask].to_numpy(dtype=int)
    if (len(xx) < 18 or min(int(gg.sum()), int((1-gg).sum())) < 8):
        return {"Предупреждение": "Недостаточно наблюдений для диагностики наклонов"}
    xc = xx - xx.mean()
    design = np.column_stack([np.ones(len(xx)), xc, gg, xc * gg])
    if np.linalg.matrix_rank(design) < 4:
        return {"Предупреждение": "Вырожденная модель"}
    inv = np.linalg.inv(design.T @ design)
    beta = inv @ design.T @ yy
    residual = yy - design @ beta
    leverage = np.sum(design * (design @ inv), axis=1)
    mse = float((residual @ residual) / (len(xx)-4))
    cooks = (residual**2 / max(4*mse, 1e-12)) * leverage / np.maximum((1-leverage)**2, 1e-12)
    if np.any(1 - leverage < 1e-9):
        return {"Предупреждение": "Слишком влиятельная точка: leverage ≈ 1"}
    # Аналитическое исключение наблюдений для OLS (без повторного фитинга n раз).
    loo_delta = beta[3] - ((design @ inv)[:, 3] * residual / (1-leverage))
    relative = np.max(np.abs(loo_delta-beta[3])) / abs(beta[3]) if abs(beta[3]) > 1e-12 else np.nan
    x0, x1 = xx[gg == 0], xx[gg == 1]
    left, right = max(x0.min(), x1.min()), min(x0.max(), x1.max())
    overlap = max(0, right-left)
    total_span = max(x0.max(), x1.max())-min(x0.min(), x1.min())
    overlap_ratio = overlap / total_span if total_span else 0
    ci = _robust_ols_interaction(xx, yy, gg)[-1]
    warnings = []
    if overlap_ratio < 0.2:
        warnings.append("Слабое перекрытие диапазонов X")
    if np.max(cooks) > 4 / len(xx):
        warnings.append("Есть потенциально влиятельные точки (Cook > 4/n)")
    if np.isfinite(relative) and relative > 0.25:
        warnings.append("Наклон сильно меняется при исключении одной записи")
    if np.min(loo_delta)*np.max(loo_delta) <= 0:
        warnings.append("При удалении наблюдения возможна смена знака разницы наклонов")
    return {"n": len(xx), "Разница наклонов": float(beta[3]),
            "Минимум Δk без одной записи": float(np.min(loo_delta)),
            "Максимум Δk без одной записи": float(np.max(loo_delta)),
            "Макс. изменение Δk, %": 100 * relative,
            "Максимум Cook D": float(np.max(cooks)),
            "Порог Cook 4/n": 4/len(xx),
            "Макс. leverage": float(np.max(leverage)),
            "Перекрытие диапазонов X, %": 100*overlap_ratio,
            "95% ДИ Δk": str(ci) if isinstance(ci, tuple) else "Не рассчитан",
            "Предупреждение": "; ".join(warnings) if warnings else "Крупных сигналов нестабильности нет"}


def adjust_bh(values: list[float]) -> list[float]:
    """Benjamini–Hochberg FDR, включая пропуски p."""
    p = np.asarray(values, dtype=float)
    out = np.full(len(p), np.nan)
    indices = np.flatnonzero(np.isfinite(p))
    if not len(indices):
        return out.tolist()
    order = indices[np.argsort(p[indices])]
    corrected = np.minimum.accumulate((p[order] * len(order) / np.arange(1, len(order) + 1))[::-1])[::-1]
    out[order] = np.clip(corrected, 0, 1)
    return out.tolist()


def compare_levels(df: pd.DataFrame, pathologies: list[str], outcomes: list[str],
                   min_group: int = 5) -> pd.DataFrame:
    """Для каждого признака сравнивает показатель у имеющих/не имеющих признак.

    Независимость проверяемых гипотез не предполагается: одни пациенты могут
    участвовать в нескольких сравнениях; FDR — исследовательская коррекция.
    """
    rows = []
    for pathology in pathologies:
        flag = presence(df[pathology])
        for outcome in outcomes:
            numeric = pd.to_numeric(df[outcome], errors="coerce")
            yes = numeric[flag.eq(True).fillna(False)].dropna().to_numpy(dtype=float)
            no = numeric[flag.eq(False).fillna(False)].dropna().to_numpy(dtype=float)
            record = {"Патология": pathology, "Показатель": outcome, "n+": len(yes), "n−": len(no),
                      "Среднее +": float(np.mean(yes)) if len(yes) else np.nan,
                      "Среднее −": float(np.mean(no)) if len(no) else np.nan,
                      "Разница средних": float(np.mean(yes) - np.mean(no)) if len(yes) and len(no) else np.nan,
                      "p": np.nan, "Предупреждение": ""}
            if len(yes) < min_group or len(no) < min_group:
                record["Предупреждение"] = "Мало наблюдений в одной из групп"
            elif np.var(yes) == 0 and np.var(no) == 0:
                record["Предупреждение"] = "Нет разброса значений"
            else:
                record["p"] = float(stats.ttest_ind(yes, no, equal_var=False).pvalue)
            rows.append(record)
    result = pd.DataFrame(rows)
    if not result.empty:
        result["p (BH)"] = adjust_bh(result["p"].tolist())
    return result


def _robust_ols_interaction(x: np.ndarray, y: np.ndarray, group: np.ndarray):
    """Y ~ 1 + Xцентр + G + Xцентр:G; HC3 p и 95% ДИ разницы наклонов."""
    xc = x - np.mean(x)
    matrix = np.column_stack([np.ones(len(x)), xc, group, xc * group])
    if np.linalg.matrix_rank(matrix) < 4 or len(x) <= 5:
        return np.nan, np.nan, np.nan, np.nan, np.nan
    coef, _, _, _ = np.linalg.lstsq(matrix, y, rcond=None)
    residual = y - matrix @ coef
    h = np.sum(matrix * (matrix @ np.linalg.inv(matrix.T @ matrix)), axis=1)
    if np.any(1 - h < 1e-8):
        return np.nan, np.nan, np.nan, np.nan, np.nan
    u = residual / (1 - h)
    inv = np.linalg.inv(matrix.T @ matrix)
    cov = inv @ ((matrix * u[:, None]).T @ (matrix * u[:, None])) @ inv
    se = float(np.sqrt(max(0.0, cov[3, 3])))
    difference = float(coef[3])
    if se == 0:
        return float(coef[1]), float(coef[1] + coef[3]), difference, np.nan, np.nan
    # HC3 с t-аппроксимацией при n-4 степенях свободы.
    critical = stats.t.ppf(0.975, len(x) - 4)
    p = float(2 * stats.t.sf(abs(difference / se), len(x) - 4))
    return float(coef[1]), float(coef[1] + coef[3]), difference, p, (difference - critical * se, difference + critical * se)


def compare_slopes(df: pd.DataFrame, pathologies: list[str], pairs: list[tuple[str, str]],
                   min_group: int = 8) -> pd.DataFrame:
    """ANCOVA по каждому бинарному признаку: тест разности наклонов X:Y.

    Один пациент встречается в двух группах только если анализируются
    *разные* патологии; в каждой отдельной регрессии G=0 и G=1 непересекаются.
    """
    rows = []
    for pathology in pathologies:
        flag = presence(df[pathology])
        for xcol, ycol in pairs:
            x = pd.to_numeric(df[xcol], errors="coerce")
            y = pd.to_numeric(df[ycol], errors="coerce")
            valid = x.notna() & y.notna() & flag.notna()
            xx = x[valid].to_numpy(dtype=float)
            yy = y[valid].to_numpy(dtype=float)
            gg = flag[valid].to_numpy(dtype=int)
            n1, n0 = int(gg.sum()), int((gg == 0).sum())
            row = {"Патология": pathology, "X": xcol, "Y": ycol, "n+": n1, "n−": n0,
                   "k−": np.nan, "k+": np.nan, "Разница наклонов": np.nan,
                   "p": np.nan, "95% ДИ нижняя": np.nan, "95% ДИ верхняя": np.nan,
                   "Предупреждение": ""}
            if n0 < min_group or n1 < min_group or len(np.unique(xx[gg == 0])) < 2 or len(np.unique(xx[gg == 1])) < 2:
                row["Предупреждение"] = "Мало наблюдений или недостаточно значений X"
            else:
                k0, k1, delta, p, ci = _robust_ols_interaction(xx, yy, gg)
                row.update({"k−": k0, "k+": k1, "Разница наклонов": delta, "p": p})
                if isinstance(ci, tuple):
                    row["95% ДИ нижняя"], row["95% ДИ верхняя"] = ci
                else:
                    row["Предупреждение"] = "Не удалось оценить погрешность (вырожденная модель)"
            rows.append(row)
    result = pd.DataFrame(rows)
    if not result.empty:
        result["p (BH)"] = adjust_bh(result["p"].tolist())
    return result
