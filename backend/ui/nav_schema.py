"""Декларативная карта интерфейса. Не требует Streamlit и доступна автотестам."""
from __future__ import annotations

from typing import Mapping

SECTIONS: Mapping[str, tuple[str, ...]] = {
    "Обзор": ("Обзор",),
    "Данные": ("Рабочий стол", "Редактор ячеек", "История версий", "Происхождение строк", "Идентификаторы"),
    "Подготовка": ("Объединение в проекте", "Группы по ID"),
    "Исследования": ("Исследования", "Повторные измерения", "Три и более визита"),
    "Результаты": ("Исследовательские материалы",),
    "Система": ("Целостность и резервные копии",),
}

SECTION_HELP = {
    "Обзор": "Состояние исследования",
    "Данные": "Таблицы и их версии",
    "Подготовка": "Объединение и группы",
    "Исследования": "Гипотезы и статистика",
    "Результаты": "Сохранённые материалы",
    "Система": "Целостность и резервные копии",
}


def validate_routes() -> bool:
    routes = [route for section in SECTIONS.values() for route in section]
    return len(SECTIONS) == 6 and len(routes) == len(set(routes)) == 13 and set(SECTIONS) == set(SECTION_HELP)


def section_for_route(route: str) -> str:
    for section, routes in SECTIONS.items():
        if route in routes:
            return section
    raise ValueError(f"Неизвестный маршрут: {route}")
