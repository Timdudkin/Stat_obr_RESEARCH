"""Streamlit: явная настройка и проверка ключей пациента/визита/измерения."""
from __future__ import annotations

import streamlit as st
from core.identity_manager import audit_identifiers
from core.project_storage import ConflictError


def render_identities(identity, project_id: str, dataset_id: str) -> None:
    ds = identity.storage.get_dataset(project_id, dataset_id)
    df = identity.storage.load_dataset(project_id, dataset_id)
    current = ds["current_version"]
    existing = identity.get(project_id, dataset_id)
    st.title("Идентификаторы исследования")
    st.caption(f"{ds['name']} · версия {current}")
    st.info("Укажите **проверенные** ключевые столбцы. Программа не устанавливает тождество пациентов по ФИО, "
            "а только создаёт воспроизводимые псевдонимы на основе выбранных ключей.")
    if existing and existing["stale"]:
        st.warning(f"Ключи были подтверждены для v{existing['source_version']}, а сейчас используется v{current}. "
                   "Перед экспортом выполните проверку и сохраните схему снова.")
    if existing and not existing["stale"]:
        st.success("Для текущей версии есть подтверждённая схема ключей.")

    prior = existing["spec"] if existing else {}
    cols = list(df.columns)
    with st.form(key=f"identity_{dataset_id}_{current}"):
        patient = st.multiselect("Ключ пациента (обязателен)", cols,
                                 default=[c for c in prior.get("patient", []) if c in cols],
                                 help="Используйте устойчивый ID, а не ФИО как единственное доказательство личности.")
        visit = st.multiselect("Дополнительный ключ визита", cols,
                               default=[c for c in prior.get("visit", []) if c in cols],
                               help="Ключ визита уникален внутри пациента; одна строка не обязательно означает один визит.")
        measurement = st.multiselect("Дополнительный ключ измерения", cols,
                                     default=[c for c in prior.get("measurement", []) if c in cols],
                                     help="Пара пациент+визит+измерение должна быть уникальна для каждой строки.")
        submitted = st.form_submit_button("Проверить и сохранить ключи", type="primary")
    st.caption("Каждый столбец может быть выбран только на одном уровне. Совпадения программа проверит перед сохранением.")
    if submitted:
        try:
            result = identity.save(project_id, dataset_id, {
                "patient": patient, "visit": visit, "measurement": measurement,
            }, current)
        except (ValueError, TypeError, ConflictError, RuntimeError) as exc:
            st.error(str(exc))
        else:
            st.success(f"Проверка пройдена: {result['patients']} пациентов, {result['visits']} визитов, "
                       f"{result['measurements']} отдельных измерений. Схема сохранена.")
            st.rerun()

    if existing and not existing["stale"]:
        audit = audit_identifiers(df, existing["spec"])
        m = st.columns(3)
        m[0].metric("Пациентов (ключей)", audit["patients"])
        m[1].metric("Визитов (ключей)", audit["visits"] if existing["spec"]["visit"] else "Не задан")
        m[2].metric("Измерений (ключей)", audit["measurements"] if existing["spec"]["measurement"] else "Не задан")
        if not audit["valid"]:
            st.error("В данных обнаружены проблемы с ключами. Обновите схему после проверки.")
        else:
            try:
                output = identity.export_with_ids(project_id, dataset_id)
            except (RuntimeError, ConflictError, ValueError) as exc:
                st.error(str(exc))
            else:
                st.dataframe(output.head(25), hide_index=True)
                st.download_button("Скачать таблицу с псевдо-ID (CSV)",
                                   data=output.to_csv(index=False).encode("utf-8-sig"),
                                   file_name="with_research_ids.csv", mime="text/csv")
                st.warning("Псевдо-ID не являются обезличиванием: исходные столбцы остаются в файле. "
                           "Не публикуйте его как анонимный набор данных.")
                st.caption("Псевдонимы стабильны в рамках проекта, пока сохранён файл .identity_key и не меняются значения ключей. "
                           "Не удаляйте этот файл при резервном копировании проекта.")
