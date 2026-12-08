"""Материалы исследования: долговечные группы, полные сценарии и снимки результатов."""
from __future__ import annotations

import math
import streamlit as st

from core.analysis_plans import run_analysis_plan
from modules.charts_tab import _report_html


def _replay(research, project_id, dataset_id, source_version, spec):
    """Пересчёт по исходной версии — без подмены актуальной таблицы."""
    try:
        df = research.storage.load_dataset(project_id, dataset_id, source_version)
        result = run_analysis_plan(df, spec)
    except (KeyError, ValueError, TypeError, RuntimeError) as exc:
        st.error(f"Сценарий не удалось воспроизвести: {exc}")
        return
    test = result["result"]
    st.success(f"Расчёт по снимку v{source_version}: {test.name}; n={test.n}")
    if test.p is not None and math.isfinite(float(test.p)):
        st.write(f"p = {float(test.p):.6g}")
    if test.effect is not None and math.isfinite(float(test.effect)):
        st.write(f"Размер эффекта ({test.effect_name}): {float(test.effect):.5g}")
    if result["figure"] is not None:
        st.plotly_chart(result["figure"])
    st.caption("Это новый расчёт по сохранённому снимку, не изменение таблицы и не подтверждение идентичности методик после обновлений кода.")
    return test


def render_research_overview(research, project_id: str, dataset_id: str) -> None:
    dataset = research.storage.get_dataset(project_id, dataset_id)
    version = dataset["current_version"]
    st.caption(f"Набор: {dataset['name']} · актуальная версия: {version}")

    groups = research.list_groups(project_id, dataset_id)
    st.subheader(f"Группы ({len(groups)})")
    if not groups:
        st.info("Группы пока не сохранены. Их можно создать во вкладке «Графики и анализ» рабочего стола.")
    for group in groups:
        stale = group["source_version"] != version
        st.write(f"**{group['spec']['name']}** — версия {group['source_version']}"
                 + (" · ⚠️ требует перепроверки" if stale else " · актуальна"))
    st.caption("Группа, созданная для другой версии, не участвует в новом анализе без подтверждения.")

    presets = research.list_presets(project_id, dataset_id)
    st.subheader(f"Сценарии анализа ({len(presets)})")
    if not presets:
        st.info("Сохранённых сценариев пока нет.")
    for preset in presets:
        with st.container(border=True):
            st.write(f"**{preset['name']}** — v{preset['source_version']}" +
                     (" · ⚠️ историческая версия" if preset["stale"] else ""))
            st.caption(", ".join(preset["spec"].get("columns", [])))
            if st.button("Повторить по исходной версии", key=f"rerun_preset_{dataset_id}_{preset['id']}"):
                _replay(research, project_id, dataset_id, preset["source_version"], preset["spec"])

    reports = research.list_reports(project_id, dataset_id, with_contents=True)
    st.subheader(f"Сохранённые результаты ({len(reports)})")
    if not reports:
        st.info("Для добавления результатов откройте «Рабочий стол» → «Графики и анализ».")
        return
    for i, record in enumerate(reports, 1):
        with st.container(border=True):
            st.write(f"**{i}. {record['title']}**")
            st.caption(f"Рассчитано для версии {record['source_version']}" +
                       (" · ⚠️ неактуальная версия" if record["stale"] else " · актуально"))
            meta = record.get("result_summary")
            if meta:
                st.caption(f"Метод: {meta.get('method', '?')} · n={meta.get('n', '?')} · p={meta.get('p')}")
            if record.get("analysis_spec") is not None:
                if st.button("Проверить повторным расчётом", key=f"rerun_report_{dataset_id}_{record['id']}"):
                    rerun = _replay(research, project_id, dataset_id,
                                    record["source_version"], record["analysis_spec"])
                    if rerun is not None and meta and meta.get("p") is not None and rerun.p is not None:
                        if math.isfinite(float(rerun.p)):
                            if math.isclose(float(rerun.p), float(meta["p"]), rel_tol=1e-10, abs_tol=1e-12):
                                st.success("Повторный p совпал с сохранённым результатом.")
                            else:
                                st.warning("Повторный p отличается от сохранённого. Проверьте версии зависимостей и расчётов.")
            else:
                st.caption("Этот отчёт не содержит полного протокола (создан до v0.3 или вне стандартного теста).")
            if st.button("Удалить результат", key=f"del_result_{dataset_id}_{record['id']}"):
                research.delete_report(project_id, dataset_id, record["id"])
                st.session_state.pop("ch_data_id", None)
                st.rerun()

    include_old = st.checkbox("Включить результаты предыдущих версий", value=False,
                              key=f"include_old_reports_{dataset_id}_{version}")
    items = [r for r in reports if include_old or not r["stale"]]
    st.download_button("📥 Экспортировать выбранные результаты в HTML",
                       data=_report_html([{**r, "_source_version": r["source_version"]} for r in items]).encode("utf-8")
                       if items else b"", file_name="research_results.html", mime="text/html",
                       disabled=not items)
    st.caption("В отчёте есть подписи версий данных. Plotly включается внутрь HTML для автономного просмотра.")
