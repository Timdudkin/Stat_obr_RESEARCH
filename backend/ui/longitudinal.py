"""Визуальный мастер сравнения двух визитов внутри одного набора данных."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from core.identity_manager import audit_identifiers
from core.longitudinal import METHODS, available_visits
from core.project_storage import ConflictError


def _visit_text(values) -> str:
    return " / ".join(values)


def _show_result(data: dict):
    k = st.columns(4)
    k[0].metric("Полных пар", data["n_complete_pairs"])
    k[1].metric("Без 2-го визита", data["n_baseline_only"])
    k[2].metric("Без 1-го визита", data["n_followup_only"])
    k[3].metric("Пропущен показатель", data["n_missing_outcome"])
    st.write(f"**Изменение ({_visit_text(data['followup'])} − {_visit_text(data['baseline'])}):** "
             f"среднее {data['mean_change']:.4g}; медиана {data['median_change']:.4g}")
    st.write(f"**{METHODS[data['method']]}:** статистика = {data['statistic']:.4g}; p = {data['p']:.5g}")
    if data["mean_change_ci95"] is not None:
        low, high = data["mean_change_ci95"]
        st.caption(f"95% ДИ среднего изменения: [{low:.4g}; {high:.4g}]. Размер эффекта dz: {data['cohen_dz']:.4g}")
    for warning in data["warnings"]:
        st.warning(warning)


def render_longitudinal(manager, project_id: str, dataset_id: str) -> None:
    ds = manager.storage.get_dataset(project_id, dataset_id)
    st.title("Повторные измерения — два визита")
    st.caption(f"{ds['name']} · текущая версия {ds['current_version']}")
    st.info("Сопоставляются только наблюдения одного пациента. Программа не агрегирует "
            "несколько измерений одного визита и не выводит идентичность человека из ФИО. "
            "Сначала настройте проверенные ключи в разделе «Идентификаторы».")
    saved = manager.identities.get(project_id, dataset_id)
    if saved is None or saved["stale"]:
        st.warning("Нет актуальной подтверждённой схемы ID пациента/визита. Сначала настройте её.")
    else:
        frame = manager.storage.load_dataset(project_id, dataset_id)
        report = audit_identifiers(frame, saved["spec"])
        if not saved["spec"]["visit"]:
            st.warning("В схеме ID не задан ключ визита.")
        elif not report["valid"]:
            st.error("Есть проблемы с ключами ID: " + "; ".join(report["warnings"]))
        else:
            try:
                visits = available_visits(frame, saved["spec"])
            except (ValueError, TypeError) as exc:
                st.error(str(exc))
                visits = []
            excluded_cols = {c for group in saved["spec"].values() for c in group}
            candidates = [c for c in frame.columns if c not in excluded_cols]
            if len(visits) < 2 or not candidates:
                st.warning("Нужны минимум два разных визита и показатель для сравнения.")
            else:
                with st.form(f"paired_visits_{dataset_id}_{ds['current_version']}"):
                    outcome = st.selectbox("Анализируемый показатель", candidates)
                    base = st.selectbox("Первый визит", range(len(visits)), format_func=lambda i: _visit_text(visits[i]))
                    next_options = [i for i in range(len(visits)) if i != base]
                    followup = st.selectbox("Второй визит", next_options, format_func=lambda i: _visit_text(visits[i]))
                    method = st.radio("Статистический тест", list(METHODS), format_func=METHODS.get)
                    st.caption("Метод задаётся исследователем; автоматического выбора по одному p-тесту нормальности нет.")
                    submit = st.form_submit_button("Проверить пары и сохранить расчёт", type="primary")
                if submit:
                    plan = {"outcome": outcome, "baseline": visits[base],
                            "followup": visits[followup], "method": method}
                    try:
                        result = manager.preview(project_id, dataset_id, plan)
                        run_id = manager.save(project_id, dataset_id, ds["current_version"], plan)
                    except (ValueError, TypeError, ConflictError, RuntimeError, KeyError) as exc:
                        st.error(str(exc))
                    else:
                        st.success(f"Расчёт сохранён: {run_id[:8]}")
                        _show_result(result)
    entries = manager.list(project_id, dataset_id)
    st.subheader(f"Сохранённые расчёты ({len(entries)})")
    for item in entries:
        with st.expander(f"{item['plan']['outcome']}: {_visit_text(item['plan']['baseline'])} → "
                         f"{_visit_text(item['plan']['followup'])} · v{item['source_version']}" +
                         (" · устарел" if item["stale"] else "")):
            _show_result(item["result"])
            if st.button("Проверить воспроизводимость", key=f"replay_{item['id']}"):
                try:
                    output = manager.replay(project_id, dataset_id, item["id"])
                    if output["reproduced"]:
                        st.success("Численные показатели совпали при повторном расчёте из исторического снимка.")
                    else:
                        st.error("Результаты различаются! Проверьте версии алгоритмов и исходных данных.")
                except (KeyError, ValueError, IOError, RuntimeError) as exc:
                    st.error(str(exc))
            st.download_button("Скачать агрегированный JSON", json.dumps(item, ensure_ascii=False, indent=2),
                               file_name=f"paired_{item['id']}.json", mime="application/json",
                               key=f"download_{item['id']}")
