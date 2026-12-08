"""Вкладка «Графики и анализ»: роли переменных → рекомендации графиков → подобранный тест → отчёт."""
from __future__ import annotations

import html
import json
import math
from uuid import uuid4
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

from modules import profiling as P
from modules import recommend as R
from modules import stats_tests as S
from modules import group_builder as G
from modules import pathology_analysis as PA
from core.analysis_plans import normalized_plan, run_analysis_plan
from core.identity_manager import IdentityManager, audit_identifiers

ROLE_BY_LABEL = {v: k for k, v in P.ROLE_LABELS.items()}
KIND_RU = {"num": "числовая", "ord": "порядковая", "cat": "категориальная", "time": "дата"}


@st.cache_data(show_spinner="Определяем роли переменных...", max_entries=3)
def cached_profiles(version, data_id, _df):
    return P.classify(_df)


def _set_cols(cols):
    st.session_state["ch_cols"] = list(cols)


def _schedule_preset_load(data_id: str, version: int, preset_id: str, spec: dict) -> None:
    """Вызов в callback: значения виджетов выставим ДО их создания на следующем рендере."""
    st.session_state["pending_workspace_preset"] = (data_id, version, preset_id, spec)


def _restore_preset_state(data_id: str, version: int, df: pd.DataFrame) -> None:
    ss = st.session_state
    pending = ss.pop("pending_workspace_preset", None)
    if not pending:
        return
    target, expected_version, preset_id, raw = pending
    if (target, expected_version) != (data_id, version):
        ss["preset_restore_message"] = "Проект или версия данных изменились. Сценарий не восстановлен."
        return
    try:
        plan = normalized_plan(raw, df)
    except (ValueError, TypeError) as exc:
        ss["preset_restore_message"] = str(exc)
        return
    ss["ch_cols"] = plan["columns"][:]
    k = f"{data_id}_{version}"
    filt = plan["row_filter"]
    modes = {"all": "Все строки", "rows": "По номерам строк", "range": "По условию", "values": "По условию"}
    ss[f"rows_mode_{k}"] = modes[filt["mode"]]
    if filt["mode"] == "rows":
        ss[f"rows_txt_{k}"] = ", ".join(str(x) for x in filt["rows"])
    if filt["mode"] in {"range", "values"}:
        col = filt["column"]
        ss[f"rows_col_{k}"] = col
        if filt["mode"] == "range":
            if pd.api.types.is_integer_dtype(df[col]):
                ss[f"rows_rng_{k}_{col}"] = (int(filt["lower"]), int(filt["upper"]))
            else:
                ss[f"rows_rng_{k}_{col}"] = (filt["lower"], filt["upper"])
        else:
            ss[f"rows_vals_{k}_{col}"] = filt["values"]
    ss[f"role_overrides_{k}"] = plan["roles"]
    ss[f"role_token_{k}"] = preset_id
    ss[f"selected_cols_{k}"] = tuple(plan["columns"])
    ss[f"paired_design_{k}"] = ("Парные измерения (до/после на одних и тех же объектах)" if plan["paired"]
                                 else "Независимые переменные (оценить связь)")
    if plan["chart"]:
        ss[f"chart_choice_{k}"] = plan["chart"]
    else:
        ss.pop(f"chart_choice_{k}", None)
    ss["preset_restore_message"] = "Сценарий восстановлен. Проверьте фильтр, роли и дизайн перед анализом."


def _filter_from_widgets(df: pd.DataFrame, data_id: str, version: int) -> dict:
    """Снимок ровно того фильтра, который использует интерфейс (нумерация с 0)."""
    ss = st.session_state
    k = f"{data_id}_{version}"
    mode = ss.get(f"rows_mode_{k}", "Все строки")
    if mode == "По номерам строк":
        txt = ss.get(f"rows_txt_{k}", "")
        if txt.strip():
            rows, bad = _parse_rows(txt, len(df) - 1)
            if bad or any(x < 0 or x >= len(df) for x in rows):
                raise ValueError("Некорректные номера строк для сохранения сценария")
            return {"mode": "rows", "rows": sorted(rows)}
    elif mode == "По условию":
        col = ss.get(f"rows_col_{k}")
        if col not in df.columns:
            raise ValueError("Некорректная колонка фильтра")
        numeric = pd.api.types.is_numeric_dtype(df[col]) and not pd.api.types.is_bool_dtype(df[col])
        if numeric and df[col].notna().any() and df[col].min() < df[col].max():
            a, b = ss.get(f"rows_rng_{k}_{col}", (df[col].min(), df[col].max()))
            # Полный диапазон в UI означает отсутствие фильтра, включая строки с NaN в колонке условия.
            if (float(a), float(b)) == (float(df[col].min()), float(df[col].max())):
                return {"mode": "all"}
            return {"mode": "range", "column": col, "lower": float(a), "upper": float(b)}
        vals = ss.get(f"rows_vals_{k}_{col}", [])
        if vals:
            return {"mode": "values", "column": col, "values": list(vals)}
    return {"mode": "all"}


def _parse_rows(txt: str, max_label: int):
    """'0-99, 150, 200-250' -> (множество номеров строк, список непонятых фрагментов)."""
    rows, bad = set(), []
    for part in txt.replace(" ", "").replace(";", ",").split(","):
        if not part:
            continue
        try:
            if "-" in part:
                a, b = (int(x) for x in part.split("-", 1))
                if a > b:
                    bad.append(part)
                    continue
                rows.update(range(a, min(b, max_label) + 1))
            else:
                rows.add(int(part))
        except ValueError:
            bad.append(part)
    return rows, bad


def _row_filter_ui(df: pd.DataFrame, data_id: str, version: int):
    """Выбор строк для анализа. Сами данные не меняются. Возвращает (df_view, описание или None)."""
    k = f"{data_id}_{version}"  # после любой очистки фильтр сбрасывается: значения и диапазоны могли измениться
    mask, desc = None, None
    with st.expander("🎯 Какие строки использовать в анализе", expanded=False):
        st.caption("Фильтр действует только на графики, тесты и автопоиск связей. Данные в таблице не меняются, "
                   "в журнал и историю отмены ничего не пишется. Строки с пропуском в колонке условия в выборку не попадают.")
        mode = st.radio("Режим", ["Все строки", "По условию", "По номерам строк"], horizontal=True, key=f"rows_mode_{k}")
        if mode == "По условию":
            col = st.selectbox("Колонка", list(df.columns), key=f"rows_col_{k}")
            s = df[col]
            is_num = pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)
            if is_num and s.notna().any() and s.min() < s.max():
                if pd.api.types.is_integer_dtype(s):
                    lo, hi = int(s.min()), int(s.max())
                else:
                    lo, hi = float(s.min()), float(s.max())
                a, b = st.slider("Диапазон значений (включительно)", lo, hi, (lo, hi), key=f"rows_rng_{k}_{col}")
                if (a, b) != (lo, hi):
                    mask, desc = s.between(a, b), f"{col} от {a} до {b}"
            else:
                options = sorted(s.dropna().astype(str).unique())
                if len(options) > 200:
                    st.info("Слишком много уникальных значений для выбора списком. Выберите другую колонку или задайте номера строк.")
                else:
                    vals = st.multiselect("Оставить значения", options, key=f"rows_vals_{k}_{col}")
                    if vals:
                        mask, desc = s.astype(str).isin(vals), f"{col}: " + ", ".join(vals)
        elif mode == "По номерам строк":
            txt = st.text_input("Номера строк как в таблице выше (нумерация с 0)", placeholder="0-99, 150, 200-250",
                                key=f"rows_txt_{k}")
            if txt.strip():
                rows, bad = _parse_rows(txt, int(df.index.max()) if len(df) else 0)
                if bad:
                    st.warning("Не понял фрагменты: " + ", ".join(bad) + ".")
                mask = pd.Series(df.index.isin(list(rows)), index=df.index)
                desc = f"строки {txt.strip()}"
        df_view = df if mask is None else df[mask]
        st.caption(f"Выбрано строк: {len(df_view)} из {len(df)}.")
    if desc:
        st.info(f"Анализ идёт по подвыборке: {desc} ({len(df_view)} из {len(df)} строк). Укажите это в разделе «Методы».")
    return df_view, desc


def _report_html(items) -> str:
    parts = ["<html><head><meta charset='utf-8'><title>Отчёт</title>",
             "<style>body{font-family:sans-serif;max-width:960px;margin:2em auto;padding:0 1em}"
             "table{border-collapse:collapse}td,th{border:1px solid #bbb;padding:4px 8px}</style></head><body>",
             f"<h1>Отчёт по данным</h1><p>Сформирован {datetime.now():%Y-%m-%d %H:%M}</p>"]
    script_included = False
    for i, it in enumerate(items):
        parts.append(f"<h2>{i + 1}. {html.escape(it['title'])}</h2>")
        if it.get("_source_version") is not None:
            parts.append(f"<p><b>Версия данных:</b> {int(it['_source_version'])}</p>")
        if it.get("subset"):
            parts.append(f"<p><b>Подвыборка:</b> {html.escape(it['subset'])}</p>")
        if it["fig"] is not None:
            parts.append(it["fig"].to_html(full_html=False, include_plotlyjs=not script_included))
            script_included = True
        parts.append(f"<p><b>Метод и результат:</b> {html.escape(it['text'])}</p>")
        if it["table"] is not None:
            parts.append(it["table"].to_html(index=False, border=0))
        if it["posthoc"] is not None:
            parts.append("<p>Попарные сравнения:</p>" + it["posthoc"].to_html(index=False, border=0))
    parts.append("</body></html>")
    return "\n".join(parts)


def _show_result(res: S.TestResult):
    st.markdown(f"#### 🧪 {res.name}")
    for w in res.why:
        st.markdown(f"- {w}")
    m1, m2, m3 = st.columns(3)
    m1.metric("Значимость", S.fp(res.p) if res.p is not None else "—")
    if res.effect is not None:
        m2.metric(f"Размер эффекта ({res.effect_name})", S.fnum(res.effect),
                  help=(f"95% ДИ {S.fci(res.ci)}" if res.ci else None))
        m2.caption(f"{res.effect_label}" + (f" · 95% ДИ {S.fci(res.ci)}" if res.ci else ""))
    m3.metric("Наблюдений (n)", res.n)
    for w in res.warnings:
        st.warning(w)
    if res.table is not None:
        st.dataframe(res.table, hide_index=True)
    if res.posthoc is not None:
        st.markdown("**Попарные сравнения:**")
        st.dataframe(res.posthoc, hide_index=True)
    if res.method_text:
        st.text_area("Описание для раздела «Методы / Результаты» (можно скопировать)", res.method_text, height=110,
                     key=f"mt_{abs(hash(res.method_text))}")
    if res.p is not None and res.p >= S.ALPHA:
        st.caption("Незначимый p не доказывает отсутствие эффекта: при малых n мощность теста низка. Смотрите на размер эффекта и ДИ.")


def _append_report(ss, item: dict) -> None:
    """Записываем результат в SQLite ДО сообщения об успехе и изменения состояния UI."""
    save = ss.get("workspace_report_writer")
    if save is not None:
        record_id = save(item)
        item = {**item, "_report_id": record_id, "_source_version": ss.get("version")}
    ss.report.append(item)


def _load_project_groups(research, project_id, dataset_id):
    return [dict(x["spec"], id=x["id"], _source_version=x["source_version"])
            for x in research.list_groups(project_id, dataset_id)]


def _custom_groups_ui(df, df_view, profiles, ss, data_id, version, subset,
                      research=None, project_id=None, dataset_id=None):
    """Редактор именованных групп и их совместный график; исходный DataFrame не меняется."""
    state_id = (data_id, version)
    if ss.get("custom_group_state_id") != state_id:
        ss.custom_group_state_id = state_id
        ss.custom_groups = (_load_project_groups(research, project_id, dataset_id)
                            if research is not None else [])
        ss.custom_group_counter = len(ss.custom_groups)

    st.markdown("### 🧩 Конструктор произвольных групп")
    st.caption("Группы можно задавать разными столбцами, наборами строк или комбинациями условий И/ИЛИ. "
               "Все группы выводятся на одних осях; исходная таблица остаётся неизменной.")
    numeric = [c for c, p in profiles.items() if p.kind == "num"]
    if len(numeric) < 2:
        st.info("Для конструктора нужны хотя бы два числовых столбца. Проверьте роли переменных выше.")
        return

    options = ["__new__"] + [g["id"] for g in ss.custom_groups]
    by_id = {g["id"]: g for g in ss.custom_groups}
    chosen = st.selectbox("Создать новую группу или изменить существующую", options,
                          format_func=lambda value: "+ Новая группа" if value == "__new__" else by_id[value]["name"],
                          key=f"cg_edit_{data_id}_{version}")
    old = by_id.get(chosen, {})
    editor = f"cg_{data_id}_{version}_{chosen}"
    name = st.text_input("Название группы", value=old.get("name", f"Группа {len(ss.custom_groups) + 1}"),
                         key=f"{editor}_name")
    source = st.radio("Как сформировать группу", list(G.SOURCES),
                      format_func=G.SOURCES.get, index=list(G.SOURCES).index(old.get("source") if old.get("source") in G.SOURCES else "conditions"),
                      horizontal=True, key=f"{editor}_source")
    x0 = old.get("x") if old.get("x") in numeric else numeric[0]
    x = st.selectbox("Ось X для этой группы", numeric, index=numeric.index(x0), key=f"{editor}_x")
    y_options = [c for c in numeric if c != x]
    y0 = old.get("y") if old.get("y") in y_options else y_options[0]
    y = st.selectbox("Ось Y для этой группы", y_options, index=y_options.index(y0), key=f"{editor}_y")
    spec = {"id": chosen, "name": name.strip(), "source": source, "x": x, "y": y}
    if old.get("source") == "ids":
        st.warning("Вы редактируете зафиксированную группу по ID. Нажатие «Сохранить» "
                   "заменит её определение на новую группу по условиям/строкам/колонкам. "
                   "Для перепроверки прежнего состава откройте «Группы по ID».")

    if source == "rows":
        spec["rows"] = st.text_input("Номера строк, начиная с 1", value=old.get("rows", ""),
                                      placeholder="1-50, 75, 90-120", key=f"{editor}_rows")
        st.caption("Номера относятся к полной таблице на версии сохранения. "
                   "Если состав таблицы изменится, группа будет заблокирована до проверки и повторной привязки.")
    elif source == "conditions":
        prev = old.get("conditions", [])
        spec["join"] = st.radio("Объединение условий", ["and", "or"], horizontal=True,
                                format_func=lambda v: "И — все условия" if v == "and" else "ИЛИ — любое условие",
                                index=0 if old.get("join", "and") == "and" else 1, key=f"{editor}_join")
        count = st.number_input("Количество условий", min_value=1, max_value=6,
                                value=max(1, len(prev)), step=1, key=f"{editor}_count")
        conditions = []
        for i in range(int(count)):
            saved = prev[i] if i < len(prev) else {}
            a, b = st.columns([2, 2])
            col_default = saved.get("column") if saved.get("column") in df.columns else df.columns[0]
            column = a.selectbox(f"Условие {i + 1}: столбец", list(df.columns),
                                 index=list(df.columns).index(col_default), key=f"{editor}_c{i}_column")
            op_default = saved.get("operator", "eq")
            operator = b.selectbox("Операция", list(G.OPS), format_func=G.OPS.get,
                                   index=list(G.OPS).index(op_default), key=f"{editor}_c{i}_op")
            condition = {"column": column, "operator": operator}
            if operator == "between":
                lo, hi = st.columns(2)
                condition["lower"] = lo.text_input("Нижняя граница", value=saved.get("lower", ""),
                                                    key=f"{editor}_c{i}_low")
                condition["upper"] = hi.text_input("Верхняя граница", value=saved.get("upper", ""),
                                                    key=f"{editor}_c{i}_high")
            elif operator not in ("missing", "filled"):
                condition["value"] = st.text_input("Значение", value=saved.get("value", ""),
                                                     key=f"{editor}_c{i}_value")
            conditions.append(condition)
        spec["conditions"] = conditions
    else:
        st.caption("Все строки выбранного набора используются для выбранных X и Y. "
                   "Создай ещё одну группу с другим столбцом Y, чтобы сравнить разные показатели.")

    bsave, bdelete = st.columns(2)
    if bsave.button("💾 Сохранить группу", key=f"{editor}_save"):
        try:
            if not spec["name"]:
                raise ValueError("У группы должно быть название")
            if any(g["name"] == spec["name"] and g["id"] != chosen for g in ss.custom_groups):
                raise ValueError("Название уже используется другой группой")
            if old.get("_source_version", version) != version and source == "rows" and not ss.get(f"cg_rebind_confirm_{data_id}_{chosen}_{version}", False):
                raise ValueError("Перед повторной привязкой группы по номерам строк подтвердите корректность номеров")
            if source == "rows":
                rows, bad = G.parse_rows(spec["rows"], len(df))
                if bad or not rows:
                    raise ValueError("Укажите корректные номера существующих строк")
            if source == "conditions":
                G.group_mask(df, spec, len(df))  # проверяем операторы и значения перед сохранением
            if research is not None:
                ident = None if chosen == "__new__" else chosen
                group_id = research.save_group(project_id, dataset_id, spec, version, group_id=ident)
                spec["id"] = group_id
            elif chosen == "__new__":
                spec["id"] = str(uuid4())
            spec["_source_version"] = version
            if chosen == "__new__":
                ss.custom_group_counter += 1
                ss.custom_groups.append(spec)
            else:
                ss.custom_groups = [spec if g["id"] == chosen else g for g in ss.custom_groups]
            st.rerun()
        except ValueError as e:
            st.error(f"Группа не сохранена: {e}")
    if chosen != "__new__" and bdelete.button("🗑️ Удалить группу", key=f"{editor}_delete"):
        if research is not None:
            research.delete_group(project_id, dataset_id, chosen)
        ss.custom_groups = [g for g in ss.custom_groups if g["id"] != chosen]
        st.rerun()

    st.markdown("**Созданные группы**")
    for g in ss.custom_groups:
        stale = g.get("_source_version", version) != version
        st.caption(f"• {g['name']} — {G.SOURCES.get(g['source'], 'Зафиксирована по ID')}, X: {g['x']}, Y: {g['y']}"
                   + (f" — ⚠️ создана для v{g.get('_source_version')}, текущая v{version}" if stale else ""))
        if stale and g.get("source") == "ids":
            st.warning("Зафиксированную по ID группу можно перепривязать только в разделе «Группы по ID».")
            continue
        if stale:
            # Даже условные группы могут изменить состав после очистки. Перепривязка только вручную.
            if g["source"] == "rows":
                approved = st.checkbox("Проверил, что номера строк всё ещё относятся к нужным наблюдениям",
                                       key=f"cg_rebind_confirm_{data_id}_{g['id']}_{version}")
            else:
                approved = True
            if st.button(f"Проверить и привязать к версии {version}", key=f"cg_rebind_{data_id}_{g['id']}_{version}",
                         disabled=not approved):
                try:
                    safe = G.validate_imported_groups([g], df, numeric)[0]
                    safe["id"] = g["id"]
                    if research is not None:
                        research.save_group(project_id, dataset_id, safe, version, group_id=g["id"])
                    ss.pop("custom_group_state_id", None)
                    st.rerun()
                except (ValueError, TypeError) as exc:
                    st.error(f"Нельзя перепривязать группу: {exc}")
    export, import_col = st.columns(2)
    portable_groups = [g for g in ss.custom_groups if g.get("source") != "ids"]
    if len(portable_groups) != len(ss.custom_groups):
        st.caption("Фиксированные группы по ID остаются только внутри проекта: "
                   "не экспортируйте их без ключа проекта и истории исходных данных. "
                   "Сохраняйте резервную копию всей папки projects/.")
    export.download_button(
        "📥 Сохранить обычные группы (.json)",
        data=json.dumps({"version": 1, "groups": portable_groups}, ensure_ascii=False, indent=2).encode("utf-8"),
        file_name="stat_obr_groups.json", mime="application/json", disabled=not portable_groups)
    loaded = import_col.file_uploader("Восстановить группы из JSON", type=["json"],
                                      key=f"cg_import_{data_id}_{version}")
    if loaded is not None and st.button("Заменить группы из JSON", key=f"cg_import_btn_{data_id}_{version}"):
        try:
            raw = loaded.getvalue()
            if len(raw) > 100_000:
                raise ValueError("Файл групп слишком большой")
            obj = json.loads(raw.decode("utf-8"))
            if not isinstance(obj, dict) or obj.get("version") != 1:
                raise ValueError("Неподдерживаемая версия набора групп")
            imported = G.validate_imported_groups(obj.get("groups"), df, numeric)
            if research is not None:
                research.replace_groups(project_id, dataset_id, imported, version)
                ss.custom_groups = _load_project_groups(research, project_id, dataset_id)
            else:
                ss.custom_groups = imported
            ss.custom_group_counter = len(ss.custom_groups)
            st.rerun()
        except (ValueError, UnicodeError, TypeError) as e:
            st.error(f"Группы не загружены: {e}")
    if not ss.custom_groups:
        st.info("Создай хотя бы две группы для сравнения или загрузи сохранённый набор. Можно начать с одной.")
        return
    active_groups = [g for g in ss.custom_groups if g.get("_source_version", version) == version]
    if not active_groups:
        st.warning("Все сохранённые группы относятся к прошлым версиям. Проверьте и перепривяжите нужные группы.")
        return
    selected_ids = st.multiselect("Какие группы показывать", [g["id"] for g in active_groups],
                                  default=[g["id"] for g in active_groups],
                                  format_func=lambda gid: next(g["name"] for g in ss.custom_groups if g["id"] == gid),
                                  key=f"cg_visible_{data_id}_{version}_{len(ss.custom_groups)}")
    selected = [g for g in active_groups if g["id"] in selected_ids]
    if not selected:
        return
    if len(selected) > 12:
        st.warning("На один график можно вывести не более 12 групп. Выберите меньше.")
        return

    align = st.checkbox("Совместить начала кривых", value=False, key=f"cg_align_{data_id}_{version}")
    points = st.checkbox("Показывать отдельные наблюдения", value=True, key=f"cg_points_{data_id}_{version}")
    overlay_view = df_view
    if any(g.get("source") == "ids" for g in selected):
        if research is None:
            st.error("Группы по ID доступны только в сохранённом проекте")
            return
        try:
            from core.group_membership import identity_frame
            from core.identity_manager import IdentityManager, ID_COLUMNS
            full_with_ids, _tier = identity_frame(IdentityManager(research.storage), project_id, dataset_id)
            overlay_view = df_view.copy()
            for column in ID_COLUMNS.values():
                if column in full_with_ids.columns:
                    overlay_view[column] = full_with_ids.loc[overlay_view.index, column]
        except (ValueError, RuntimeError, KeyError, TypeError) as exc:
            st.error(f"Не удалось проверить ID сохранённых групп: {exc}")
            return
    frame, problems = G.build_overlay_frame(overlay_view, selected, profiles, len(df))
    for msg in problems:
        st.warning(msg)
    if frame.empty:
        return
    fig, table, warnings = R.render_group_trends(frame, "Группа", "X", "Y", align_origins=align, show_points=points)
    for msg in warnings:
        st.warning(msg)
    if table.empty:
        return
    st.plotly_chart(fig)
    st.dataframe(table.round(4), hide_index=True)
    st.caption("k — изменение Y на единицу X. У разных групп могут быть разные исходные столбцы Y: "
               "сравнивайте численные наклоны только при одинаковых единицах измерения. "
               "95% ДИ относятся к отдельным регрессиям, а не к их разности. "
               "Повторные измерения и пересечение групп не учитываются статистическим тестом.")
    if st.button("➕ Добавить пользовательские группы в отчёт", key=f"cg_add_{data_id}_{version}"):
        note = ("Сравнены заданные пользователем группы. "
                + ("Начала кривых совмещены. " if align else "")
                + (f"Подвыборка: {subset}." if subset else "Все строки."))
        _append_report(ss, {"title": "Сравнение произвольных групп", "fig": fig, "text": note,
                          "table": table.round(5), "posthoc": None, "subset": subset})
        st.toast("График и коэффициенты добавлены в отчёт")


def _pathology_ui(df: pd.DataFrame, ss, data_id, version, subset):
    st.markdown("### 🩺 Патологии × стабилометрия: массовое сравнение")
    st.caption("Для каждого выбранного вопроса группа «есть признак» (значение > 0 или «да») "
               "сравнивается с группой «нет признака» (0 или «нет»). "
               "Один человек может иметь несколько патологий — поэтому эти сравнения нельзя "
               "считать независимыми группами между собой.")
    df, delta_columns = PA.add_open_closed_deltas(df)
    columns = [c for c in df.columns if c not in delta_columns]
    numeric = [col for col in df.columns if pd.to_numeric(df[col], errors="coerce").notna().sum() >= 8]
    available_deltas = [c for c in delta_columns if c in numeric]
    if delta_columns:
        st.caption(f"Δ закрытые − открытые: {len(available_deltas)} доступных показателей. "
                   "Исходные данные не изменяются.")
    if len(numeric) < 2:
        st.info("Для анализа нужны хотя бы два числовых показателя.")
        return
    keys = ("стабил", "зуб", "ортодонт", "жеват", "брукс", "внчс", "травм", "сотряс",
            "операц", "зрен", "диоптр", "головокруж", "укач", "отит", "меньер", "спорт",
            "стоп", "стельк", "сколиоз", "челюст")
    suggested_pathologies = [c for c in columns if any(k in str(c).casefold() for k in keys)]
    suggested_outcomes = [c for c in numeric if c in delta_columns or any(
        k in str(c).casefold() for k in
        ("мм", "гц", "мвт", "градус", "равновес", "кэ", "s(", "v(", "p(", "fx", "fy"))]
    with st.expander("⚙️ Настроить исследование", expanded=not bool(ss.get("pa_signature"))):
        col_a, col_b = st.columns(2)
        pathologies = col_a.multiselect("Патологические признаки", columns,
                                        default=suggested_pathologies[:8], key=f"pa_flags_{data_id}_{version}")
        outcomes = col_b.multiselect("Стабилометрические показатели", numeric,
                                     default=suggested_outcomes[:4], key=f"pa_outcomes_{data_id}_{version}")
        all_pairs = st.checkbox("Исследовать все уникальные пары выбранных показателей",
                                value=False, key=f"pa_all_pairs_{data_id}_{version}")
        if all_pairs:
            pairs = [(x, y) for idx, x in enumerate(outcomes) for y in outcomes[idx+1:]]
            st.caption("Для каждой пары направление X→Y задаётся порядком выбранных столбцов.")
        else:
            with st.expander("Дополнительно: свои оси X–Y (ANCOVA)"):
                xs = st.multiselect("Оси X", numeric, default=outcomes[:1],
                                    key=f"pa_xs_{data_id}_{version}")
                ys = st.multiselect("Оси Y", numeric, default=outcomes[1:2],
                                    key=f"pa_ys_{data_id}_{version}")
            pairs = [(x, y) for x in xs for y in ys if x != y]
        st.caption("Наличие признака: значение > 0. Пропуски исключаются, другие категории требуют проверки кодировки.")
    audit = PA.audit_encodings(df, pathologies) if pathologies else pd.DataFrame()
    if not audit.empty and (audit["Статус"] != "OK").any():
        st.warning(f"У {int((audit['Статус'] != 'OK').sum())} выбранных признаков есть вопросы к кодировке "
                   "или мало наблюдений. Подробности — в разделе «Качество». ")
    num_tests = len(pathologies) * (len(outcomes) + len(pairs))
    st.caption(f"{len(pathologies)} признаков · {len(outcomes)} показателей · {len(pairs)} пар X–Y · "
               f"{num_tests} сравнений (поправка BH)")
    if num_tests > 4000:
        st.error("Более 4000 проверок за раз. Уменьшите число переменных или разбейте анализ на блоки.")
        return
    if not pathologies or (not outcomes and not pairs):
        st.info("Выберите признаки патологии и хотя бы один показатель или пару X–Y.")
        return
    signature = (data_id, version, subset, tuple(pathologies), tuple(outcomes), tuple(pairs))
    if st.button("🔬 Проанализировать все выбранные сочетания", key="pa_run"):
        with st.spinner("Сравниваем показатели и различия наклонов..."):
            ss.pop("pa_stability_signature", None)
            ss.pa_levels = PA.compare_levels(df, pathologies, outcomes)
            ss.pa_slopes = PA.compare_slopes(df, pathologies, pairs)
            # Единая семья гипотез: поправка охватывает и средние, и наклоны.
            p_all = (ss.pa_levels["p"].tolist() if not ss.pa_levels.empty else []) + (
                ss.pa_slopes["p"].tolist() if not ss.pa_slopes.empty else [])
            q_all = PA.adjust_bh(p_all)
            n_levels = len(ss.pa_levels)
            if n_levels:
                ss.pa_levels["p (BH)"] = q_all[:n_levels]
            if not ss.pa_slopes.empty:
                ss.pa_slopes["p (BH)"] = q_all[n_levels:]
            ss.pa_signature = signature
    if ss.get("pa_signature") != signature:
        return
    levels = ss.pa_levels
    slopes = ss.pa_slopes
    all_results = pd.concat([levels.assign(Тип="Средние") if not levels.empty else pd.DataFrame(),
                             slopes.assign(Тип="Наклоны") if not slopes.empty else pd.DataFrame()],
                            ignore_index=True)
    significant = all_results.loc[all_results["p (BH)"].lt(0.05)] if not all_results.empty else pd.DataFrame()
    m1, m2, m3 = st.columns(3)
    m1.metric("Проверок", len(all_results))
    m2.metric("Значимых после BH", len(significant))
    m3.metric("Без расчёта p", int(all_results["p"].isna().sum()) if not all_results.empty else 0)
    tab_summary, tab_chart, tab_tables, tab_quality = st.tabs(
        ["📌 Итоги", "📈 График", "📋 Все результаты", "🔍 Качество"])
    with tab_summary:
        if significant.empty:
            st.info("После поправки BH значимых результатов не найдено. Это не доказывает отсутствие связей.")
        else:
            st.markdown("**Статистически значимые находки**")
            summary = significant[["Тип", "Патология", "p (BH)"]].copy()
            summary["Связь"] = significant.apply(
                lambda r: str(r.get("Показатель")) if r["Тип"] == "Средние"
                else f"{r['Y']} от {r['X']}", axis=1)
            st.dataframe(summary[["Патология", "Связь", "Тип", "p (BH)"]].round(5),
                         hide_index=True)
        if not levels.empty:
            with st.expander("Тепловая карта различий средних"):
                pivot = levels.pivot(index="Патология", columns="Показатель", values="Разница средних")
                fig = go.Figure(go.Heatmap(z=pivot.to_numpy(), x=list(pivot.columns),
                                            y=list(pivot.index), colorscale="RdBu", zmid=0,
                                            colorbar_title="Разница"))
                fig.update_layout(height=max(350, min(900, 50 + 30 * len(pivot))))
                st.plotly_chart(fig, use_container_width=True)
                st.caption("Показатели имеют разные единицы: интенсивность цветов между столбцами "
                           "не сопоставляйте. Значимость — в p (BH).")
    with tab_chart:
        if slopes.empty:
            st.info("Для графика наклонов выбери хотя бы одну пару X–Y в настройках.")
        else:
            candidates_for_chart = slopes.sort_values("p (BH)", na_position="last").reset_index(drop=True)
            chosen_index = st.selectbox("Выбери сравнение", range(len(candidates_for_chart)),
                                        format_func=lambda i: f"{candidates_for_chart.iloc[i]['Патология'][:48]} · "
                                                              f"{candidates_for_chart.iloc[i]['Y']} от "
                                                              f"{candidates_for_chart.iloc[i]['X']}",
                                        key=f"pa_chart_{data_id}_{version}")
            row = candidates_for_chart.iloc[chosen_index]
            flag = PA.presence(df[row["Патология"]])
            fig = go.Figure()
            for state, label, color in [(False, "Признака нет", "#3268ed"),
                                        (True, "Признак есть", "#ed6b35")]:
                mask = flag.eq(state).fillna(False)
                x = pd.to_numeric(df.loc[mask, row["X"]], errors="coerce")
                y = pd.to_numeric(df.loc[mask, row["Y"]], errors="coerce")
                valid = x.notna() & y.notna()
                x, y = x[valid], y[valid]
                fig.add_trace(go.Scatter(x=x, y=y, mode="markers", name=label,
                                         marker_color=color, opacity=0.5))
                if len(x) >= 3 and x.nunique() >= 2:
                    k, b = np.polyfit(x.to_numpy(), y.to_numpy(), 1)
                    grid = np.linspace(x.min(), x.max(), 50)
                    fig.add_trace(go.Scatter(x=grid, y=k * grid + b, mode="lines",
                                             name=f"{label}: k={k:.4g}", line_color=color))
            fig.update_layout(xaxis_title=row["X"], yaxis_title=row["Y"],
                              margin=dict(l=25, r=25, t=25, b=25))
            st.plotly_chart(fig, use_container_width=True)
            diagnostic = PA.diagnose_slope(df, row["Патология"], row["X"], row["Y"])
            if "Крупных сигналов" not in diagnostic.get("Предупреждение", ""):
                st.warning(diagnostic.get("Предупреждение", ""))
            with st.expander("Проверка устойчивости и влиятельных наблюдений"):
                st.dataframe(pd.DataFrame([diagnostic]).round(4), hide_index=True)
                st.caption("Leave-one-out: проверка изменения наклона после удаления каждой записи. "
                           "Cook D > 4/n — ориентир для изучения точек, не автоматическое удаление.")
    with tab_tables:
        if not levels.empty:
            with st.expander(f"Различия средних ({len(levels)})"):
                st.dataframe(levels.round(5), hide_index=True)
                st.download_button("Скачать сравнения средних (.csv)",
                                   levels.to_csv(index=False).encode("utf-8-sig"),
                                   "pathology_levels.csv", "text/csv")
        if not slopes.empty:
            with st.expander(f"Различия наклонов ({len(slopes)})"):
                st.dataframe(slopes.round(5), hide_index=True)
                st.download_button("Скачать сравнения наклонов (.csv)",
                                   slopes.to_csv(index=False).encode("utf-8-sig"),
                                   "pathology_slopes.csv", "text/csv")
    with tab_quality:
        st.markdown("**Кодировка патологических признаков**")
        st.dataframe(audit, hide_index=True)
        st.caption("Числовые ответы >0 кодируются как наличие признака. Разные положительные коды "
                   "могут обозначать категории, а не количество: проверь их смысл.")
        if not significant.empty:
            st.markdown("**Устойчивость статистически значимых результатов**")
            if st.button("Проверить значимые результаты удалением одной записи", key="pa_sensitivity"):
                results = []
                for _, r in significant.head(100).iterrows():
                    if r["Тип"] == "Средние":
                        diagnostic = PA.diagnose_level(df, r["Патология"], r["Показатель"])
                        relation = str(r["Показатель"])
                    else:
                        diagnostic = PA.diagnose_slope(df, r["Патология"], r["X"], r["Y"])
                        relation = f"{r['Y']} от {r['X']}"
                    results.append({"Патология": r["Патология"], "Связь": relation,
                                    "Тип": r["Тип"], **diagnostic})
                ss.pa_stability = pd.DataFrame(results)
                ss.pa_stability_signature = signature
            if ss.get("pa_stability_signature") == signature:
                st.dataframe(ss.pa_stability.round(4), hide_index=True)
                st.download_button("Скачать диагностику (.csv)",
                                   ss.pa_stability.to_csv(index=False).encode("utf-8-sig"),
                                   "pathology_stability.csv", "text/csv")
        st.caption("Это исследовательский поиск ассоциаций, а не доказательство причин: "
                   "возраст, пол, другие патологии и способ отбора пациентов могут влиять на результат.")
    if st.button("➕ Добавить массовый анализ в отчёт", key="pa_report"):
        note = ("Группы образованы отдельно по каждому признаку (>0 против 0); "
                "различия средних: критерий Уэлча; различия наклонов: ANCOVA с HC3; "
                "многочисленные проверки скорректированы BH. Группы разных признаков пересекаются.")
        if not levels.empty:
            _append_report(ss, {"title": "Патологии: сдвиги стабилометрии", "fig": None,
                              "text": note, "table": levels.round(5), "posthoc": None, "subset": subset})
        if not slopes.empty:
            _append_report(ss, {"title": "Патологии: различия линейных наклонов", "fig": None,
                              "text": note, "table": slopes.round(5), "posthoc": None, "subset": subset})
        _append_report(ss, {"title": "Контроль кодировки патологических признаков", "fig": None,
                          "text": "Положительные числовые значения объединены в одну категорию (>0). "
                                  "Кодировку категориальных признаков следует проверить до интерпретации.",
                          "table": audit, "posthoc": None, "subset": subset})
        if ss.get("pa_stability_signature") == signature:
            _append_report(ss, {"title": "Анализ устойчивости значимых результатов", "fig": None,
                              "text": "Чувствительность эффекта к последовательному исключению одной записи "
                                      "(leave-one-out); это не расчёт статистической мощности.",
                              "table": ss.pa_stability.round(4), "posthoc": None, "subset": subset})
        st.toast("Результаты добавлены в отчёт")


def render_charts_tab(df: pd.DataFrame, version: int, data_id: str,
                      research=None, project_id=None, dataset_id=None):
    ss = st.session_state
    if ss.get("ch_data_id") != data_id:
        ss.ch_data_id = data_id
        ss.report = ([{**item, "_report_id": item["id"], "_source_version": item["source_version"]}
                      for item in research.list_reports(project_id, dataset_id, with_contents=True)]
                     if research is not None else [])
        ss.ch_cols = []
        ss.pop("scan", None)
    _restore_preset_state(data_id, version, df)
    if msg := ss.pop("preset_restore_message", None):
        st.info(msg)
    if research is not None:
        ss.workspace_report_writer = lambda item: research.add_report(project_id, dataset_id, version, item)
    else:
        ss.pop("workspace_report_writer", None)

    st.subheader("Графики и подбор статистического анализа")
    st.caption("Программа определяет роль каждой переменной, предлагает подходящие графики с объяснением, "
               "подбирает тест с проверкой допущений и считает размер эффекта.")
    if research is not None:
        identity_state = IdentityManager(research.storage).get(project_id, dataset_id)
        if identity_state and identity_state["stale"]:
            st.warning("Схема ID исследуемых относится к старой версии данных. Проверьте её в разделе «Идентификаторы».")
        elif identity_state:
            identity_audit = audit_identifiers(df, identity_state["spec"])
            if identity_audit["patients"] < len(df):
                st.warning(f"В таблице {len(df)} строк, но только {identity_audit['patients']} разных ключей пациента. "
                           "Повторные визиты/измерения нельзя автоматически считать независимыми наблюдениями. "
                           "Проверьте дизайн и используйте подходящий метод с учётом кластеризации.")

    # ---------------------------------------------------------------- выбор строк
    df_view, subset = _row_filter_ui(df, data_id, version)
    if df_view.empty:
        st.warning("По этому условию не выбрано ни одной строки.")
        return

    # ---------------------------------------------------------------- роли (по всей таблице, чтобы ручные правки не сбрасывались)
    auto = cached_profiles(version, data_id, df)
    with st.expander("🧬 Роли переменных: проверьте и при необходимости исправьте", expanded=False):
        st.caption("Роль определяется автоматически (не по dtype!). Коды 1/2/3 часто на деле категории, а не числа. "
                   "После очистки данных роли пересчитываются заново.")
        base = pd.DataFrame({
            "Колонка": list(auto),
            "Роль": [P.ROLE_LABELS[p.role] for p in auto.values()],
            "Пропусков": [p.n_missing for p in auto.values()],
            "Уникальных": [p.n_unique for p in auto.values()],
            "Комментарий": [p.note for p in auto.values()],
        })
        k = f"{data_id}_{version}"
        for c, role in ss.get(f"role_overrides_{k}", {}).items():
            if c in auto and role in P.ROLE_LABELS:
                base.loc[base["Колонка"] == c, "Роль"] = P.ROLE_LABELS[role]
        edited = st.data_editor(
            base, hide_index=True, key=f"roles_{data_id}_{version}_{ss.get(f'role_token_{k}', 'original')}",
            disabled=["Колонка", "Пропусков", "Уникальных", "Комментарий"],
            column_config={"Роль": st.column_config.SelectboxColumn("Роль", options=list(ROLE_BY_LABEL), required=True)})
    overrides = {c: ROLE_BY_LABEL[lab] for c, lab in zip(edited["Колонка"], edited["Роль"]) if ROLE_BY_LABEL[lab] != auto[c].role}
    profiles = P.apply_overrides(auto, overrides)

    usable = [c for c, p in profiles.items() if p.kind != "skip"]
    excluded = [f"{c} ({P.ROLE_LABELS[p.role].lower()})" for c, p in profiles.items() if p.kind == "skip"]
    if excluded:
        st.caption("Не участвуют в анализе: " + ", ".join(excluded) + ". Чтобы включить колонку, смените её роль.")
    if not usable:
        st.info("Нет колонок, подходящих для анализа.")
        return

    # ---------------------------------------------------------------- сравнение независимых групп на общих осях
    st.markdown("### 📉 Наложение кривых нескольких групп")
    group_cols = [c for c in usable if profiles[c].kind in ("cat", "ord")]
    numeric_cols = [c for c in usable if profiles[c].kind == "num"]
    if group_cols and len(numeric_cols) >= 2:
        with st.expander("Настроить совместный график", expanded=False):
            st.caption("Требуются: колонка группы, числовая ось X и числовая ось Y. "
                       "Каждая группа показывается своим цветом в общей системе координат.")
            a, b, c = st.columns(3)
            group_col = a.selectbox("Группы", group_cols, key="overlay_group")
            x_col = b.selectbox("Ось X", numeric_cols, key="overlay_x")
            y_options = [name for name in numeric_cols if name != x_col]
            y_col = c.selectbox("Ось Y", y_options, key="overlay_y")
            align = st.checkbox("Совместить начала кривых (сдвиг X и Y)", value=False, key="overlay_align")
            points = st.checkbox("Показывать исходные наблюдения", value=True, key="overlay_points")
            frame_groups = P.build_frame(df_view, profiles, [group_col, x_col, y_col])
            if len(frame_groups) < 3:
                st.warning("Недостаточно полных наблюдений для сравнения групп.")
            else:
                try:
                    fig_groups, trends, warnings = R.render_group_trends(
                        frame_groups, group_col, x_col, y_col, align_origins=align, show_points=points)
                    for w in warnings:
                        st.warning(w)
                    if trends.empty:
                        st.warning("Нет групп с достаточным количеством различных значений X.")
                    else:
                        st.plotly_chart(fig_groups)
                        st.dataframe(trends.round(4), hide_index=True)
                        st.caption("k — изменение Y на единицу X; b — свободный член в исходных координатах. "
                                   "Доверительные интервалы рассчитаны для отдельных линейных моделей. "
                                   "Их перекрытие само по себе не является тестом различия наклонов. "
                                   "Повторные измерения одного объекта здесь не учитываются.")
                        if st.button("➕ Добавить сравнение групп в отчёт", key="overlay_add_report"):
                            note = (f"Группы: {group_col}; X: {x_col}; Y: {y_col}. "
                                    "Для каждой группы построена линейная регрессия. "
                                    + ("Начала кривых совмещены для визуального сравнения. " if align else "")
                                    + (f"Подвыборка: {subset}." if subset else "Все строки."))
                            _append_report(ss, {"title": f"Сравнение трендов: {y_col} от {x_col} по {group_col}",
                                              "fig": fig_groups, "text": note, "table": trends.round(5),
                                              "posthoc": None, "subset": subset})
                            st.toast("Сравнение групп добавлено в отчёт")
                except (TypeError, ValueError) as e:
                    st.error(f"Не удалось сравнить группы: {e}")
    else:
        st.info("Для наложения кривых нужны минимум две числовые переменные и одна "
                "категориальная/порядковая. При необходимости исправьте роли переменных выше.")

    _custom_groups_ui(df, df_view, profiles, ss, data_id, version, subset,
                      research=research, project_id=project_id, dataset_id=dataset_id)

    _pathology_ui(df_view, ss, data_id, version, subset)

    # ---------------------------------------------------------------- автопоиск
    st.markdown("### 🔎 Что интересного в данных")
    scan_key = (data_id, version, tuple(sorted(overrides.items())), subset)
    if st.button("Найти интересные связи между переменными"):
        with st.spinner("Перебираем пары переменных..."):
            ss.scan = S.scan_associations(df_view, profiles, P.prepare_series)
            ss.scan_key = scan_key
    if "scan" in ss:
        if ss.get("scan_key") != scan_key:
            st.info("Данные, роли или выбор строк изменились. Повторите поиск.")
        elif ss.scan.empty:
            st.info("Не найдено пар для сравнения.")
        else:
            sc = ss.scan.head(30).copy()
            sc["Роли"] = [f"{KIND_RU[profiles[a].kind]} × {KIND_RU[profiles[b].kind]}" for a, b in zip(sc["Переменная 1"], sc["Переменная 2"])]
            sc["Рекомендуемый график"] = [R.default_chart_title(tuple(sorted(
                (profiles[a].kind, profiles[b].kind), key=lambda k: P.KIND_ORDER[k]))) for a, b in zip(sc["Переменная 1"], sc["Переменная 2"])]
            sc["Сила"] = sc["Сила"].round(3)
            sc["p"] = sc["p"].round(4)
            sc["p (BH)"] = sc["p (BH)"].round(4)
            st.dataframe(sc[["Переменная 1", "Переменная 2", "Роли", "Мера", "Сила", "p", "p (BH)", "n", "Рекомендуемый график"]],
                         hide_index=True)
            st.caption("Это разведка: перебрано много пар, поэтому p скорректирован (BH, FDR). Найденные связи — гипотезы для проверки, "
                       "а не доказательства.")
            labels = [f"{a} × {b}" for a, b in zip(sc["Переменная 1"], sc["Переменная 2"])]
            pick = st.selectbox("Открыть пару для детального анализа:", labels)
            i = labels.index(pick)
            st.button("Показать выбранную пару", on_click=_set_cols, args=([sc["Переменная 1"].iloc[i], sc["Переменная 2"].iloc[i]],))

    # ---------------------------------------------------------------- ручной выбор
    st.markdown("### 📈 Анализ выбранных переменных")
    ss.ch_cols = [c for c in ss.get("ch_cols", []) if c in usable]
    cols = st.multiselect("Выберите от 1 до 4 колонок:", options=usable, key="ch_cols", max_selections=4,
                          format_func=lambda c: f"{c}  ·  {P.ROLE_LABELS[profiles[c].role].lower()}")
    k = f"{data_id}_{version}"
    if ss.get(f"selected_cols_{k}") != tuple(cols):
        ss.pop(f"chart_choice_{k}", None)
        ss.pop(f"paired_design_{k}", None)
        ss[f"selected_cols_{k}"] = tuple(cols)
    if research is not None:
        with st.expander("💾 Сценарии анализа проекта", expanded=False):
            st.caption("Сохраняются переменные, роли, фильтр строк, парность и выбранный тип графика. "
                       "Воспроизведение допускается только на той же версии исходных данных.")
            presets = research.list_presets(project_id, dataset_id)
            preset_name = st.text_input("Название нового сценария", key=f"preset_name_{data_id}")
            if st.button("Сохранить сценарий", disabled=not cols or not preset_name.strip(), key=f"preset_save_{data_id}"):
                try:
                    k = f"{data_id}_{version}"
                    raw = {"columns": cols, "roles": {c: profiles[c].role for c in cols},
                           "row_filter": _filter_from_widgets(df, data_id, version),
                           "paired": ss.get(f"paired_design_{k}", "").startswith("Парные"),
                           "chart": ss.get(f"chart_choice_{k}")}
                    spec = normalized_plan(raw, df)
                    research.save_preset(project_id, dataset_id, preset_name, spec, version)
                except (TypeError, ValueError) as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
            for entry in presets:
                old = entry["stale"]
                with st.container(border=True):
                    st.write(f"**{entry['name']}** · v{entry['source_version']}" + (" · ⚠️ старая версия" if old else ""))
                    st.caption(", ".join(entry["spec"].get("columns", [])))
                    a, b, c = st.columns(3)
                    a.button("Восстановить", key=f"preset_use_{data_id}_{entry['id']}",
                             disabled=old,
                             on_click=_schedule_preset_load,
                             args=(data_id, version, entry["id"], entry["spec"]))
                    if b.button("Повторить расчёт", key=f"preset_replay_{data_id}_{entry['id']}", disabled=old):
                        try:
                            replay = run_analysis_plan(df, entry["spec"])
                            st.success(f"{replay['result'].name}: n={replay['n']}, {S.fp(replay['result'].p)}")
                            if replay["figure"] is not None:
                                st.plotly_chart(replay["figure"])
                        except (ValueError, TypeError) as exc:
                            st.error(f"Не удалось воспроизвести: {exc}")
                    if c.button("Удалить", key=f"preset_del_{data_id}_{entry['id']}"):
                        research.delete_preset(project_id, dataset_id, entry["id"])
                        st.rerun()
    if not cols:
        st.info("Выберите колонки (или откройте пару из списка выше), и программа предложит графики и тест.")
    else:
        kinds = {c: profiles[c].kind for c in cols}
        cols_c = P.canonical_order(cols, kinds)
        frame = P.build_frame(df_view, profiles, cols_c)
        st.caption(f"Использовано строк: {len(frame)} из {len(df_view)} выбранных (всего в таблице {len(df)}); "
                   "строки с пропусками в выбранных колонках исключены.")
        for c in cols_c:
            if kinds[c] == "ord" and profiles[c].auto_role == "ordinal" and not pd.api.types.is_numeric_dtype(df[c]) \
                    and not pd.to_numeric(df[c].dropna().astype(str).str.replace(",", "."), errors="coerce").notna().all():
                st.warning(f"«{c}»: порядок уровней текстовой порядковой переменной неизвестен, использован алфавитный.")
        if len(frame) < 3:
            st.warning("После удаления пропусков осталось меньше 3 строк.")
            return

        paired = False
        if len(cols_c) == 2 and all(kinds[c] == "num" for c in cols_c):
            paired = st.radio("Что это за переменные?", ["Независимые переменные (оценить связь)", "Парные измерения (до/после на одних и тех же объектах)"],
                              horizontal=True, key=f"paired_design_{data_id}_{version}").startswith("Парные")
            if paired:
                st.caption("Парный дизайн: для графика остаётся рассеяние, а тест сравнивает разности.")

        ctx, recs = R.recommend(frame, cols_c, kinds, profiles)
        fig = None
        if not recs:
            st.info("Для такого сочетания переменных автоматических рекомендаций графиков нет. Уменьшите число колонок или смените роли.")
        else:
            titles = [r.title for r in recs]
            k = f"{data_id}_{version}"
            chart_keys = [r.chart for r in recs]
            selected_chart = ss.get(f"chart_choice_{k}")
            if selected_chart not in chart_keys:
                ss[f"chart_choice_{k}"] = chart_keys[0]
            choice_key = st.radio("Рекомендуемые графики (первый — лучший):", chart_keys,
                                  format_func=lambda key: next(r.title for r in recs if r.chart == key),
                                  horizontal=len(recs) <= 3, key=f"chart_choice_{k}")
            rec = next(r for r in recs if r.chart == choice_key)
            st.info(f"**Почему этот график:** {rec.reason}")
            for w in rec.warnings:
                st.warning(w)
            try:
                fig = R.render(rec.chart, frame, cols_c, kinds, ctx)
                st.plotly_chart(fig)
            except Exception as e:  # noqa: BLE001
                st.error(f"Не удалось построить график: {e}")

        try:
            res = S.run_test(frame, cols_c, kinds, paired=paired)
        except Exception as e:  # noqa: BLE001
            st.error(f"Не удалось выполнить тест: {e}")
            return
        _show_result(res)
        st.caption("Предполагается, что наблюдения независимы (одна строка = один объект), если не выбран парный дизайн.")

        if st.button("➕ Добавить график и результат в отчёт"):
            try:
                plan_for_report = normalized_plan({"columns": cols, "roles": {c: profiles[c].role for c in cols},
                    "row_filter": _filter_from_widgets(df, data_id, version), "paired": paired,
                    "chart": rec.chart if recs and fig is not None else None}, df)
                _append_report(ss, {"title": f"{', '.join(cols_c)}: {res.name}", "fig": fig,
                    "text": (res.method_text or res.name) + (f" Анализ выполнен на подвыборке: {subset}." if subset else ""),
                    "table": res.table, "posthoc": res.posthoc, "subset": subset,
                    "analysis_spec": plan_for_report,
                    "result_summary": {"method": res.name, "n": int(res.n),
                        "p": float(res.p) if res.p is not None and np.isfinite(res.p) else None,
                        "effect": float(res.effect) if res.effect is not None and np.isfinite(res.effect) else None,
                        "effect_name": res.effect_name}})
            except (ValueError, TypeError) as exc:
                st.error(f"Невозможно сохранить параметры анализа: {exc}")
            else:
                st.toast("Результат и параметры анализа сохранены")

    # ---------------------------------------------------------------- отчёт
    if ss.get("report"):
        st.markdown("### 🧾 Отчёт")
        for i, it in enumerate(ss.report, 1):
            old = it.get("_source_version", version) != version
            st.markdown(f"{i}. {it['title']}" + (f" ⚠️ (из v{it['_source_version']})" if old else ""))
        historic = any(it.get("_source_version", version) != version for it in ss.report)
        if historic:
            st.warning("Часть результатов рассчитана для предыдущих версий таблицы. "
                       "Скачивание объединённого отчёта требует подтверждения.")
        agree = st.checkbox("Включить результаты старых версий в отчёт", value=False,
                            key=f"report_historic_ok_{data_id}_{version}") if historic else True
        c1, c2 = st.columns(2)
        c1.download_button("📥 Скачать отчёт (.html)", data=_report_html(ss.report).encode("utf-8"),
                           file_name="report.html", mime="text/html", disabled=not agree)
        if c2.button("🗑️ Очистить отчёт"):
            if research is not None:
                research.clear_reports(project_id, dataset_id)
            ss.report = []
            st.rerun()
