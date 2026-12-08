"""Рекомендации графиков: таблица правил (данные), а не цепочка if."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Callable, NamedTuple, Optional

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from scipy import stats

TOP_LEVELS = 15


def f2(x, d=2) -> str:
    return "н/д" if x is None or not np.isfinite(x) else f"{x:.{d}f}".replace(".", ",")


class Rule(NamedTuple):
    pattern: tuple                       # роли выбранных колонок в каноническом порядке
    chart: str                           # ключ графика
    title: str
    priority: int                        # меньше = рекомендуется раньше
    cond: Optional[Callable]             # когда правило применимо
    reason: Callable                     # почему именно этот график
    warn: Optional[Callable] = None      # предупреждения о качестве графика


class Rec(NamedTuple):
    chart: str
    title: str
    priority: int
    reason: str
    warnings: list


# ----------------------------------------------------------------------------
# Контекст: факты о выбранных данных, на которые опираются правила
# ----------------------------------------------------------------------------
def make_ctx(frame: pd.DataFrame, cols, kinds) -> SimpleNamespace:
    ks = tuple(kinds[c] for c in cols)
    c = SimpleNamespace(n=len(frame), cols=list(cols), kinds=kinds, ks=ks)
    if ks == ("num",) and c.n >= 3:
        c.skew = float(frame[cols[0]].skew())
    if len(cols) == 2 and all(k in ("num", "ord") for k in ks) and c.n >= 4:
        x, y = frame[cols[0]], frame[cols[1]]
        c.r_p = float(np.corrcoef(x, y)[0, 1]) if x.nunique() > 1 and y.nunique() > 1 else float("nan")
        c.r_s = float(stats.spearmanr(x, y)[0]) if x.nunique() > 1 and y.nunique() > 1 else float("nan")
    if len(cols) == 2 and ks[0] in ("cat", "ord") and ks[1] in ("num", "ord"):
        sizes = frame.groupby(cols[0]).size()
        c.k, c.sizes, c.min_n = len(sizes), sizes, int(sizes.min())
    if len(cols) == 2 and ks[0] in ("cat", "ord") and ks[1] in ("cat", "ord"):
        ct = pd.crosstab(frame[cols[0]], frame[cols[1]])
        c.levels = ct.shape
        exp = np.outer(ct.sum(axis=1), ct.sum(axis=0)) / max(ct.values.sum(), 1)
        c.small_expected = float(np.mean(exp < 5)) if exp.size else 0.0
    if ks == ("cat",) or ks == ("ord",):
        c.levels1 = int(frame[cols[0]].nunique())
    if ks == ("time",):
        c.span = frame[cols[0]].max() - frame[cols[0]].min()
    return c


def _name(c, i=0):
    return f"«{c.cols[i]}»"


# ----------------------------------------------------------------------------
# ТАБЛИЦА ПРАВИЛ
# ----------------------------------------------------------------------------
RULES = [
    # --- одна переменная -------------------------------------------------------
    Rule(("num",), "hist", "Гистограмма + boxplot", 1, None,
         lambda c: f"Одна непрерывная переменная (n={c.n}): гистограмма показывает форму распределения "
                   f"(асимметрия {f2(getattr(c, 'skew', float('nan')))}), boxplot сверху — медиану и выбросы."),
    Rule(("num",), "qq", "Q-Q график (проверка нормальности)", 2, lambda c: c.n >= 8,
         lambda c: "Точки вдоль прямой означают близость к нормальному распределению; нужно для выбора между параметрическими и ранговыми тестами."),
    Rule(("cat",), "bar_freq", "Столбчатая диаграмма частот", 1, None,
         lambda c: f"Категориальная переменная ({c.levels1} категорий): столбцы точнее для сравнения долей, чем круговая диаграмма.",
         lambda c: ([f"Категорий много ({c.levels1}): показаны {TOP_LEVELS} самых частых, остальные объединены."] if c.levels1 > TOP_LEVELS else [])),
    Rule(("ord",), "bar_ordinal", "Столбцы по уровням шкалы", 1, None,
         lambda c: "Порядковая переменная: столбцы идут в порядке уровней шкалы, чтобы был виден «сдвиг» в сторону низких или высоких значений."),
    Rule(("time",), "time_count", "Число записей во времени", 1, None,
         lambda c: "Одна переменная-дата: гистограмма по времени показывает, когда накоплены наблюдения и есть ли пропуски в периодах."),

    # --- две переменные --------------------------------------------------------
    Rule(("num", "num"), "scatter", "Диаграмма рассеяния + линия тренда", 1, lambda c: c.n <= 2000,
         lambda c: f"Две непрерывные переменные: scatter показывает форму и силу связи (r Пирсона = {f2(c.r_p)}, ρ Спирмена = {f2(c.r_s)}, n = {c.n}).",
         lambda c: ([f"Пирсон ({f2(c.r_p)}) и Спирмен ({f2(c.r_s)}) заметно различаются: возможны выбросы или нелинейная связь."]
                    if np.isfinite(c.r_p) and np.isfinite(c.r_s) and abs(c.r_p - c.r_s) > 0.15 else [])),
    Rule(("num", "num"), "density2d", "2D-плотность (тепловая карта)", 1, lambda c: c.n > 2000,
         lambda c: f"Две непрерывные переменные при большом n ({c.n}): точки на scatter сливаются, плотность показывает структуру "
                   f"(ρ Спирмена = {f2(c.r_s)})."),
    Rule(("num", "num"), "scatter", "Диаграмма рассеяния (выборка 2000)", 3, lambda c: c.n > 2000,
         lambda c: "Для сравнения: те же данные точками (случайная выборка 2000 строк)."),
    Rule(("cat", "num"), "box_groups", "Boxplot по группам", 1, None,
         lambda c: f"Числовая переменная в {c.k} группах: boxplot показывает медианы, разброс и выбросы, а точки — реальные наблюдения.",
         lambda c: _group_warnings(c)),
    Rule(("cat", "num"), "violin_groups", "Violin-график по группам", 2, lambda c: c.min_n >= 20 and c.k <= 8,
         lambda c: "В группах достаточно наблюдений (n ≥ 20): violin показывает форму распределения, а не только квартили."),
    Rule(("ord", "num"), "box_groups", "Boxplot по уровням шкалы", 1, None,
         lambda c: f"Числовая переменная на {c.k} уровнях порядковой шкалы: boxplot показывает, как смещается распределение.",
         lambda c: _group_warnings(c)),
    Rule(("time", "num"), "line_time", "Линейный график во времени", 1, None,
         lambda c: f"Числовая переменная во времени (n = {c.n}): линия показывает тренд" + ("; при n > 300 точки усреднены по интервалам." if c.n > 300 else ".")),
    Rule(("cat", "cat"), "stacked_bar", "100%-столбцы (доли внутри групп)", 1, lambda c: max(c.levels) <= 10,
         lambda c: f"Две категориальные переменные ({c.levels[0]}×{c.levels[1]}): доли внутри групп сравнивать проще, чем абсолютные числа.",
         lambda c: _chi_warnings(c)),
    Rule(("cat", "cat"), "heatmap_ct", "Тепловая карта таблицы сопряжённости", 2, None,
         lambda c: "Таблица сопряжённости с цветовой шкалой: видно, какие сочетания встречаются чаще.",
         lambda c: _chi_warnings(c)),
    Rule(("cat", "ord"), "stacked_bar", "100%-столбцы по группам", 1, lambda c: max(c.levels) <= 10,
         lambda c: "Порядковый признак по группам: доли уровней внутри каждой группы показывают сдвиг распределения."),
    Rule(("cat", "ord"), "box_groups", "Boxplot по группам", 2, None,
         lambda c: "Порядковая переменная как числовая: сравнение медиан и разброса по группам.", lambda c: _group_warnings(c)),
    Rule(("ord", "ord"), "heatmap_ct", "Тепловая карта частот", 1, None,
         lambda c: f"Две порядковые переменные: тепловая карта показывает, как сочетаются уровни (ρ Спирмена = {f2(c.r_s)}).",
         lambda c: _chi_warnings(c)),
    Rule(("ord", "num"), "scatter", "Диаграмма рассеяния + тренд", 2, lambda c: c.n <= 2000,
         lambda c: "Альтернатива: числовая переменная против уровней шкалы с линией тренда."),
]

# Три и более переменных обрабатываются отдельно в recommend()


def _group_warnings(c):
    w = []
    if c.k > 12:
        w.append(f"Групп много ({c.k}): график перегружен, рассмотрите объединение редких категорий.")
    small = [str(g) for g, v in c.sizes.items() if v < 5]
    if small:
        w.append("Группы с n < 5: " + ", ".join(small[:5]) + ". Оценки в них ненадёжны.")
    return w


def _chi_warnings(c):
    return ([f"Ожидаемые частоты < 5 в {c.small_expected * 100:.0f}% ячеек: χ² будет ненадёжен, объедините редкие категории."]
            if getattr(c, "small_expected", 0) > 0.2 else [])


def default_chart_title(ks: tuple) -> str:
    cands = [r for r in RULES if r.pattern == ks]
    if cands:
        return min(cands, key=lambda r: r.priority).title
    if len(ks) >= 3 and all(k in ("num", "ord") for k in ks):
        return "Матрица корреляций"
    return "—"


def recommend(frame: pd.DataFrame, cols, kinds: dict, profiles: dict):
    """Возвращает (ctx, [Rec]) — рекомендации по приоритету."""
    ctx = make_ctx(frame, cols, kinds)
    recs = []
    if len(cols) <= 2:
        for r in RULES:
            if r.pattern == ctx.ks and (r.cond is None or r.cond(ctx)):
                recs.append(Rec(r.chart, r.title, r.priority, r.reason(ctx), r.warn(ctx) if r.warn else []))
    elif all(k in ("num", "ord") for k in ctx.ks):
        recs.append(Rec("corr_heatmap", "Матрица корреляций (Спирмен)", 1,
                        f"{len(cols)} числовых/порядковых переменных: тепловая карта ранговых корреляций показывает все пары сразу.", []))
        if len(cols) <= 6:
            recs.append(Rec("scatter_matrix", "Матрица диаграмм рассеяния", 2,
                            "Форму каждой связи видно на отдельной диаграмме (до 6 переменных).", []))
    elif sorted(ctx.ks) == ["cat", "num", "num"]:
        recs.append(Rec("scatter_color", "Диаграмма рассеяния с цветом по группам", 1,
                        "Две числовые переменные, раскрашенные по категории: видно, различается ли связь между группами.", []))
    if ctx.n < 10:
        for i, r in enumerate(recs):
            recs[i] = r._replace(warnings=[f"Мало наблюдений (n = {ctx.n}): график малоинформативен."] + r.warnings)
    recs.sort(key=lambda r: r.priority)
    return ctx, recs


# ----------------------------------------------------------------------------
# ОТРИСОВКА
# ----------------------------------------------------------------------------
def _layout(fig, title):
    fig.update_layout(title=title, template="plotly_white", height=480, margin=dict(l=40, r=20, t=60, b=40))
    return fig


def _level_order(frame, col, kind, by=None):
    """Порядок категорий: порядковые — по значению, остальные — по медиане (если есть by) или частоте."""
    if kind == "ord":
        return [str(v) if not float(v).is_integer() else str(int(v)) for v in sorted(frame[col].unique())]
    if by is not None:
        return frame.groupby(col)[by].median().sort_values(ascending=False).index.astype(str).tolist()
    return frame[col].value_counts().index.astype(str).tolist()


def _as_cat(frame, col, kind):
    out = frame.copy()
    if kind == "ord":
        v = out[col]
        out[col] = v.map(lambda z: str(int(z)) if float(z).is_integer() else str(z))
    else:
        out[col] = out[col].astype(str)
    return out


def _collapse(s: pd.Series, top=TOP_LEVELS) -> pd.Series:
    keep = s.value_counts().index[:top]
    return s.where(s.isin(keep), "Прочие")


def _bin_time(t: pd.Series, y: pd.Series, nbins=100):
    epoch = pd.Timestamp("1970-01-01")
    sec = ((t - epoch) / pd.Timedelta(seconds=1)).to_numpy(float)
    lo, hi = sec.min(), sec.max()
    if hi == lo:
        return t, y
    step = (hi - lo) / nbins
    b = np.minimum(((sec - lo) // step).astype(int), nbins - 1)
    g = pd.DataFrame({"b": b, "y": y.to_numpy()}).groupby("b")["y"].mean()
    centers = lo + (g.index.to_numpy() + 0.5) * step
    return epoch + pd.to_timedelta(centers, unit="s"), g.reset_index(drop=True)


def render(chart: str, frame: pd.DataFrame, cols, kinds: dict, ctx) -> go.Figure:
    a = cols[0]
    b = cols[1] if len(cols) > 1 else None

    if chart == "hist":
        return _layout(px.histogram(frame, x=a, marginal="box", nbins=None), f"Распределение: {a}")
    if chart == "qq":
        (osm, osr), (slope, intercept, r) = stats.probplot(frame[a].to_numpy(), dist="norm")
        fig = go.Figure(go.Scatter(x=osm, y=osr, mode="markers", name="наблюдения"))
        fig.add_trace(go.Scatter(x=[osm.min(), osm.max()], y=[slope * osm.min() + intercept, slope * osm.max() + intercept],
                                 mode="lines", name="нормальное", line=dict(color="crimson")))
        fig.update_xaxes(title="Теоретические квантили")
        fig.update_yaxes(title=a)
        return _layout(fig, f"Q-Q график: {a} (R = {f2(r)})")
    if chart == "bar_freq":
        s = _collapse(frame[a].astype(str))
        vc = s.value_counts().rename_axis(a).reset_index(name="n")
        vc["Доля"] = (vc["n"] / vc["n"].sum() * 100).round(1)
        vc["label"] = vc.apply(lambda r: f"{r['n']} ({r['Доля']}%)".replace(".", ","), axis=1)
        fig = px.bar(vc, x="n", y=a, orientation="h", text="label")
        fig.update_yaxes(categoryorder="total ascending")
        fig.update_xaxes(title="Число наблюдений")
        return _layout(fig, f"Частоты: {a}")
    if chart == "bar_ordinal":
        pf = _as_cat(frame, a, "ord")
        order = _level_order(frame, a, "ord")
        vc = pf[a].value_counts().reindex(order).rename_axis(a).reset_index(name="n")
        fig = px.bar(vc, x=a, y="n", text="n", category_orders={a: order})
        return _layout(fig, f"Распределение по уровням шкалы: {a}")
    if chart == "time_count":
        return _layout(px.histogram(frame, x=a, nbins=40), f"Записи во времени: {a}")
    if chart == "scatter":
        d = frame.sample(2000, random_state=0) if len(frame) > 2000 else frame
        fig = px.scatter(d, x=a, y=b, opacity=0.65)
        if d[a].nunique() > 1:
            m, c0 = np.polyfit(d[a], d[b], 1)
            xs = np.array([d[a].min(), d[a].max()])
            fig.add_trace(go.Scatter(x=xs, y=m * xs + c0, mode="lines", name="линейный тренд", line=dict(color="crimson")))
        return _layout(fig, f"{b} против {a}")
    if chart == "density2d":
        fig = px.density_heatmap(frame, x=a, y=b, nbinsx=40, nbinsy=40, color_continuous_scale="Blues",
                                 marginal_x="histogram", marginal_y="histogram")
        return _layout(fig, f"Плотность: {a} × {b}")
    if chart in ("box_groups", "violin_groups"):
        pf = _as_cat(frame, a, kinds[a])
        order = _level_order(frame, a, kinds[a], by=b)
        if kinds[a] == "cat" and pf[a].nunique() > TOP_LEVELS:
            pf[a] = _collapse(pf[a])
            order = [o for o in order if o in set(pf[a])] + (["Прочие"] if "Прочие" in set(pf[a]) else [])
        if chart == "box_groups":
            fig = px.box(pf, x=a, y=b, color=a, points="all" if len(pf) <= 500 else "outliers", category_orders={a: order})
        else:
            fig = px.violin(pf, x=a, y=b, color=a, box=True, points=False, category_orders={a: order})
        fig.update_layout(showlegend=False)
        return _layout(fig, f"{b} по группам {a}")
    if chart == "line_time":
        d = frame.sort_values(a)
        if len(d) > 300:
            x, y = _bin_time(d[a], d[b])
            fig = go.Figure(go.Scatter(x=x, y=y, mode="lines+markers", name="среднее по интервалу"))
            fig.add_trace(go.Scatter(x=d[a].iloc[::max(len(d) // 1500, 1)], y=d[b].iloc[::max(len(d) // 1500, 1)],
                                     mode="markers", name="наблюдения", marker=dict(opacity=0.2, size=4)))
        else:
            fig = go.Figure(go.Scatter(x=d[a], y=d[b], mode="lines+markers", name=b))
        fig.update_yaxes(title=b)
        return _layout(fig, f"{b} во времени")
    if chart in ("stacked_bar", "heatmap_ct"):
        pf = _as_cat(frame, a, kinds[a])
        pf = _as_cat(pf, b, kinds[b])
        ct = pd.crosstab(pf[a], pf[b])
        if chart == "stacked_bar":
            pct = ct.div(ct.sum(axis=1), axis=0) * 100
            long = pct.reset_index().melt(id_vars=a, var_name=b, value_name="Доля, %")
            fig = px.bar(long, x=a, y="Доля, %", color=b, text_auto=".0f")
            fig.update_layout(barmode="stack")
            return _layout(fig, f"Доли «{b}» внутри групп «{a}»")
        fig = px.imshow(ct, text_auto=True, aspect="auto", color_continuous_scale="Blues")
        fig.update_xaxes(title=b)
        fig.update_yaxes(title=a)
        return _layout(fig, f"Таблица сопряжённости: {a} × {b}")
    if chart == "corr_heatmap":
        corr = frame[list(cols)].corr(method="spearman")
        fig = px.imshow(corr, text_auto=".2f", zmin=-1, zmax=1, color_continuous_scale="RdBu_r", aspect="auto")
        return _layout(fig, "Ранговые корреляции (Спирмен)")
    if chart == "scatter_matrix":
        return _layout(px.scatter_matrix(frame, dimensions=list(cols), opacity=0.5), "Матрица диаграмм рассеяния")
    if chart == "scatter_color":
        cat = next(c for c in cols if kinds[c] == "cat")
        nums = [c for c in cols if c != cat]
        d = _as_cat(frame, cat, "cat")
        d[cat] = _collapse(d[cat], 8)
        return _layout(px.scatter(d, x=nums[0], y=nums[1], color=cat, opacity=0.7), f"{nums[1]} против {nums[0]} по группам {cat}")
    raise ValueError(f"Неизвестный график: {chart}")


def render_group_trends(frame: pd.DataFrame, group_col: str, x_col: str, y_col: str,
                        align_origins: bool = False, show_points: bool = True):
    """Общий график независимых групп и линейные аппроксимации без проверки равенства наклонов.

    align_origins переносит начало X к минимальному X группы, а начало Y — к
    предсказанному значению регрессии в этой точке. Исходные k и b остаются в таблице.
    """
    fig = go.Figure()
    rows, warnings = [], []
    palette = px.colors.qualitative.Plotly
    names = sorted(frame[group_col].dropna().astype(str).unique())
    if len(names) > 12:
        warnings.append("Показаны первые 12 групп; для остальных настройте фильтр строк.")
        names = names[:12]

    for index, name in enumerate(names):
        part = frame.loc[frame[group_col].astype(str).eq(name), [x_col, y_col]].copy()
        part = part.replace([np.inf, -np.inf], np.nan).dropna().sort_values(x_col)
        x = part[x_col].to_numpy(dtype=float)
        y = part[y_col].to_numpy(dtype=float)
        if len(x) < 3 or np.unique(x).size < 2:
            warnings.append(f"Группа «{name}»: для регрессии нужны минимум 3 наблюдения и 2 различных X.")
            continue
        fit = stats.linregress(x, y)
        xmin, xmax = float(x.min()), float(x.max())
        shift_x = xmin if align_origins else 0.0
        shift_y = float(fit.slope * xmin + fit.intercept) if align_origins else 0.0
        color = palette[index % len(palette)]

        if show_points:
            fig.add_trace(go.Scatter(
                x=x - shift_x, y=y - shift_y, mode="markers",
                name=str(name), legendgroup=str(name),
                marker=dict(color=color, size=6, opacity=0.48),
                hovertemplate=f"Группа: {name}<extra></extra><br>X: %{{x:.3f}}<br>Y: %{{y:.3f}}"))
        xx = np.linspace(xmin, xmax, 80)
        fig.add_trace(go.Scatter(
            x=xx - shift_x, y=fit.slope * xx + fit.intercept - shift_y,
            mode="lines", name=f"{name}: k={fit.slope:.4g}",
            legendgroup=str(name), showlegend=True,
            line=dict(color=color, width=3)))

        ci_low, ci_high = np.nan, np.nan
        if np.isfinite(fit.stderr) and len(x) > 2:
            margin = stats.t.ppf(0.975, len(x) - 2) * fit.stderr
            ci_low, ci_high = fit.slope - margin, fit.slope + margin
        rows.append({"Группа": name, "n": len(x), "k (наклон)": fit.slope,
                     "b (исходный)": fit.intercept, "R²": fit.rvalue ** 2,
                     "95% ДИ k: нижняя": ci_low, "95% ДИ k: верхняя": ci_high,
                     "X min": xmin, "X max": xmax})

    if rows:
        lo = max(r["X min"] for r in rows)
        hi = min(r["X max"] for r in rows)
        if len(rows) > 1 and lo >= hi:
            warnings.append("Диапазоны X групп не имеют общего интервала: сравнение наклонов возможно, "
                            "но непосредственное сравнение уровней Y потребовало бы экстраполяции.")
    fig.update_xaxes(title=(f"{x_col} (от начала каждой группы)" if align_origins else x_col))
    fig.update_yaxes(title=(f"{y_col} (от линии регрессии в начале группы)" if align_origins else y_col))
    _layout(fig, "Сравнение линейных трендов по группам")
    return fig, pd.DataFrame(rows), warnings
