"""Точный, нормализованный и нечёткий поиск дубликатов с ручной проверкой."""
from __future__ import annotations

from collections import defaultdict

import pandas as pd

from modules.table_matching import name_similarity, normalize_text


MODES = {"exact": "Точный", "normalized": "Нормализованный", "fuzzy": "Нечёткий (ФИО)"}


def _key(value, normalized: bool):
    if pd.isna(value):
        return ("missing",)
    if normalized and isinstance(value, str):
        return ("text", normalize_text(value))
    return ("value", value)


def group_duplicates(df: pd.DataFrame, columns: list[str], normalized: bool = False) -> pd.DataFrame:
    """Один кандидат на удаление для каждой лишней строки; номера с 1."""
    columns = columns or list(df.columns)
    groups = defaultdict(list)
    for position, values in enumerate(df[columns].itertuples(index=False, name=None), start=1):
        key = tuple(_key(v, normalized) for v in values)
        groups[key].append(position)
    rows = []
    for positions in groups.values():
        for duplicate in positions[1:]:
            rows.append({"Оставить строку": positions[0], "Возможный дубликат": duplicate,
                         "Сходство, %": 100.0})
    return pd.DataFrame(rows, columns=["Оставить строку", "Возможный дубликат", "Сходство, %"])


def fuzzy_duplicates(df: pd.DataFrame, name_col: str, exact_cols: list[str], cutoff: float = 85,
                     max_comparisons: int = 800_000) -> pd.DataFrame:
    """Сравнение пар i<j. Дополнительные поля должны совпадать после нормализации."""
    if name_col not in df or any(c not in df for c in exact_cols):
        raise ValueError("Столбец не найден в таблице")
    if name_col in exact_cols:
        raise ValueError("Поле ФИО не нужно выбирать среди дополнительных")
    size = len(df)
    names = [normalize_text(v) for v in df[name_col]]
    normalized = {c: [_key(v, True) for v in df[c]] for c in exact_cols}
    groups = defaultdict(list)
    if exact_cols:
        for i in range(size):
            key = tuple(normalized[c][i] for c in exact_cols)
            # Пропуски в обязательных полях не дают подтверждения идентичности.
            if any(k == ("missing",) for k in key):
                continue
            groups[key].append(i)
    else:
        if size * (size - 1) // 2 > max_comparisons:
            raise ValueError("Слишком много сравнений. Добавьте дополнительные точные поля "
                             "или предварительно отфильтруйте данные.")
        groups[()] = list(range(size))

    comparisons = sum(len(indices) * (len(indices) - 1) // 2 for indices in groups.values())
    if comparisons > max_comparisons:
        raise ValueError("Слишком много пар даже с выбранными дополнительными полями. "
                         "Добавьте более строгий критерий или сократите выборку.")

    rows = []
    for positions in groups.values():
        for a_pos, i in enumerate(positions):
            if not names[i]:
                continue
            for j in positions[a_pos + 1:]:
                if not names[j]:
                    continue
                similarity = name_similarity(names[i], names[j])
                if similarity >= cutoff:
                    rows.append({"Оставить строку": i + 1, "Возможный дубликат": j + 1,
                                 "Сходство, %": round(similarity, 2)})
    return pd.DataFrame(rows, columns=["Оставить строку", "Возможный дубликат", "Сходство, %"])


def removal_positions(approved: list[tuple[int, int]], total: int) -> list[int]:
    """Номера удаляемых строк (0-based); не разрешаем удалять одновременно опорную строку."""
    keep = {int(i) for i, _ in approved}
    remove = {int(j) for _, j in approved}
    if any(not 1 <= n <= total for n in keep | remove):
        raise ValueError("Номер строки вне таблицы")
    if keep & remove:
        raise ValueError("Одна и та же строка отмечена и для сохранения, и для удаления. "
                         "Уберите конфликтующие галочки.")
    return sorted(j - 1 for j in remove)


def render_duplicate_tab(df: pd.DataFrame, version: int, data_id: str, commit, flash, preview_rows=500):
    import streamlit as st  # зависимость требуется только для отрисовки UI
    ss = st.session_state
    st.subheader("Поиск дубликатов")
    mode = st.radio("Способ сравнения", list(MODES), format_func=MODES.get, horizontal=True, key="dup_mode")
    if mode == "exact":
        st.caption("Полностью одинаковые значения в выбранных столбцах.")
    elif mode == "normalized":
        st.caption("Для текста игнорируются регистр, лишние пробелы, часть знаков и различия е/ё. "
                   "Совпадение ФИО ещё не доказывает идентичность пациентов.")
    else:
        st.caption("Поиск похожих ФИО с возможными опечатками. Фамилия и имя сравниваются отдельно; "
                   "дополнительные поля позволяют отсечь случайных однофамильцев.")

    if mode in ("exact", "normalized"):
        cols = st.multiselect("Колонки для поиска (пусто = все)", list(df.columns), key="dup_cols")
        signature = (data_id, version, mode, tuple(cols))
    else:
        guesses = [c for c in df.columns if any(t in str(c).casefold() for t in ("фио", "пациент", "имя", "испытуем"))]
        first = guesses[0] if guesses else df.columns[0]
        name_col = st.selectbox("Столбец ФИО", list(df.columns), index=list(df.columns).index(first), key="dup_name")
        exact_cols = st.multiselect("Дополнительные поля, которые должны совпадать (например, дата рождения, пол)",
                                    [c for c in df.columns if c != name_col], key="dup_extras")
        cutoff = st.slider("Минимальное сходство ФИО, %", 60, 100, 85, key="dup_cutoff")
        signature = (data_id, version, mode, name_col, tuple(exact_cols), cutoff)

    if st.button("🔎 Найти возможные дубликаты", type="primary"):
        try:
            with st.spinner("Проверяем строки..."):
                if mode == "fuzzy":
                    candidates = fuzzy_duplicates(df, name_col, exact_cols, cutoff)
                else:
                    candidates = group_duplicates(df, cols, normalized=(mode == "normalized"))
            ss.dup_candidates = candidates
            ss.dup_signature = signature
        except (ValueError, TypeError) as e:
            st.error(f"Не удалось проверить дубликаты: {e}")
            return
    if ss.get("dup_signature") != signature or "dup_candidates" not in ss:
        if "dup_candidates" in ss:
            st.info("Настройки или данные изменились. Запустите проверку ещё раз.")
        return
    candidates = ss.dup_candidates
    if candidates.empty:
        st.success("Дубликаты по выбранным критериям не найдены.")
        return

    st.warning(f"Обнаружено подозрительных пар: {len(candidates)}. "
               "Проверьте дополнительные сведения, прежде чем удалять строки.")
    review = candidates.copy()
    shown = [name_col] if mode == "fuzzy" else (cols or list(df.columns))[:2]
    if mode == "fuzzy":
        shown += exact_cols[:2]
    for column in dict.fromkeys(shown):
        review[f"Оставить: {column}"] = [str(df.iloc[i-1][column])[:90] for i in review["Оставить строку"]]
        review[f"Дубликат: {column}"] = [str(df.iloc[j-1][column])[:90] for j in review["Возможный дубликат"]]
    if len(review) > 2500:
        st.warning("Показаны первые 2500 пар. Для проверки остальных сузьте критерии.")
        review = review.head(2500)
    review.insert(3, "Удалить дубликат", False)
    edited = st.data_editor(review, hide_index=True, key=f"dup_review_{hash(signature)}",
                            disabled=[c for c in review.columns if c != "Удалить дубликат"],
                            column_config={"Удалить дубликат": st.column_config.CheckboxColumn("Удалить дубликат")})
    approved = [(int(r["Оставить строку"]), int(r["Возможный дубликат"]))
                for _, r in edited.iterrows() if r["Удалить дубликат"]]
    st.caption(f"Выбрано пар для удаления: {len(approved)}. Все галочки изначально сняты.")
    confirmed = st.checkbox("Я проверил выбранные пары и подтверждаю удаление",
                            key=f"dup_confirm_{hash(signature)}")
    if st.button("🗑️ Удалить отмеченные строки", disabled=not (confirmed and approved)):
        try:
            positions = removal_positions(approved, len(df))
        except ValueError as e:
            st.error(e)
            return
        keep_mask = ~pd.Series(range(len(df))).isin(positions)
        result = df.iloc[keep_mask.to_numpy()].reset_index(drop=True)
        commit(result, f"Удалены подтверждённые дубликаты ({MODES[mode]}): {len(positions)} строк")
        flash("success", f"Удалено строк: {len(positions)}. Действие можно отменить.")
        st.rerun()
