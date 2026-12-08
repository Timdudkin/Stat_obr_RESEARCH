"""Главная страница Research Lab с доступными проектами и понятным созданием."""
from __future__ import annotations

import streamlit as st
from core.project_manager import ProjectManager
from ui.theme import brand_html


def render_project_home(manager: ProjectManager) -> str | None:
    with st.sidebar:
        st.markdown(brand_html(), unsafe_allow_html=True)
        st.caption("Локальная среда исследований")
        st.divider()
        st.caption("Проекты хранятся на этом компьютере. Исходные таблицы не изменяются.")

    st.markdown("<div class='so-eyebrow'>Исследовательская среда</div>", unsafe_allow_html=True)
    st.title("Мои проекты")
    st.markdown("<div class='so-lead'>Исследования, источники данных, статистика и отчёты — в одном рабочем пространстве.</div>",
                unsafe_allow_html=True)
    projects = manager.list()
    a, b, c = st.columns(3)
    a.metric("Исследовательских проектов", len(projects))
    b.metric("Режим работы", "Локальный")
    c.metric("Интерфейс", "Research Lab")

    with st.expander("+ Создать исследование", expanded=not bool(projects)):
        with st.form("create_project", clear_on_submit=True):
            st.markdown("**Новый проект**")
            name = st.text_input("Название исследования", placeholder="Например, Исследование постурального баланса")
            description = st.text_area("Цель или описание (необязательно)", height=95)
            created = st.form_submit_button("Создать проект", type="primary", use_container_width=True)
        if created:
            try:
                return manager.create(name, description)["id"]
            except ValueError as exc:
                st.error(str(exc))

    st.subheader("Недавние проекты")
    if not projects:
        st.info("Пока нет исследований. Создайте первый проект в форме выше.")
        return None
    cols = st.columns(2)
    for idx, project in enumerate(projects):
        with cols[idx % 2]:
            with st.container(border=True):
                st.markdown("<div class='so-card-label'>Исследовательский проект</div>", unsafe_allow_html=True)
                st.markdown(f"#### {project['name']}")
                st.caption(project['description'][:170] if project['description'] else "Описание не добавлено")
                st.caption(f"Создан {project['created_at'][:10]}")
                if st.button("Открыть проект", key=f"open_{project['id']}",
                             type="primary", use_container_width=True):
                    return project['id']
    return None
