"""Подбор статистического теста: проверка допущений, размер эффекта, текст для методов."""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats
from core.spearman import spearman_test, describe_p

ALPHA = 0.05
EPOCH = pd.Timestamp("1970-01-01")


# ----------------------------------------------------------------------------
# Вспомогательное
# ----------------------------------------------------------------------------
@dataclass
class TestResult:
    name: str
    n: int
    p: float | None = None
    statistic: float | None = None
    stat_name: str = ""
    effect_name: str = ""
    effect: float | None = None
    effect_label: str = ""
    ci: tuple | None = None
    why: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    table: pd.DataFrame | None = None
    posthoc: pd.DataFrame | None = None
    method_text: str = ""


def fnum(x, d=2) -> str:
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "н/д"
    return f"{x:.{d}f}".replace(".", ",")


def fp(p) -> str:
    if p is None or not np.isfinite(p):
        return "p н/д"
    return "p < 0,001" if p < 0.001 else "p = " + fnum(p, 3)


def fci(ci) -> str:
    return f"[{fnum(ci[0])}; {fnum(ci[1])}]" if ci else ""


def magnitude(kind: str, v) -> str:
    if v is None or not np.isfinite(v):
        return ""
    th = {"d": (0.2, 0.5, 0.8), "r": (0.1, 0.3, 0.5), "eta": (0.01, 0.06, 0.14), "V": (0.1, 0.3, 0.5)}[kind]
    a = abs(v)
    return ("пренебрежимо малый" if a < th[0] else "малый" if a < th[1]
            else "средний" if a < th[2] else "большой")


def adjust_pvalues(p, method="holm") -> np.ndarray:
    """Поправка на множественные сравнения: 'holm' или 'bh' (Бенджамини–Хохберг)."""
    p = np.asarray(p, float)
    out = np.full_like(p, np.nan)
    ok = np.isfinite(p)
    if not ok.any():
        return out
    pv = p[ok]
    m = len(pv)
    order = np.argsort(pv)
    ranked = pv[order]
    if method == "holm":
        adj = np.maximum.accumulate((m - np.arange(m)) * ranked)
    else:
        adj = np.minimum.accumulate((ranked * m / np.arange(1, m + 1))[::-1])[::-1]
    res = np.empty(m)
    res[order] = np.clip(adj, 0, 1)
    out[ok] = res
    return out


def normality(x):
    """(нормально?, p, название теста). None, если проверить нельзя."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return None, None, "мало данных"
    if np.ptp(x) == 0:
        return None, None, "константа"
    if len(x) <= 5000:
        p, name = stats.shapiro(x).pvalue, "Шапиро–Уилка"
    else:
        p, name = stats.normaltest(x).pvalue, "Д'Агостино–Пирсона"
    return bool(p > ALPHA), float(p), name


def _fisher_ci(r, n, k=1.0):
    if n <= 3 or abs(r) >= 1:
        return None
    z, se = np.arctanh(r), k / np.sqrt(n - 3)
    return float(np.tanh(z - 1.96 * se)), float(np.tanh(z + 1.96 * se))


def _desc_table(groups: dict) -> pd.DataFrame:
    rows = []
    for k, v in groups.items():
        q1, med, q3 = np.percentile(v, [25, 50, 75])
        rows.append({"Группа": k, "n": len(v), "Среднее": np.mean(v),
                     "SD": np.std(v, ddof=1) if len(v) > 1 else np.nan,
                     "Медиана": med, "Q1": q1, "Q3": q3})
    return pd.DataFrame(rows).round(3)


def _hedges_g(a, b):
    n1, n2 = len(a), len(b)
    sp = np.sqrt(((n1 - 1) * np.var(a, ddof=1) + (n2 - 1) * np.var(b, ddof=1)) / (n1 + n2 - 2))
    if sp == 0:
        return None, None
    g = (np.mean(a) - np.mean(b)) / sp * (1 - 3 / (4 * (n1 + n2) - 9))
    se = np.sqrt((n1 + n2) / (n1 * n2) + g ** 2 / (2 * (n1 + n2)))
    return float(g), (float(g - 1.96 * se), float(g + 1.96 * se))


def _welch_t(a, b):
    na, nb = len(a), len(b)
    va, vb = np.var(a, ddof=1) / na, np.var(b, ddof=1) / nb
    t = (np.mean(a) - np.mean(b)) / np.sqrt(va + vb)
    df = (va + vb) ** 2 / (va ** 2 / (na - 1) + vb ** 2 / (nb - 1))
    return float(t), float(df), float(2 * stats.t.sf(abs(t), df))


def _welch_anova(groups):
    k = len(groups)
    n = np.array([len(g) for g in groups], float)
    m = np.array([np.mean(g) for g in groups])
    v = np.array([np.var(g, ddof=1) for g in groups])
    w = n / v
    mw = np.sum(w * m) / np.sum(w)
    tmp = np.sum((1 - w / np.sum(w)) ** 2 / (n - 1))
    f = (np.sum(w * (m - mw) ** 2) / (k - 1)) / (1 + 2 * (k - 2) / (k ** 2 - 1) * tmp)
    df1, df2 = k - 1, (k ** 2 - 1) / (3 * tmp)
    return float(f), df1, float(df2), float(stats.f.sf(f, df1, df2))


def _wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z ** 2 / n
    c = (p + z ** 2 / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / d
    return c - h, c + h


def _seconds(t: pd.Series) -> np.ndarray:
    return ((t - EPOCH) / pd.Timedelta(seconds=1)).to_numpy(float)


# ----------------------------------------------------------------------------
# Одна переменная
# ----------------------------------------------------------------------------
def single_numeric(x, name) -> TestResult:
    x = np.asarray(x, float)
    n = len(x)
    q1, med, q3 = np.percentile(x, [25, 50, 75])
    iqr = q3 - q1
    outl = int(np.sum((x < q1 - 1.5 * iqr) | (x > q3 + 1.5 * iqr)))
    ok, p, tname = normality(x)
    table = pd.DataFrame({"Показатель": ["n", "Среднее", "SD", "Медиана", "Q1", "Q3", "Min", "Max",
                                          "Асимметрия", "Эксцесс", "Выбросы (1,5×IQR)"],
                          "Значение": [n, np.mean(x), np.std(x, ddof=1) if n > 1 else np.nan, med, q1, q3,
                                       x.min(), x.max(), stats.skew(x), stats.kurtosis(x), outl]}).round(3)
    res = TestResult(f"Описательная статистика и нормальность: {name}", n, p=p, stat_name=f"тест {tname}", table=table)
    if ok is None:
        res.warnings.append(f"Нормальность проверить нельзя ({tname}).")
        res.method_text = f"«{name}»: n = {n}, медиана {fnum(med)} [Q1–Q3: {fnum(q1)}–{fnum(q3)}]."
    else:
        res.why.append(f"Критерий {tname}: {fp(p)} → распределение {'не отклоняется от нормального' if ok else 'отличается от нормального'}.")
        if ok:
            res.method_text = (f"«{name}»: среднее {fnum(np.mean(x))} (SD {fnum(np.std(x, ddof=1))}), n = {n}; "
                               f"нормальность не отвергнута ({tname}, {fp(p)}).")
        else:
            res.method_text = (f"«{name}»: медиана {fnum(med)} [Q1–Q3: {fnum(q1)}–{fnum(q3)}], n = {n}; "
                               f"распределение отличается от нормального ({tname}, {fp(p)}), поэтому описано медианой и квартилями.")
    if n > 5000:
        res.why.append("При больших n тесты нормальности реагируют даже на ничтожные отклонения: ориентируйтесь на графики (гистограмма, Q-Q).")
    if n < 8:
        res.warnings.append("Очень мало наблюдений: тест нормальности малочувствителен.")
    if outl:
        res.why.append(f"Найдено выбросов по правилу 1,5×IQR: {outl}. Проверьте, не ошибки ли это (вкладка «Числовые лимиты»).")
    return res


def single_categorical(s: pd.Series, name) -> TestResult:
    vc = s.value_counts()
    n = int(vc.sum())
    lo, hi = zip(*[_wilson(int(k), n) for k in vc.values])
    table = pd.DataFrame({"Категория": vc.index.astype(str), "n": vc.values,
                          "Доля, %": np.round(vc.values / n * 100, 1),
                          "95% ДИ, %": [f"{a * 100:.1f}–{b * 100:.1f}" for a, b in zip(lo, hi)]})
    res = TestResult(f"Частоты категорий: {name}", n, table=table)
    top = vc.index[0]
    res.method_text = (f"«{name}»: n = {n}; наиболее частая категория «{top}» "
                       f"({vc.iloc[0] / n * 100:.1f}%; 95% ДИ Уилсона {lo[0] * 100:.1f}–{hi[0] * 100:.1f}%).".replace(".", ","))
    res.why.append("Для категориальной переменной считаются частоты и доверительные интервалы долей (метод Уилсона).")
    if len(vc) > 12:
        res.warnings.append("Много категорий: редкие значения дают неустойчивые оценки.")
    return res


# ----------------------------------------------------------------------------
# Группы: числовая переменная × категория
# ----------------------------------------------------------------------------
def compare_groups(groups: dict, value_name: str, group_name: str, nonparam: bool = False) -> TestResult:
    groups = {str(k): np.asarray(v, float) for k, v in groups.items()}
    warns, why = [], []
    small = [k for k, v in groups.items() if len(v) < 2]
    if small:
        warns.append("Исключены группы с n < 2: " + ", ".join(small))
        groups = {k: v for k, v in groups.items() if len(v) >= 2}
    n_total = sum(len(v) for v in groups.values())
    if len(groups) < 2:
        return TestResult("Сравнение групп", n_total, warnings=warns + ["Недостаточно групп для сравнения."])
    k = len(groups)
    tiny = [g for g, v in groups.items() if len(v) < 5]
    if tiny:
        warns.append("Группы с n < 5 (" + ", ".join(tiny) + "): мощность критерия очень низкая.")

    norms = {g: normality(v) for g, v in groups.items()}
    why.append("Нормальность в группах (" + norms[next(iter(norms))][2] + "): "
               + "; ".join(f"{g}: {fp(nm[1]) if nm[1] is not None else nm[2]}" for g, nm in norms.items()) + ".")
    all_normal = all(nm[0] is True for nm in norms.values())
    parametric = all_normal and not nonparam
    if nonparam:
        why.append("Переменная порядковая → используются только ранговые критерии.")
    elif not all_normal:
        why.append("Хотя бы в одной группе распределение не нормально (или проверить нельзя) → ранговый критерий.")
    if not parametric and min(len(v) for v in groups.values()) >= 100:
        why.append("При n ≥ 100 в группе t-критерий/ANOVA устойчивы к ненормальности, допустимо применить и их.")

    names = list(groups)
    vals = [groups[g] for g in names]
    table = _desc_table(groups)
    res = TestResult("", n_total, table=table, why=why, warnings=warns)
    gdesc = ", ".join(f"«{g}» (n={len(groups[g])})" for g in names)

    if k == 2:
        a, b = vals
        if parametric:
            t, df, p = _welch_t(a, b)
            g, ci = _hedges_g(a, b)
            res.name, res.p, res.statistic, res.stat_name = "t-критерий Уэлча", p, t, "t"
            res.effect_name, res.effect, res.ci = "g Хеджеса", g, ci
            res.effect_label = magnitude("d", g)
            res.why.append("Уэлч (не Стьюдент) выбран по умолчанию: не требует равенства дисперсий.")
            res.method_text = (f"Группы {gdesc} сравнивали t-критерием Уэлча (распределения не отклонялись от нормального): "
                               f"t({fnum(df, 1)}) = {fnum(t)}, {fp(p)}, g Хеджеса = {fnum(g)} {fci(ci)}.")
        else:
            u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
            rrb = 2 * u / (len(a) * len(b)) - 1
            res.name, res.p, res.statistic, res.stat_name = "U-критерий Манна–Уитни", float(p), float(u), "U"
            res.effect_name, res.effect = "ранговая бисериальная r", float(rrb)
            res.effect_label = magnitude("r", rrb)
            res.method_text = (f"Группы {gdesc} сравнивали U-критерием Манна–Уитни (распределение отличается от нормального "
                               f"или переменная порядковая): U = {fnum(u, 1)}, {fp(p)}, ранговая бисериальная r = {fnum(rrb)}.")
        return res

    # k >= 3
    lev = stats.levene(*vals, center="median")
    ssb_total = np.sum((np.concatenate(vals) - np.concatenate(vals).mean()) ** 2)
    ssb = sum(len(v) * (v.mean() - np.concatenate(vals).mean()) ** 2 for v in vals)
    if parametric:
        res.why.append(f"Равенство дисперсий (Левена, Брауна–Форсайта): {fp(lev.pvalue)}.")
        if lev.pvalue > ALPHA:
            f, p = stats.f_oneway(*vals)
            res.name, res.statistic, res.stat_name = "Однофакторный ANOVA", float(f), "F"
            txt = f"F({k - 1}; {n_total - k}) = {fnum(f)}, {fp(p)}"
        else:
            f, d1, d2, p = _welch_anova(vals)
            res.name, res.statistic, res.stat_name = "ANOVA Уэлча", f, "F"
            res.why.append("Дисперсии неравны → ANOVA Уэлча вместо обычной.")
            txt = f"F({d1}; {fnum(d2, 1)}) = {fnum(f)}, {fp(p)}"
        eta = float(ssb / ssb_total) if ssb_total > 0 else None
        res.p, res.effect_name, res.effect, res.effect_label = float(p), "η²", eta, magnitude("eta", eta)
        res.method_text = (f"{k} групп ({gdesc}) сравнивали методом «{res.name}» (нормальность не отвергнута): {txt}, η² = {fnum(eta)}.")
        pair_kind = "param"
    else:
        h, p = stats.kruskal(*vals)
        eps = float(max((h - k + 1) / (n_total - k), 0))
        res.name, res.p, res.statistic, res.stat_name = "Критерий Краскела–Уоллиса", float(p), float(h), "H"
        res.effect_name, res.effect, res.effect_label = "ε²", eps, magnitude("eta", eps)
        res.method_text = (f"{k} групп ({gdesc}) сравнивали критерием Краскела–Уоллиса: H({k - 1}) = {fnum(h)}, "
                           f"{fp(p)}, ε² = {fnum(eps)}.")
        pair_kind = "rank"

    if p < ALPHA:
        pairs = list(itertools.combinations(names, 2))
        if len(pairs) > 45:
            res.warnings.append("Слишком много пар для апостериорных сравнений (более 45): показаны только общие результаты.")
        else:
            rows = []
            for ga, gb in pairs:
                a, b = groups[ga], groups[gb]
                if pair_kind == "param":
                    _, _, pp = _welch_t(a, b)
                    gg, _ = _hedges_g(a, b)
                    rows.append((f"{ga} vs {gb}", pp, gg))
                else:
                    u, pp = stats.mannwhitneyu(a, b, alternative="two-sided")
                    rows.append((f"{ga} vs {gb}", float(pp), 2 * u / (len(a) * len(b)) - 1))
            adj = adjust_pvalues([r[1] for r in rows], "holm")
            res.posthoc = pd.DataFrame({
                "Пара": [r[0] for r in rows], "p": np.round([r[1] for r in rows], 4),
                "p (Холм)": np.round(adj, 4),
                "Эффект (g Хеджеса)" if pair_kind == "param" else "Эффект (r, ранговый)": np.round([r[2] for r in rows], 3)})
            res.why.append("Различие значимо → попарные сравнения " + ("(критерий Уэлча)" if pair_kind == "param" else "(Манна–Уитни)")
                           + " с поправкой Холма на множественность.")
            res.method_text += " Попарные сравнения выполняли с поправкой Холма."
    return res


# ----------------------------------------------------------------------------
# Парные измерения
# ----------------------------------------------------------------------------
def paired_numeric(a, b, name_a, name_b) -> TestResult:
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = a - b
    n = len(d)
    res = TestResult("Сравнение парных измерений", n)
    res.table = _desc_table({name_a: a, name_b: b, "Разность": d})
    if n < 3 or np.all(d == 0):
        res.warnings.append("Разности отсутствуют или слишком мало пар.")
        return res
    ok, pn, tname = normality(d)
    res.why.append(f"Нормальность РАЗНОСТЕЙ ({tname}): {fp(pn) if pn is not None else 'н/д'}.")
    if ok:
        t, p = stats.ttest_rel(a, b)
        dz = float(np.mean(d) / np.std(d, ddof=1))
        se = np.sqrt(1 / n + dz ** 2 / (2 * n))
        ci = (dz - 1.96 * se, dz + 1.96 * se)
        res.name, res.p, res.statistic, res.stat_name = "Парный t-критерий", float(p), float(t), "t"
        res.effect_name, res.effect, res.ci, res.effect_label = "d Коэна (парный)", dz, ci, magnitude("d", dz)
        res.method_text = (f"Парные измерения «{name_a}» и «{name_b}» сравнивали парным t-критерием: "
                           f"t({n - 1}) = {fnum(t)}, {fp(p)}, dz = {fnum(dz)} {fci(ci)}, n = {n}.")
    else:
        nz = d[d != 0]
        w, p = stats.wilcoxon(nz)
        ranks = stats.rankdata(np.abs(nz))
        rrb = float((ranks[nz > 0].sum() - ranks[nz < 0].sum()) / ranks.sum())
        res.name, res.p, res.statistic, res.stat_name = "Критерий Уилкоксона (парный)", float(p), float(w), "W"
        res.effect_name, res.effect, res.effect_label = "ранговая бисериальная r", rrb, magnitude("r", rrb)
        res.method_text = (f"Парные измерения «{name_a}» и «{name_b}» сравнивали критерием Уилкоксона "
                           f"(разности отличаются от нормального): W = {fnum(w, 1)}, {fp(p)}, r = {fnum(rrb)}, n = {n}.")
    res.why.append("Парный дизайн: учитывается, что измерения относятся к одним и тем же объектам.")
    return res


# ----------------------------------------------------------------------------
# Связь двух числовых / порядковых
# ----------------------------------------------------------------------------
def correlation(x, y, name_x, name_y, ordinal=False) -> TestResult:
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = len(x)
    res = TestResult("Корреляция", n)
    if n < 4 or np.ptp(x) == 0 or np.ptp(y) == 0:
        res.warnings.append("Слишком мало наблюдений или одна из переменных не меняется.")
        return res
    nx, ny = normality(x), normality(y)
    rp, pp = stats.pearsonr(x, y)
    rs, ps, meta = spearman_test(x, y)
    res.why.append("Нормальность: " + f"{name_x} {fp(nx[1])}; {name_y} {fp(ny[1])}.")
    if (not ordinal) and nx[0] is True and ny[0] is True:
        res.name, res.p, res.statistic, res.stat_name = "Корреляция Пирсона", float(pp), float(rp), "r"
        res.effect_name, res.effect, res.ci = "r Пирсона", float(rp), _fisher_ci(rp, n)
        res.effect_label = magnitude("r", rp)
        res.why.append("Обе переменные нормальны → Пирсон (линейная связь).")
        res.method_text = (f"Связь «{name_x}» и «{name_y}» оценивали корреляцией Пирсона: r = {fnum(rp)} {fci(res.ci)}, "
                           f"{fp(pp)}, n = {n}.")
    else:
        res.name, res.p, res.statistic, res.stat_name = "Корреляция Спирмена", float(ps), float(rs), "ρ"
        res.effect_name, res.effect, res.ci = "ρ Спирмена", float(rs), _fisher_ci(rs, n, 1.06)
        res.effect_label = magnitude("r", rs)
        res.why.append("Порядковая шкала или распределение не нормально → Спирмен (монотонная связь, устойчив к выбросам).")
        res.method_text = (f"Связь «{name_x}» и «{name_y}» оценивали рангово корреляцией Спирмена: ρ = {fnum(rs)} {fci(res.ci)}, "
                           f"{fp(ps)}, n = {n}.")
        res.why.append(describe_p(meta))
        res.method_text += ' ' + describe_p(meta) + '.'
    if abs(rp - rs) > 0.15:
        res.warnings.append(f"Пирсон ({fnum(rp)}) и Спирмен ({fnum(rs)}) заметно различаются: возможны выбросы или нелинейная связь.")
    res.why.append("Корреляция не доказывает причинность.")
    return res


def trend(t: pd.Series, y, name_y) -> TestResult:
    x, y = _seconds(t), np.asarray(y, float)
    n = len(y)
    res = TestResult(f"Тест тренда во времени: {name_y}", n)
    if n < 4 or np.ptp(y) == 0:
        res.warnings.append("Недостаточно данных для оценки тренда.")
        return res
    tau, p = stats.kendalltau(x, y)
    res.p, res.statistic, res.stat_name = float(p), float(tau), "τ"
    res.effect_name, res.effect, res.effect_label = "τ Кендалла", float(tau), magnitude("r", tau)
    res.why.append("Ранговый тест монотонного тренда: не требует нормальности.")
    res.warnings.append("Тест предполагает независимые наблюдения; у временных рядов с автокорреляцией p может быть занижен.")
    res.method_text = f"Монотонный тренд «{name_y}» во времени оценивали τ Кендалла: τ = {fnum(tau)}, {fp(p)}, n = {n}."
    return res


# ----------------------------------------------------------------------------
# Категория × категория
# ----------------------------------------------------------------------------
def association_categorical(x, y, name_x, name_y) -> TestResult:
    ct = pd.crosstab(pd.Series(x).reset_index(drop=True), pd.Series(y).reset_index(drop=True))
    ct = ct.loc[ct.sum(axis=1) > 0, ct.sum(axis=0) > 0]
    n = int(ct.values.sum())
    res = TestResult("Связь категорий", n, table=ct.reset_index().rename(columns={ct.index.name or "row_0": name_x}))
    if ct.shape[0] < 2 or ct.shape[1] < 2:
        res.warnings.append("Нужно минимум по две категории в каждой переменной.")
        return res
    chi2, p_chi, dof, exp = stats.chi2_contingency(ct.values, correction=False)
    small_share = float(np.mean(exp < 5))
    v = float(np.sqrt(chi2 / (n * (min(ct.shape) - 1)))) if n else None
    res.effect_name, res.effect, res.effect_label = "V Крамера", v, magnitude("V", v)
    if ct.shape == (2, 2) and exp.min() < 5:
        odds, p = stats.fisher_exact(ct.values)
        a, b, c, d = (ct.values + (0.5 if (ct.values == 0).any() else 0)).ravel()
        se = np.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
        lo, hi = np.exp(np.log(a * d / (b * c)) - 1.96 * se), np.exp(np.log(a * d / (b * c)) + 1.96 * se)
        res.name, res.p, res.statistic, res.stat_name = "Точный критерий Фишера", float(p), float(odds), "OR"
        res.why.append(f"Таблица 2×2 с ожидаемой частотой < 5 (мин. {fnum(exp.min())}) → точный тест Фишера вместо χ².")
        res.method_text = (f"Связь «{name_x}» и «{name_y}» оценивали точным критерием Фишера: {fp(p)}, "
                           f"OR = {fnum(odds)} (95% ДИ {fnum(lo)}–{fnum(hi)}), V = {fnum(v)}, n = {n}.")
    else:
        res.name, res.p, res.statistic, res.stat_name = "χ² Пирсона", float(p_chi), float(chi2), "χ²"
        res.why.append(f"Ожидаемые частоты < 5 в {small_share * 100:.0f}% ячеек (допустимо ≤ 20%).")
        res.method_text = (f"Связь «{name_x}» и «{name_y}» оценивали критерием χ² Пирсона: χ²({dof}) = {fnum(chi2)}, "
                           f"{fp(p_chi)}, V Крамера = {fnum(v)}, n = {n}.")
        if small_share > 0.2 or exp.min() < 1:
            res.warnings.append("Слишком много малых ожидаемых частот: результат χ² ненадёжен. Объедините редкие категории.")
    res.why.append("Предполагается, что наблюдения независимы (одна строка = один объект).")
    return res


def correlation_matrix(frame: pd.DataFrame, cols) -> TestResult:
    rows = []
    for a, b in itertools.combinations(cols, 2):
        r, p, meta = spearman_test(frame[a], frame[b])
        rows.append((a, b, r, p, describe_p(meta)))
    adj = adjust_pvalues([r[3] for r in rows], "bh")
    table = pd.DataFrame({"Пара": [f"{r[0]} × {r[1]}" for r in rows], "ρ Спирмена": np.round([r[2] for r in rows], 3),
                          "p": [r[3] for r in rows], "p (BH)": adj, "Метод p": [r[4] for r in rows]})
    res = TestResult("Матрица ранговых корреляций", len(frame), table=table)
    res.why.append(f"Выполнено {len(rows)} сравнений → поправка Бенджамини–Хохберга (FDR).")
    res.method_text = (f"Попарные связи {len(cols)} переменных оценивали корреляцией Спирмена "
                       f"с поправкой Бенджамини–Хохберга на множественные сравнения.")
    return res


# ----------------------------------------------------------------------------
# Диспетчер
# ----------------------------------------------------------------------------
def run_test(frame: pd.DataFrame, cols, kinds: dict, paired: bool = False) -> TestResult:
    """cols — в каноническом порядке (время < категории < порядковые < числа)."""
    ks = tuple(kinds[c] for c in cols)
    n = len(frame)
    if len(cols) == 1:
        c = cols[0]
        if ks[0] == "num":
            return single_numeric(frame[c], c)
        if ks[0] in ("cat", "ord"):
            return single_categorical(frame[c].astype(str), c)
        return TestResult("Для одной даты тест не предусмотрен", n, why=["Посмотрите распределение записей во времени на графике."])
    if len(cols) == 2:
        a, b = cols
        if ks[0] == "time" and ks[1] in ("num", "ord"):
            return trend(frame[a], frame[b], b)
        if ks == ("cat", "cat"):
            return association_categorical(frame[a], frame[b], a, b)
        if ks[0] == "cat" and ks[1] in ("num", "ord"):
            groups = {g: v[b].to_numpy() for g, v in frame.groupby(a)}
            return compare_groups(groups, b, a, nonparam=(ks[1] == "ord"))
        if ks == ("num", "num") and paired:
            return paired_numeric(frame[a], frame[b], a, b)
        if ks[0] in ("ord", "num") and ks[1] in ("ord", "num"):
            return correlation(frame[a], frame[b], a, b, ordinal=("ord" in ks))
    elif all(k in ("num", "ord") for k in ks):
        return correlation_matrix(frame, cols)
    return TestResult("Тест не подобран", n, warnings=["Для этого сочетания переменных автоматический тест не предусмотрен."])


# ----------------------------------------------------------------------------
# Автопоиск интересных связей
# ----------------------------------------------------------------------------
def scan_associations(df: pd.DataFrame, profiles: dict, prepare, max_cols=25, max_rows=5000, max_levels=12) -> pd.DataFrame:
    """Перебирает пары переменных быстрыми тестами и ранжирует по силе связи.
    prepare(series, profile) -> подготовленный ряд. Возвращает таблицу (p с поправкой BH)."""
    if len(df) > max_rows:
        df = df.sample(max_rows, random_state=0)
    df = df.reset_index(drop=True)

    def pick(kinds, limit_levels=False):
        out = [c for c, p in profiles.items() if p.kind in kinds and c in df.columns
               and (not limit_levels or p.n_unique <= max_levels)]
        return sorted(out, key=lambda c: profiles[c].n_missing)[:max_cols]

    numlike, cats = pick(("num", "ord")), pick(("cat",), True)
    prep = {c: prepare(df[c], profiles[c]) for c in set(numlike + cats)}
    rows = []

    for a, b in itertools.combinations(numlike, 2):
        m = prep[a].notna() & prep[b].notna()
        if m.sum() < 8 or prep[a][m].nunique() < 2 or prep[b][m].nunique() < 2:
            continue
        r, p, meta = spearman_test(prep[a][m], prep[b][m])
        rows.append((a, b, ("ord" if "ord" in (profiles[a].kind, profiles[b].kind) else "num"), "num-num",
                     "|ρ| Спирмена (" + describe_p(meta) + ")", abs(r), p, int(m.sum())))
    for a in numlike:
        for b in cats:
            m = prep[a].notna() & prep[b].notna()
            if m.sum() < 10:
                continue
            gs = [g.to_numpy() for _, g in prep[a][m].groupby(prep[b][m]) if len(g) >= 2]
            if len(gs) < 2 or np.ptp(prep[a][m]) == 0:
                continue
            h, p = stats.kruskal(*gs)
            n = sum(len(g) for g in gs)
            rows.append((b, a, profiles[a].kind, "cat-num", "ε² Краскела–Уоллиса", max((h - len(gs) + 1) / (n - len(gs)), 0), p, int(m.sum())))
    for a, b in itertools.combinations(cats, 2):
        m = prep[a].notna() & prep[b].notna()
        if m.sum() < 10:
            continue
        ct = pd.crosstab(prep[a][m], prep[b][m])
        if min(ct.shape) < 2:
            continue
        chi2, p, _, _ = stats.chi2_contingency(ct.values, correction=False)
        rows.append((a, b, "cat", "cat-cat", "V Крамера", float(np.sqrt(chi2 / (ct.values.sum() * (min(ct.shape) - 1)))), p, int(m.sum())))

    cols = ["Переменная 1", "Переменная 2", "kind", "pair", "Мера", "Сила", "p", "n"]
    out = pd.DataFrame(rows, columns=cols)
    if out.empty:
        return out.assign(**{"p (BH)": []})
    out["p (BH)"] = adjust_pvalues(out["p"].to_numpy(), "bh")
    out["_sig"] = out["p (BH)"] < ALPHA
    out = out.sort_values(["_sig", "Сила"], ascending=[False, False]).drop(columns="_sig").reset_index(drop=True)
    return out
