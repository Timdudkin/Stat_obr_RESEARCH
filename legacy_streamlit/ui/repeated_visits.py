"""Интерфейс многократных визитов: расчёт только по явно выбранным визитам."""
from __future__ import annotations

import json
import streamlit as st
import pandas as pd

from core.identity_manager import audit_identifiers
from core.longitudinal import available_visits
from core.project_storage import ConflictError
from core.repeated_visits import MULTI_METHODS, MAX_VISITS


def _label(parts: list[str]) -> str:
    return " / ".join(parts)


def _show_result(result: dict) -> None:
    metrics = st.columns(4)
    metrics[0].metric("Полных пациентов", result["n_complete_patients"])
    metrics[1].metric("Неполных визитов", result["n_incomplete_visits"])
    metrics[2].metric("Пропусков показателя", result["n_missing_outcome"])
    metrics[3].metric("Визитов", result["n_visits"])
    st.write(f"**Фридман:** χ² = {result['statistic']:.5g}; "
             f"p = {result['p']:.5g}; Kendall W = {result['kendall_w']:.4g}")
    st.dataframe(pd.DataFrame([{"Визит": _label(r["visit"]), "Среднее": r["mean"],
                                "Медиана": r["median"], "SD": r["sd"]}
                               for r in result["per_visit"]]), hide_index=True)
    if result["posthoc"]:
        st.subheader("Попарные сравнения (Уилкоксон + Холм)")
        st.dataframe(pd.DataFrame([{"Визит 1": _label(r["first_visit"]),
                                    "Визит 2": _label(r["second_visit"]),
                                    "Разность средних": r["mean_difference"],
                                    "p": r["p_raw"], "p Холма": r["p_holm"]}
                                   for r in result["posthoc"]]), hide_index=True)
    for warning in result["warnings"]:
        st.warning(warning)


def render_repeated_visits(manager, project_id: str, dataset_id: str) -> None:
    ds = manager.storage.get_dataset(project_id, dataset_id)
    st.title("Три и более визита")
    st.caption(f"{ds['name']} · версия {ds['current_version']}")
    st.info("Для ≥3 визитов доступен критерий Фридмана по полным наблюдениям одного и того же пациента. "
            "Неполные записи исключаются из расчёта, но учитываются в аудите. "
            "Нельзя автоматически усреднять несколько измерений пациента в рамках визита.")
    saved = manager.identities.get(project_id, dataset_id)
    if saved is None or saved["stale"]:
        st.warning("Нужна актуальная схема ключей пациента и визита в разделе «Идентификаторы».")
    else:
        frame = manager.storage.load_dataset(project_id, dataset_id)
        audit = audit_identifiers(frame, saved["spec"])
        if not saved["spec"]["visit"] or not audit["valid"]:
            st.error("Схема ключей не подходит: " + "; ".join(audit["warnings"]))
        else:
            visits = available_visits(frame, saved["spec"])
            excluded = {col for group in saved["spec"].values() for col in group}
            candidates = [col for col in frame.columns if col not in excluded]
            if len(visits) < 3 or not candidates:
                st.warning("Необходимы не менее трёх визитов и показатель для расчёта.")
            else:
                with st.form(f"repeated_visits_{dataset_id}_{ds['current_version']}"):
                    outcome = st.selectbox("Числовой показатель", candidates)
                    indices = st.multiselect("Визиты в порядке исследования", range(len(visits)),
                                             default=list(range(min(3, len(visits)))),
                                             format_func=lambda i: _label(visits[i]),
                                             help="Выберите от 3 до 12 визитов. Порядок важен для чтения результатов.")
                    method = st.selectbox("Статистический метод", list(MULTI_METHODS),
                                          format_func=MULTI_METHODS.get)
                    posthoc = st.checkbox("Рассчитать попарные сравнения с поправкой Холма")
                    st.caption("Попарные сравнения вычисляются для всех выбранных пар, не по значимости основного теста.")
                    submitted = st.form_submit_button("Проверить и сохранить", type="primary")
                if submitted:
                    plan = {"visits": [visits[i] for i in indices], "outcome": outcome,
                            "method": method, "posthoc": posthoc}
                    try:
                        data = manager.preview(project_id, dataset_id, plan)
                        run_id = manager.save(project_id, dataset_id, ds["current_version"], plan)
                    except (ValueError, TypeError, ConflictError, RuntimeError, KeyError) as exc:
                        st.error(str(exc))
                    else:
                        st.success(f"Сохранено исследование {run_id[:8]}")
                        _show_result(data)
    entries = manager.list(project_id, dataset_id)
    st.subheader(f"Сохранённые расчёты ({len(entries)})")
    for run in entries:
        with st.expander(f"{run['plan']['outcome']} · {len(run['plan']['visits'])} визита/визитов "
                         f"· v{run['source_version']}" + (" · требует проверки" if run["stale"] else "")):
            _show_result(run["result"])
            if st.button("Проверить воспроизводимость", key=f"replay_repeated_{run['id']}"):
                try:
                    result = manager.replay(project_id, dataset_id, run["id"])
                    if result["reproduced"]:
                        st.success("Результат совпал с повторным расчётом по историческим данным.")
                    else:
                        st.error("Результаты отличаются — проверьте исходные данные и версии алгоритмов.")
                except (ValueError, KeyError, IOError, RuntimeError) as exc:
                    st.error(str(exc))
            st.download_button("Скачать агрегированный JSON",
                               json.dumps(run, ensure_ascii=False, indent=2),
                               file_name=f"multi_visits_{run['id']}.json", mime="application/json",
                               key=f"download_repeated_{run['id']}")
