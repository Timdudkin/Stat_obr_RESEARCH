"""Тесты навигации и безопасных фрагментов оформления; не требуют Streamlit."""
from html import escape
import pytest

from ui.nav_schema import SECTIONS, SECTION_HELP, validate_routes, section_for_route
from ui.theme import STYLES, PALETTE, brand_html, source_label


OLD_ROUTES = {
    'Обзор', 'Рабочий стол', 'Редактор ячеек', 'Исследовательские материалы',
    'Исследования', 'Группы по ID', 'Объединение в проекте', 'Идентификаторы',
    'Повторные измерения', 'Три и более визита', 'История версий',
    'Происхождение строк', 'Целостность и резервные копии',
}


def test_six_sections_preserve_all_thirteen_existing_routes():
    assert validate_routes()
    assert len(SECTIONS) == 6
    assert {route for routes in SECTIONS.values() for route in routes} == OLD_ROUTES


@pytest.mark.parametrize('route', sorted(OLD_ROUTES))
def test_route_is_resolvable(route):
    group = section_for_route(route)
    assert route in SECTIONS[group]
    assert SECTION_HELP[group]


def test_reject_undefined_route():
    with pytest.raises(ValueError, match='Неизвестный маршрут'):
        section_for_route('Здесь нет раздела')


def test_html_fragments_escape_untrusted_filename():
    suspicious = '<img src=x onerror=alert(1)>'
    fragment = source_label(suspicious, 3)
    assert suspicious not in fragment
    assert escape(suspicious) in fragment
    assert 'v3' in fragment


def test_design_tokens_and_styles_are_present():
    assert PALETTE['primary'] == '#117C75'
    assert 'stSidebar' in STYLES
    assert 'stMetric' in STYLES
    assert '<div' in brand_html()
