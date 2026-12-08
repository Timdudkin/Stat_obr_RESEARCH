"""Шесть понятных разделов вместо плоского списка из 13 инструментов.

Все старые маршруты сохранены: это представление, не миграция данных.
"""
from __future__ import annotations

import streamlit as st

from ui.theme import brand_html
from ui.nav_schema import SECTIONS, SECTION_HELP, validate_routes


def go_to(project_id: str, section: str, route: str) -> None:
    """Устанавливать state из on_click (до создания виджетов на новом прогоне)."""
    if route not in SECTIONS.get(section, ()):
        raise ValueError("Неизвестный маршрут интерфейса")
    st.session_state[f"workspace_section_{project_id}"] = section
    st.session_state[f"workspace_tool_{project_id}_{section}"] = route


def render_navigation(project_id: str, project_name: str) -> str:
    with st.sidebar:
        st.markdown(brand_html(), unsafe_allow_html=True)
        st.caption(f"Проект: {project_name}")
        if st.button("Все проекты", key="home_projects", use_container_width=True):
            st.session_state.pop("selected_project_id", None)
            st.session_state.pop("workspace_active_dataset", None)
            st.rerun()
        st.markdown("<div class='so-divider'></div>", unsafe_allow_html=True)
        selected = st.radio("Рабочая область", tuple(SECTIONS),
                            key=f"workspace_section_{project_id}",
                            label_visibility="collapsed")
        st.caption(SECTION_HELP[selected])
        tools = SECTIONS[selected]
        if len(tools) == 1:
            return tools[0]
        return st.selectbox("Инструмент", tools,
                            key=f"workspace_tool_{project_id}_{selected}")
