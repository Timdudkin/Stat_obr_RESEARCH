import hashlib
import io
import json
import os
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st

# st.set_page_config вызывается только один раз из app.py.
from modules.duplicate_matching import render_duplicate_tab
from modules.table_matching import render_matching_tab
from modules.charts_tab import render_charts_tab
from core.operation_manager import OperationManager
from core.csv_reader import read_csv_preserve_leading_zeros

# =============================================================================
# КОНСТАНТЫ
# =============================================================================
RULES_FILE = "stat_obr_rules.json"   # один JSON-файл, правила разложены по профилям
PREVIEW_ROWS = 500                   # сколько строк показывать в таблицах
HISTORY_LIMIT = 10                   # глубина отмены
LOW_CARD_LIMIT = 25                  # порог «мало уникальных значений»
COND_LABELS = {
    "empty_or_zero": "Пустой (NaN) или 0",
    "empty": "Строго пустой (NaN)",
    "filled": "Заполненной (не NaN)",
}


# =============================================================================
# ХРАНИЛИЩЕ ПРАВИЛ (JSON, профили, атомарная запись)
# Значения хранятся как введённый текст ("1", "NaN", "abc"), а тип подбирается
# при применении по типу колонки. Поэтому NaN и 1 vs 1.0 больше не ломаются.
# =============================================================================
def _empty_profile():
    return {"replacements": [], "limits": {}, "logic": []}


def load_store(rules_file=None):
    rules_file = str(rules_file or RULES_FILE)
    fresh = {"version": 1, "profiles": {}}
    if not os.path.exists(rules_file):
        return fresh
    try:
        with open(rules_file, "r", encoding="utf-8") as f:
            store = json.load(f)
        if not isinstance(store, dict) or not isinstance(store.get("profiles"), dict):
            raise ValueError("неверная структура файла")
        return store
    except (OSError, ValueError) as e:
        # Повреждённый файл НЕ затираем молча: переименовываем в резервную копию
        backup = f"{rules_file}.broken_{datetime.now():%Y%m%d_%H%M%S}"
        try:
            os.replace(rules_file, backup)
            st.warning(f"Файл правил повреждён ({e}). Копия сохранена как `{backup}`, создан новый.")
        except OSError:
            st.warning(f"Файл правил не удалось прочитать ({e}).")
        return fresh


def save_store(store, rules_file=None):
    rules_file = str(rules_file or RULES_FILE)
    tmp = rules_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(store, f, ensure_ascii=False, indent=2)
    os.replace(tmp, rules_file)  # атомарная замена: файл не останется «наполовину записанным»


# =============================================================================
# ЧТЕНИЕ ФАЙЛОВ
# =============================================================================
def read_bytes(name, raw):
    ext = os.path.splitext(name)[1].lower()
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(io.BytesIO(raw))  # для .xls нужен пакет xlrd
    if ext == ".csv":
        last_err = None
        for enc in ("utf-8-sig", "cp1251"):  # cp1251 — типичный CSV из русского Excel
            try:
                # sep=None: разделитель (',' или ';') определяется автоматически
                return read_csv_preserve_leading_zeros(raw, enc)
            except UnicodeDecodeError as e:
                last_err = e
        raise last_err
    if ext == ".json":
        return pd.read_json(io.BytesIO(raw))
    raise ValueError(f"Неподдерживаемый формат файла: {ext}")


# =============================================================================
# ТИПОБЕЗОПАСНЫЕ ПОМОЩНИКИ
# =============================================================================
def _num(text):
    try:
        return float(str(text).strip().replace(",", "."))
    except ValueError:
        return None


def _plain_int(s):
    return isinstance(s.dtype, np.dtype) and s.dtype.kind in "iu"


def to_num(s):
    """Приводит колонку к числам (запятая как десятичный разделитель допускается)."""
    txt = s.astype(str).str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(txt, errors="coerce")


def is_empty(s):
    """NaN или пустая строка."""
    if s.dtype == object or pd.api.types.is_string_dtype(s):
        return s.isna() | (s.astype(str).str.strip() == "")
    return s.isna()


def is_zero(s):
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        res = s == 0
    else:
        res = to_num(s) == 0
    return res.fillna(False).astype(bool)


def value_mask(s, text):
    """Маска строк, где значение равно введённому тексту.
    Число 0, 0.0 и строка "0" считаются одним значением. "NaN" означает пустое значение."""
    t = str(text).strip()
    if t.upper() == "NAN":
        return is_empty(s)
    n = _num(t)
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        mask = (s == n) if n is not None else pd.Series(False, index=s.index)
    else:
        mask = s.astype(str).str.strip() == t
        if n is not None:
            mask = mask | (to_num(s) == n)
        mask = mask & s.notna()
    return mask.fillna(False).astype(bool)


def apply_replacement(df, col, old_text, new_text):
    """Заменяет значения в колонке col (df изменяется на месте).
    Новое значение приводится к типу колонки. Возвращает (сколько заменено, примечание)."""
    s = df[col]
    mask = value_mask(s, old_text)
    n = int(mask.sum())
    if n == 0:
        return 0, None
    note = None
    if str(new_text).strip().upper() == "NAN":
        new = np.nan
        if _plain_int(s):
            df[col] = s.astype("float64")
        elif pd.api.types.is_bool_dtype(s):
            df[col] = s.astype(object)
    elif pd.api.types.is_bool_dtype(s):
        df[col] = s.astype(object)
        new = new_text
        note = f"Колонка '{col}' была логической и стала текстовой."
    elif pd.api.types.is_numeric_dtype(s):
        num = _num(new_text)
        if num is None:
            df[col] = s.astype(object)
            new = new_text
            note = f"'{new_text}' не число, колонка '{col}' стала текстовой."
        elif s.dtype.kind in "iu":
            if num.is_integer():
                new = int(num)
            else:
                df[col] = s.astype("float64" if _plain_int(s) else "Float64")
                new = num
        else:
            new = num
    else:
        new = new_text
    df.loc[mask, col] = new
    return n, note


def safe_nunique(s):
    try:
        return s.nunique(dropna=False)
    except TypeError:  # колонки со списками/словарями (например, из JSON)
        return s.astype(str).nunique(dropna=False)


def logic_bad_rows(df, rule):
    m = value_mask(df[rule["col1"]], rule["val"])
    c2 = df[rule["col2"]]
    if rule["cond"] == "empty_or_zero":
        bad = m & ~is_empty(c2) & ~is_zero(c2)
    elif rule["cond"] == "empty":
        bad = m & ~is_empty(c2)
    else:
        bad = m & is_empty(c2)
    return df[bad]


def limit_mask(df, col, low, high):
    return (df[col] < low) | (df[col] > high)


def outliers_to_nan(df, limits):
    """limits: {col: (low, high)}. Возвращает (новый df, число заменённых значений)."""
    new = df.copy()
    total = 0
    for col, (low, high) in limits.items():
        if low > high:
            continue
        mask = limit_mask(new, col, low, high)
        k = int(mask.sum())
        if k:
            if _plain_int(new[col]):
                new[col] = new[col].astype("float64")
            new.loc[mask, col] = np.nan
            total += k
    return new, total


# =============================================================================
# СОСТОЯНИЕ, ИСТОРИЯ, ОТМЕНА
# =============================================================================
def render_workbench(storage, project_id: str, dataset_id: str, research=None):
    """Вкладки прежней программы на выбранной версии набора данных.

    Все вызовы старых алгоритмов сохранены; вместо ss.df-only изменения пишем
    через OperationManager в постоянное хранилище.
    """
    ss = st.session_state
    # Streamlit session_state теперь только кеш активного UI, не основное хранилище.
    for _k, _v in {
        "df": None, "raw": None, "file_name": None, "data_id": None,
        "history": [], "log": [], "version": 0, "flash": [], "limits_checked": False,
    }.items():
        ss.setdefault(_k, _v)

    ds = storage.get_dataset(project_id, dataset_id)
    active_id = f"{project_id}:{dataset_id}"
    if ss.get("workspace_active_dataset") != active_id or ss.version != ds["current_version"]:
        # Повторное открытие не пересчитывает ничего молча: загружается снимок.
        ss.df = storage.load_dataset(project_id, dataset_id)
        ss.raw = storage.load_source_bytes(project_id, dataset_id)
        ss.file_name, ss.data_id = ds["name"], active_id
        ss.version = ds["current_version"]
        ss.history, ss.log, ss.limits_checked = [], [], False
        ss.workspace_active_dataset = active_id
        ss.pop("custom_group_state_id", None)  # определения вновь читаем из SQLite
        ss.pop("ch_data_id", None)  # отчёт и настройки вновь читаем из SQLite

    operations = OperationManager(storage)

    def log_action(description):
        ss.log.append({"Время": datetime.now().strftime("%H:%M:%S"), "Действие": description})

    def commit(new_df, action):
        """Единый commit теперь атомарно фиксирует версию на диске."""
        old_version = ss.version
        new_version = operations.apply(project_id, dataset_id, new_df, action, old_version)
        ss.history.append(old_version)
        ss.history = ss.history[-HISTORY_LIMIT:]
        # UI использует ровно тот снимок, который фактически записан на диск.
        # Например, после удаления строк индексы в рабочем DataFrame могут быть разрежены.
        ss.df = storage.load_dataset(project_id, dataset_id, new_version)
        ss.version = new_version
        ss.limits_checked = False
        log_action(action)

    def undo():
        """Восстановление создаёт новую версию, чтобы история оставалась полной."""
        if ss.history:
            old_version = ss.history[-1]
            latest = operations.restore(project_id, dataset_id, old_version, ss.version)
            ss.history.pop()
            ss.df = storage.load_dataset(project_id, dataset_id, latest)
            ss.version = latest
            log_action(f"Восстановлена версия {old_version}")

    def flash(kind, message):
        ss.flash.append((kind, message))

    def show_flash():
        for kind, message in ss.flash:
            getattr(st, kind)(message)
        ss.flash = []


    # Кэш завязан на счётчик версий данных, а не на хэширование всего DataFrame
    @st.cache_data(show_spinner=False, max_entries=4)
    def cached_missing(version, data_id, _df):
        ms = _df.isnull().sum()
        return pd.DataFrame({
            "Колонка": ms.index,
            "Пропусков (шт.)": ms.values,
            "Доля (%)": np.round(ms.values / max(len(_df), 1) * 100, 2),
        })


    @st.cache_data(show_spinner=False, max_entries=4)
    def cached_describe(version, data_id, _df):
        return _df.describe()


    @st.cache_data(show_spinner=False, max_entries=4)
    def cached_dtypes(version, data_id, _df):
        rows = []
        for c in _df.columns:
            s = _df[c]
            nn = s.dropna()
            share = None
            if s.dtype == object and len(nn):
                share = round(float(to_num(nn).notna().mean() * 100), 1)
            rows.append({
                "Колонка": c, "Тип": str(s.dtype), "Заполнено": int(s.notna().sum()),
                "Уникальных": int(safe_nunique(s)), "Похоже на число, %": share,
            })
        return pd.DataFrame(rows)


    @st.cache_data(show_spinner="Готовим Excel...", max_entries=2)
    def cached_excel(version, data_id, _df):
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            _df.to_excel(w, index=False, sheet_name="Cleaned_Data")
        return buf.getvalue()


    @st.cache_data(show_spinner=False, max_entries=2)
    def cached_csv(version, data_id, _df):
        return _df.to_csv(index=False).encode("utf-8-sig")


    # ===== UI =====
    st.markdown("<div class='so-eyebrow'>Данные / обработка</div>", unsafe_allow_html=True)
    st.title("Рабочий стол")
    st.caption(f"Активная таблица: {ss.file_name} · версия {ss.version}")

    with st.sidebar:
        with st.expander("Правила и история рабочего стола", expanded=False):
            stem = os.path.splitext(ss.file_name)[0]
            profile_name = st.text_input(
                "Профиль правил", value=stem, key=f"profile_{ss.data_id}",
                help="Правила сохраняются отдельно для каждого проекта.",
            ).strip() or stem
            if st.button("↩️ Отменить последнее изменение", disabled=not ss.history):
                undo()
                st.rerun()
            if st.button("🔄 Вернуться к исходной версии"):
                previous = ss.version
                new_version = operations.restore(project_id, dataset_id, 1, ss.version)
                ss.history.append(previous)
                ss.history = ss.history[-HISTORY_LIMIT:]
                ss.df = storage.load_dataset(project_id, dataset_id, new_version)
                ss.version = new_version
                ss.limits_checked = False
                log_action("Восстановлена исходная версия")
                st.rerun()
            with st.expander("🧾 Журнал действий этой сессии"):
                st.dataframe(pd.DataFrame(ss.log), hide_index=True)

    # =============================================================================
    # РАБОЧАЯ ОБЛАСТЬ
    # =============================================================================
    if ss.df is None:
        st.info("👈 Загрузите файл с данными в левой боковой панели, чтобы начать работу.")
        st.stop()

    df = ss.df
    if df is not None and len(df.columns) == 0:
        st.warning("В таблице нет столбцов. Загрузите другую таблицу.")
        return
    store = load_store(storage.project_rules_path(project_id))
    prof = store["profiles"].setdefault(profile_name, _empty_profile())
    for _k, _v in _empty_profile().items():
        prof.setdefault(_k, _v)


    def persist():
        save_store(store, storage.project_rules_path(project_id))


    flash_box = st.container()          # всегда на месте
    with flash_box:
        show_flash()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Строк", df.shape[0])
    c2.metric("Столбцов", df.shape[1])
    c3.metric("Пропусков", int(df.isnull().sum().sum()))
    c4.metric("Дубликатов", int(df.duplicated().sum()))
    st.markdown("### Предпросмотр таблицы")
    st.dataframe(df.head(PREVIEW_ROWS), hide_index=True, use_container_width=True, height=280)
    if len(df) > PREVIEW_ROWS:
        st.caption(f"Показаны первые {PREVIEW_ROWS} из {len(df)} строк. Все расчёты используют полный набор.")
    st.markdown("### Инструменты обработки и анализа")
    tab_eda, tab_dupl, tab_unique, tab_limits, tab_logic, tab_charts, tab_match, tab_export = st.tabs([
        "Обзор", "Дубликаты", "Категории", "Диапазоны", "Логические правила",
        "Графики и статистика", "Объединение", "Экспорт",
    ], key="main_tabs", on_change="rerun")

    # -----------------------------------------------------------------------------
    # ВКЛАДКА 1: EDA
    # -----------------------------------------------------------------------------
    with tab_eda:
        st.subheader("Предварительный анализ данных (EDA)")
        left, right = st.columns(2)
        with left:
            st.markdown("**Пропуски по столбцам:**")
            st.dataframe(cached_missing(ss.version, ss.data_id, df), hide_index=True)
        with right:
            st.markdown("**Описательная статистика (`df.describe()`):**")
            st.dataframe(cached_describe(ss.version, ss.data_id, df))

        rows_with_nulls = df[df.isnull().any(axis=1)]
        if not rows_with_nulls.empty:
            with st.expander(f"Строки с пропусками ({len(rows_with_nulls)} шт.)"):
                st.dataframe(rows_with_nulls.head(PREVIEW_ROWS))

        st.markdown("**Типы данных:**")
        dtype_df = cached_dtypes(ss.version, ss.data_id, df)
        st.dataframe(dtype_df, hide_index=True)

        maybe_num = dtype_df[(dtype_df["Тип"] == "object") & (dtype_df["Похоже на число, %"].fillna(0) > 0)]["Колонка"].tolist()
        if maybe_num:
            st.caption("Текстовые колонки, в которых есть числа (возможно, числа сохранены как текст):")
            cc1, cc2 = st.columns([2, 1])
            conv_col = cc1.selectbox("Колонка для преобразования в число:", maybe_num)
            cc2.write("")
            cc2.write("")
            if cc2.button("Преобразовать в число"):
                s = df[conv_col]
                converted = to_num(s)
                lost = int((converted.isna() & s.notna() & (s.astype(str).str.strip() != "")).sum())
                new = df.copy()
                new[conv_col] = converted
                commit(new, f"Колонка '{conv_col}' преобразована в число (не распознано и стало NaN: {lost})")
                flash("success" if lost == 0 else "warning",
                      f"Колонка '{conv_col}' преобразована. Значений, не распознанных как число (стали NaN): {lost}.")
                st.rerun()

    # -----------------------------------------------------------------------------
    # ВКЛАДКА 2: ДУБЛИКАТЫ
    # -----------------------------------------------------------------------------
    with tab_dupl:
        try:
            from modules.duplicate_matching import render_duplicate_tab
        except ImportError as e:
            st.error(f"Модуль поиска дубликатов не загружен: {e}. Убедитесь, что "
                     "duplicate_matching.py и table_matching.py находятся рядом с приложением, "
                     "а пакет rapidfuzz установлен.")
        else:
            render_duplicate_tab(df, ss.version, ss.data_id, commit, flash, PREVIEW_ROWS)

    # -----------------------------------------------------------------------------
    # ВКЛАДКА 3: УНИКАЛЬНЫЕ ЗНАЧЕНИЯ И ЗАМЕНЫ
    # -----------------------------------------------------------------------------
    with tab_unique:
        st.subheader("Аудит и унификация значений")
        st.caption(f"Профиль правил: **{profile_name}**. Значение `NaN` означает пустую ячейку.")

        reps = prof["replacements"]
        if reps:
            with st.expander(f"📂 Сохранённые правила замен ({len(reps)})", expanded=True):
                for i, r in enumerate(reps):
                    t_col, d_col = st.columns([6, 1])
                    missing = "" if r["col"] in df.columns else "  ⚠️ нет такой колонки в текущих данных"
                    t_col.markdown(f"`{r['col']}`: `{r['old']}` → `{r['new']}`{missing}")
                    if d_col.button("Удалить", key=f"del_rep_{i}"):
                        reps.pop(i)
                        persist()
                        st.rerun()
                if st.button("⚡ Применить все сохранённые правила"):
                    new, total, notes, skipped = df.copy(), 0, [], []
                    for r in reps:
                        if r["col"] in new.columns:
                            n, note = apply_replacement(new, r["col"], r["old"], r["new"])
                            total += n
                            if note:
                                notes.append(note)
                        else:
                            skipped.append(r["col"])
                    commit(new, f"Применены правила профиля '{profile_name}': заменено значений {total}")
                    flash("success", f"Правила применены, заменено значений: {total}.")
                    for note in notes:
                        flash("warning", note)
                    if skipped:
                        flash("warning", "Пропущены правила для отсутствующих колонок: " + ", ".join(sorted(set(skipped))))
                    st.rerun()

        st.markdown("---")
        st.markdown("**Новое правило замены:**")
        low_card_cols = [c for c in df.columns if safe_nunique(df[c]) <= LOW_CARD_LIMIT]
        if low_card_cols:
            target_col = st.selectbox("Колонка для осмотра:", options=low_card_cols)
            s = df[target_col]
            try:
                vc = s.value_counts(dropna=False)
            except TypeError:
                vc = s.astype(str).value_counts(dropna=False)
            vc_df = pd.DataFrame({
                "Значение": [str(v) for v in vc.index],
                "Тип": [type(v).__name__ for v in vc.index],
                "Кол-во": vc.values,
            })
            st.dataframe(vc_df, hide_index=True)

            c_old, c_new, c_btn = st.columns([2, 2, 1])
            old_input = c_old.text_input("Что заменить (точное значение):", key="old_val_input")
            new_input = c_new.text_input("На что заменить (NaN = пропуск):", key="new_val_input")
            c_btn.write("")
            c_btn.write("")
            if c_btn.button("Применить и сохранить"):
                if old_input.strip() == "":
                    st.error("Укажите, что заменить.")
                else:
                    new = df.copy()
                    n, note = apply_replacement(new, target_col, old_input, new_input)
                    if n == 0:
                        st.warning(f"Значение '{old_input}' в колонке '{target_col}' не найдено. Правило не сохранено.")
                    else:
                        commit(new, f"Замена в '{target_col}': '{old_input}' → '{new_input}' ({n} шт.)")
                        rule = {"col": target_col, "old": old_input.strip(), "new": new_input.strip()}
                        if rule not in reps:
                            reps.append(rule)
                            persist()
                        flash("success", f"Заменено значений: {n}. Правило сохранено в профиль.")
                        if note:
                            flash("warning", note)
                        st.rerun()
        else:
            st.info(f"Нет колонок с количеством уникальных значений <= {LOW_CARD_LIMIT}.")

    # -----------------------------------------------------------------------------
    # ВКЛАДКА 4: ЧИСЛОВЫЕ ЛИМИТЫ
    # -----------------------------------------------------------------------------
    with tab_limits:
        st.subheader("Настройка и проверка числовых диапазонов")
        numeric_cols = list(df.select_dtypes(include=["number"]).columns)
        saved_limits = prof["limits"]

        if not numeric_cols:
            st.info("В таблице нет числовых колонок.")
        else:
            st.markdown("Отметьте колонки, для которых задаётся лимит. Колонки без отметки не проверяются "
                        "(иначе по умолчанию границы равны фактическому разбросу и проверка проходит сама собой).")
            current_limits = {}
            for col in numeric_cols:
                cmin, cmax = df[col].min(), df[col].max()
                cmin = 0.0 if pd.isna(cmin) else float(cmin)
                cmax = 1.0 if pd.isna(cmax) else float(cmax)
                saved = saved_limits.get(col)
                k = f"{col}_{ss.data_id}"

                c_on, c_name, c_low, c_high = st.columns([1, 2, 1, 1])
                enabled = c_on.checkbox("Проверять", value=saved is not None, key=f"lim_on_{k}")
                with c_name:
                    st.write(f"**{col}**")
                    st.caption(f"Фактический разброс: [{cmin:g} ; {cmax:g}]")
                low = c_low.number_input("Мин.", value=float(saved["low"]) if saved else cmin,
                                         key=f"lim_low_{k}", disabled=not enabled, format="%g")
                high = c_high.number_input("Макс.", value=float(saved["high"]) if saved else cmax,
                                           key=f"lim_high_{k}", disabled=not enabled, format="%g")
                if enabled:
                    current_limits[col] = (low, high)

            b1, b2 = st.columns(2)
            save_flag = b1.checkbox("Сохранять лимиты в профиль при проверке", value=True)
            if b2.button("🔍 Проверить данные по лимитам", type="primary"):
                ss.limits_checked = True
                if save_flag:
                    prof["limits"] = {c: {"low": lo, "high": hi} for c, (lo, hi) in current_limits.items()}
                    persist()
                    st.toast("Лимиты сохранены в профиль.")

            # Результаты показываются, пока ss.limits_checked == True. Кнопки исправления
            # больше не вложены в другую кнопку, поэтому срабатывают корректно.
            if ss.limits_checked:
                if not current_limits:
                    st.info("Не выбрано ни одной колонки для проверки.")
                bad_cols = {}
                for col, (low, high) in current_limits.items():
                    if low > high:
                        st.error(f"Ошибка в '{col}': нижняя граница ({low:g}) больше верхней ({high:g}).")
                        continue
                    mask = limit_mask(df, col, low, high)
                    if mask.any():
                        bad_cols[col] = (low, high)
                        st.warning(f"Колонка '{col}': {int(mask.sum())} значений за пределами [{low:g}; {high:g}]")
                        st.dataframe(df[mask].head(PREVIEW_ROWS))
                        if st.button(f"Заменить выбросы в '{col}' на NaN", key=f"fix_out_{col}"):
                            new, cnt = outliers_to_nan(df, {col: (low, high)})
                            commit(new, f"Выбросы в '{col}' заменены на NaN: {cnt} шт.")
                            flash("success", f"Выбросы в '{col}' заменены на NaN ({cnt} шт.).")
                            st.rerun()
                    else:
                        st.success(f"Колонка '{col}': все значения в норме [{low:g}; {high:g}].")
                if len(bad_cols) > 1 and st.button("Заменить выбросы во ВСЕХ колонках на NaN"):
                    new, cnt = outliers_to_nan(df, bad_cols)
                    commit(new, f"Выбросы заменены на NaN в колонках {', '.join(bad_cols)}: {cnt} шт.")
                    flash("success", f"Заменено значений: {cnt}.")
                    st.rerun()

    # -----------------------------------------------------------------------------
    # ВКЛАДКА 5: ЛОГИЧЕСКАЯ СОГЛАСОВАННОСТЬ
    # -----------------------------------------------------------------------------
    with tab_logic:
        st.subheader("Конструктор правил логической согласованности")
        st.markdown("Например: если `Статус == 0`, то `Состав` должен быть пустым или 0. "
                    "Значения 0, 0.0 и текст `0` считаются одинаковыми; `NaN` означает пустую ячейку.")
        logic_rules = prof["logic"]

        cols_list = list(df.columns)
        l1, l2, l3, l4 = st.columns(4)
        l_col1 = l1.selectbox("Если колонка:", options=cols_list, key="l_col1")
        l_val = l2.text_input("Равна значению:", value="0", key="l_val")
        l_col2 = l3.selectbox("То колонка:", options=cols_list, index=min(1, len(cols_list) - 1), key="l_col2")
        l_cond = l4.selectbox("Должна быть:", options=list(COND_LABELS), format_func=COND_LABELS.get, key="l_cond")

        if st.button("➕ Добавить правило"):
            new_rule = {"col1": l_col1, "val": l_val.strip(), "col2": l_col2, "cond": l_cond}
            if l_col1 == l_col2:
                st.error("Колонки должны быть разными.")
            elif new_rule in logic_rules:
                st.warning("Такое правило уже есть.")
            else:
                logic_rules.append(new_rule)
                persist()
                st.rerun()

        if logic_rules:
            st.markdown("---")
            st.markdown(f"**Активные правила (профиль «{profile_name}»):**")
            for idx, r in enumerate(logic_rules):
                col_text, col_del = st.columns([5, 1])
                with col_text:
                    title = f"Если `{r['col1']} == {r['val']}` → `{r['col2']}` {COND_LABELS.get(r['cond'], r['cond'])}"
                    if r["col1"] not in df.columns or r["col2"] not in df.columns:
                        st.warning(f"⚠️ Правило {idx + 1} пропущено: в данных нет нужной колонки. {title}")
                    else:
                        bad = logic_bad_rows(df, r)
                        if bad.empty:
                            st.success(f"✅ Правило {idx + 1}: {title} — **нарушений нет**.")
                        else:
                            st.error(f"⚠️ Правило {idx + 1}: {title} — **нарушений: {len(bad)}**.")
                            st.dataframe(bad[[r["col1"], r["col2"]]].head(PREVIEW_ROWS))
                with col_del:
                    if st.button("Удалить", key=f"del_logic_{idx}"):
                        logic_rules.pop(idx)
                        persist()
                        st.rerun()

    # -----------------------------------------------------------------------------
    # ВКЛАДКА 6: ГРАФИКИ И СТАТИСТИЧЕСКИЙ АНАЛИЗ (модули profiling / recommend / stats_tests)
    # -----------------------------------------------------------------------------
    with tab_charts:
        try:
            from modules.charts_tab import render_charts_tab
        except ImportError as e:
            st.error(f"Модуль анализа не загружен: {e}. Установите зависимости: pip install plotly scipy "
                     "и убедитесь, что файлы profiling.py, recommend.py, stats_tests.py, charts_tab.py лежат рядом с этим файлом.")
        else:
            render_charts_tab(df, ss.version, ss.data_id, research=research, project_id=project_id, dataset_id=dataset_id)

    # -----------------------------------------------------------------------------
    # ВКЛАДКА 7: ОБЪЕДИНЕНИЕ ТАБЛИЦ
    # -----------------------------------------------------------------------------
    with tab_match:
        try:
            from modules.table_matching import render_matching_tab
        except ImportError as e:
            st.error(f"Модуль сопоставления не загружен: {e}. "
                     "Установите RapidFuzz (pip install rapidfuzz) и поместите table_matching.py рядом с приложением.")
        else:
            render_matching_tab(df, ss.version, ss.data_id, read_bytes, commit)

    # -----------------------------------------------------------------------------
    # ВКЛАДКА 8: ЭКСПОРТ
    # -----------------------------------------------------------------------------
    with tab_export:
        st.subheader("Скачать очищенный датасет")
        base = os.path.splitext(ss.file_name)[0]
        e1, e2 = st.columns(2)
        e1.download_button(
            "📥 Скачать Excel (.xlsx)", data=cached_excel(ss.version, ss.data_id, df),
            file_name=f"cleaned_{base}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        e2.download_button(
            "📥 Скачать CSV (.csv)", data=cached_csv(ss.version, ss.data_id, df),
            file_name=f"cleaned_{base}.csv", mime="text/csv")

        st.markdown("**Воспроизводимость:** журнал действий и правила профиля.")
        g1, g2 = st.columns(2)
        g1.download_button(
            "🧾 Журнал действий (.json)",
            data=json.dumps(ss.log, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name=f"log_{base}.json", mime="application/json")
        g2.download_button(
            "📜 Правила профиля (.json)",
            data=json.dumps(prof, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name=f"rules_{profile_name}.json", mime="application/json")
