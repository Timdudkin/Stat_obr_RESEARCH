"""Обзор проекта: проверяемые метрики из метаданных, без скрытых расчётов."""
from __future__ import annotations

import streamlit as st
from ui.navigation import go_to


def _open_dataset(project_id: str, dataset_id: str) -> None:
    """Callback до перерисовки: не изменять живой виджет после его создания."""
    st.session_state[f"dataset_selector_{project_id}"] = dataset_id
    go_to(project_id, "Данные", "Рабочий стол")


def render_dashboard(storage, research, studies, project, datasets: list[dict], active_id: str | None) -> None:
    project_id = project["id"]
    st.markdown("<div class='so-eyebrow'>Обзор проекта</div>", unsafe_allow_html=True)
    st.title(project["name"])
    st.caption(project["description"] or "Добавьте описание исследования позднее — текущие данные уже сохраняются.")

    total_versions = 0
    total_rows = 0
    dataset_cards = []
    for ds in datasets:
        versions = storage.list_versions(project_id, ds["id"])
        total_versions += len(versions)
        current = next((v for v in versions if v["number"] == ds["current_version"]), None)
        if current:
            total_rows += current["rows"]
        dataset_cards.append((ds, current))

    study_count = result_count = 0
    stale_count = 0
    if active_id:
        try:
            study_rows = studies.list(project_id, active_id)
            study_count = len(study_rows)
            stale_count += sum(bool(x.get("stale", False)) for x in study_rows)
            result_rows = research.list_reports(project_id, active_id)
            result_count = len(result_rows)
            stale_count += sum(bool(x.get("stale", False)) for x in result_rows)
        except (KeyError, ValueError):
            st.warning("Не удалось загрузить часть исследовательских материалов. Проверьте состояние проекта.")

    metrics = st.columns(4)
    metrics[0].metric("Таблицы", len(datasets))
    metrics[1].metric("Версии данных", total_versions)
    metrics[2].metric("Исследования¹", study_count)
    metrics[3].metric("Результаты¹", result_count)
    st.caption("¹ Показатели относятся к выбранному набору данных, а не ко всем таблицам проекта.")

    if stale_count:
        st.warning(f"Связанные с текущей таблицей материалы требуют проверки: {stale_count}. Они не удалены.")

    st.markdown("### Данные проекта")
    if not datasets:
        st.info("Исходных файлов пока нет. Откройте «Добавить таблицы» в боковой панели, чтобы загрузить Excel, CSV или JSON.")
    else:
        for ds, latest in dataset_cards:
            with st.container(border=True):
                main, meta, actions = st.columns([4, 2, 1.5], vertical_alignment="center")
                main.markdown(f"**{ds['name']}**")
                main.caption(f"Добавлен {ds['created_at'][:10]}")
                if latest:
                    meta.caption(f"Версия {latest['number']} · {latest['rows']} строк · {latest['cols']} столбцов")
                else:
                    meta.caption("Версии недоступны")
                actions.button("Открыть", key=f"open_ds_{ds['id']}", use_container_width=True,
                               on_click=_open_dataset, args=(project_id, ds['id']))

    st.markdown("### Следующие действия")
    col1, col2, col3 = st.columns(3)
    with col1:
        with st.container(border=True):
            st.markdown("**Проверить данные**")
            st.caption("Пропуски, типы, дубликаты, очистка и история.")
            st.button("Открыть обработку", disabled=not bool(datasets),
                      key=f"dash_data_{project_id}", use_container_width=True,
                      on_click=go_to, args=(project_id, "Данные", "Рабочий стол"))
    with col2:
        with st.container(border=True):
            st.markdown("**Сформулировать гипотезу**")
            st.caption("Карточки исследований, повторные измерения и статистика.")
            st.button("Открыть исследования", disabled=not bool(datasets),
                      key=f"dash_studies_{project_id}", use_container_width=True,
                      on_click=go_to, args=(project_id, "Исследования", "Исследования"))
    with col3:
        with st.container(border=True):
            st.markdown("**Проверить результаты**")
            st.caption("Сохранённые сценарии, графики и отчёты.")
            st.button("Открыть результаты", disabled=not bool(datasets),
                      key=f"dash_results_{project_id}", use_container_width=True,
                      on_click=go_to, args=(project_id, "Результаты", "Исследовательские материалы"))

    st.caption("Версии исходных данных сохраняются отдельно. Статистика относится к конкретным снимкам и не пересчитывается незаметно.")
