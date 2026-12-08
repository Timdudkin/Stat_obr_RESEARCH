"""Проверяемая логика отображения данных — отдельно от Streamlit.

Внимание: позиция строки всегда относится к исходной версии набора данных;
сортировка и поиск внутри UI не изменяют идентификацию наблюдений.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import pandas as pd

PAGE_SIZES = (25, 50, 100)


@dataclass(frozen=True)
class TableWindow:
    positions: tuple[int, ...]
    total: int
    pages: int
    page: int
    frame: pd.DataFrame


def table_window(
    frame: pd.DataFrame, *, column: str | None = None,
    query: str = "", page: int = 1, size: int = 50,
) -> TableWindow:
    """Безопасный просмотр с реальными позициями строк, НЕ DataFrame.index.

    Поиск буквальный (не regex), регистронезависимый. Результат не мутирует
    таблицу и не запоминает персональные значения вне сеанса пользователя.
    """
    if size not in PAGE_SIZES:
        raise ValueError("Неподдерживаемый размер страницы")
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise ValueError("Страница должна быть положительным целым числом")
    if column is not None and column not in frame.columns:
        raise ValueError("Столбец поиска отсутствует")
    if not isinstance(query, str):
        raise ValueError("Поиск должен быть текстом")
    selected = list(range(len(frame)))
    if query.strip():
        if column is None:
            searchable = frame.astype("string").apply(
                lambda series: series.str.contains(query.strip(), case=False, regex=False, na=False)
            )
            mask = searchable.any(axis=1).to_numpy(dtype=bool)
        else:
            mask = frame[column].astype("string").str.contains(
                query.strip(), case=False, regex=False, na=False
            ).fillna(False).to_numpy(dtype=bool)
        selected = [pos for pos, keep in enumerate(mask) if keep]
    total = len(selected)
    pages = max(1, (total + size - 1) // size)
    used_page = min(page, pages)
    positions = tuple(selected[(used_page - 1) * size : used_page * size])
    result = frame.iloc[list(positions)].reset_index(drop=True).copy()
    colname = "№ исходной строки"
    while colname in result.columns:
        colname += " (служебный)"
    result.insert(0, colname, [pos + 1 for pos in positions])
    return TableWindow(positions, total, pages, used_page, result)


def review_metrics(decisions: Iterable[dict], total_candidates: int) -> dict[str, int]:
    """Только индикаторы UI. Фактическая валидация 1:1 остаётся в ядре."""
    if isinstance(total_candidates, bool) or not isinstance(total_candidates, int) or total_candidates < 0:
        raise ValueError("Некорректное число кандидатов")
    decisions = list(decisions)
    approved = [d for d in decisions if d.get("decision") == "approved"]
    rejected = sum(d.get("decision") == "rejected" for d in decisions)
    if len(decisions) > total_candidates:
        raise ValueError("Решений больше, чем кандидатов")
    left = [d["left"] for d in approved]
    right = [d["right"] for d in approved]
    return {
        "approved": len(approved), "rejected": rejected,
        "unreviewed": total_candidates - len(decisions),
        "conflicting_left": len(left) - len(set(left)),
        "conflicting_right": len(right) - len(set(right)),
    }


def study_links(spec: dict) -> dict[str, int]:
    """Отображаемые показатели связей без скрытых расчётов или изменения spec."""
    return {
        "groups": len(spec.get("group_ids", [])),
        "plans": len(spec.get("preset_ids", [])),
        "results": len(spec.get("report_ids", [])) + len(spec.get("longitudinal_ids", []))
        + len(spec.get("repeated_ids", [])),
    }
