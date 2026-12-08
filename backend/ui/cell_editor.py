"""Research Lab: поиск и постраничный просмотр + аудируемое редактирование.

Выбор строки выполняется по ПОЗИЦИИ в исходной таблице, а не по индексу
отфильтрованного DataFrame. Применение правок выполняется только через ядро.
"""
from __future__ import annotations

import hashlib

import pandas as pd
import streamlit as st

from core.cell_editor import ControlledCellEditor
from core.project_storage import ConflictError
from ui.view_models import PAGE_SIZES, table_window


def render_cell_editor(editor: ControlledCellEditor, project_id: str, dataset_id: str) -> None:
    st.markdown("<div class='so-eyebrow'>Данные / Редактор</div>", unsafe_allow_html=True)
    st.title("Редактор данных")
    st.caption("Исправления создают новую версию. Внутренний UUID строки не подтверждает личность пациента.")
    storage = editor.storage
    meta = storage.get_dataset(project_id, dataset_id)
    version = meta["current_version"]
    df = storage.load_dataset(project_id, dataset_id, version)
    if df.empty or not len(df.columns):
        st.info("В этой версии набора данных нет доступных ячеек.")
        return
    rows = editor.lineage.snapshot(project_id, dataset_id, version)
    key = f"cell_edits_{project_id}_{dataset_id}_{version}"
    queue = st.session_state.setdefault(key, [])
    k1, k2, k3 = st.columns(3)
    k1.metric("Строк в таблице", f"{len(df):,}".replace(",", " "))
    k2.metric("Версия данных", str(version))
    k3.metric("Правок в очереди", str(len(queue)))

    st.subheader("1. Найти запись")
    s1, s2, s3 = st.columns([2, 2, 1])
    search_col = s1.selectbox("Искать в", [None, *list(df.columns)],
                              format_func=lambda x: "Во всех столбцах" if x is None else str(x),
                              key=f"cell_search_col_{dataset_id}_{version}")
    search = s2.text_input("Поиск по значению", placeholder="Введите часть значения",
                           key=f"cell_search_{dataset_id}_{version}")
    page_size = s3.selectbox("Строк на странице", PAGE_SIZES, index=1,
                             key=f"cell_size_{dataset_id}_{version}")
    # Ключ страницы зависит от условий: при новом поиске страница начинается с 1.
    query_key = hashlib.sha256(repr((search_col, search, page_size)).encode()).hexdigest()[:12]
    first = table_window(df, column=search_col, query=search, size=page_size)
    if first.total == 0:
        st.info("Ничего не найдено. Измените условия поиска; очередь правок сохранена.")
    else:
        current_page = st.number_input("Страница", min_value=1, max_value=first.pages, value=1,
                                       step=1, key=f"cell_page_{dataset_id}_{version}_{query_key}")
        window = table_window(df, column=search_col, query=search, page=int(current_page), size=page_size)
        st.caption(f"Найдено {window.total} записей · страница {window.page} из {window.pages}. "
                   "Номер в первом столбце — номер строки исходной версии.")
        st.dataframe(window.frame, hide_index=True, use_container_width=True, height=330)

        st.subheader("2. Подготовить исправление")
        with st.container(border=True):
            with st.form(f"add_cell_{dataset_id}_{version}_{query_key}_{window.page}"):
                c1, c2 = st.columns([2, 2])
                position = c1.selectbox("Запись из результатов", window.positions,
                                        format_func=lambda pos: f"Исходная строка №{pos + 1}")
                col = c2.selectbox("Изменяемый столбец", list(df.columns))
                old = df.iloc[position][col]
                st.caption(f"Текущее значение: {old!s} · UUID записи: {rows[position]['row_id'][:12]}…")
                value = st.text_input("Новое значение", value=str(old) if pd.notna(old) else "")
                missing = st.checkbox("Установить пропуск вместо текстового значения")
                add = st.form_submit_button("Добавить в очередь")
            if add:
                if len(queue) >= 500 and (rows[position]["row_id"], col) not in {
                    (x["row_id"], x["column"]) for x in queue
                }:
                    st.error("В одной операции разрешено не более 500 правок.")
                else:
                    entry = {"row_id": rows[position]["row_id"], "column": col,
                             "value": None if missing else value}
                    queue[:] = [x for x in queue if (x["row_id"], x["column"]) !=
                                (entry["row_id"], entry["column"])]
                    queue.append(entry)
                    st.rerun()

    st.subheader("3. Проверить и сохранить")
    if not queue:
        st.info("Очередь пуста. Выберите запись, столбец и новое значение.")
    else:
        try:
            prepared = editor.prepare(project_id, dataset_id, version, queue)
            changes = pd.DataFrame(prepared.changes).rename(columns={
                "row_position": "Позиция (с 0)", "column": "Столбец",
                "old": "Было", "new": "Будет", "row_id": "UUID записи",
            })
            # В интерфейсе основной номер с 1, ядро сохраняет 0-based позиции.
            changes.insert(0, "№ строки", changes["Позиция (с 0)"] + 1)
            st.dataframe(changes.drop(columns=["Позиция (с 0)"]),
                         hide_index=True, use_container_width=True)
            st.caption("Изменения ещё не применены. Сохранение создаст новую версию таблицы.")
            comment = st.text_input("Причина изменений", key=f"edit_comment_{key}",
                                    placeholder="Например: исправление ошибки ввода")
            confirmed = st.checkbox("Проверены исходные и новые значения",
                                    key=f"cell_confirm_{key}")
            b1, b2 = st.columns(2)
            if b1.button("Сохранить новую версию", type="primary", disabled=not confirmed,
                         key=f"cell_commit_{key}", use_container_width=True):
                try:
                    result = editor.apply(project_id, dataset_id, version, queue, comment)
                    st.session_state.pop(key, None)
                    st.session_state[f"cell_success_{dataset_id}"] = (result["version"], result["count"])
                    st.rerun()
                except (ValueError, ConflictError, KeyError, IOError) as exc:
                    st.error(str(exc))
            if b2.button("Очистить очередь", key=f"cell_clear_{key}", use_container_width=True):
                st.session_state.pop(key, None)
                st.rerun()
        except (ValueError, ConflictError, KeyError, TypeError) as exc:
            st.error(f"Предпросмотр недоступен: {exc}")
            if st.button("Очистить очередь", key=f"cell_clear_error_{key}"):
                st.session_state.pop(key, None)
                st.rerun()
    success = st.session_state.pop(f"cell_success_{dataset_id}", None)
    if success:
        st.success(f"Сохранено исправлений: {success[1]}; новая версия: {success[0]}")
    history = editor.history(project_id, dataset_id)
    with st.expander(f"История контролируемых правок · {len(history)} записей"):
        if history:
            st.dataframe(pd.DataFrame([{
                "Версия": x["target_version"], "UUID строки": x["row_id"],
                "Столбец": x["column_name"], "Было": x["old"],
                "Стало": x["new"], "Время": x["created_at"],
            } for x in history]), hide_index=True, use_container_width=True)
