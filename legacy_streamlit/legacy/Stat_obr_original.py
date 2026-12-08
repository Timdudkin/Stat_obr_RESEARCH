import hashlib
import io
import json
import os
from datetime import datetime

import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Аудит и Очистка Данных (EDA)", page_icon="📊", layout="wide")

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


def load_store():
    fresh = {"version": 1, "profiles": {}}
    if not os.path.exists(RULES_FILE):
        return fresh
    try:
        with open(RULES_FILE, "r", encoding="utf-8") as f:
            store = json.load(f)
        if not isinstance(store, dict) or not isinstance(store.get("profiles"), dict):
            raise ValueError("неверная структура файла")
        return store
    except (OSError, ValueError) as e:
        # Повреждённый файл НЕ затираем молча: переименовываем в резервную копию
        backup = f"{RULES_FILE}.broken_{datetime.now():%Y%m%d_%H%M%S}"
        try:
            os.replace(RULES_FILE, backup)
            st.warning(f"Файл правил повреждён ({e}). Копия сохранена как `{backup}`, создан новый.")
        except OSError:
            st.warning(f"Файл правил не удалось прочитать ({e}).")
        return fresh


def save_store(store):
    tmp = RULES_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(store, f, ensure_ascii=False, indent=2)
    os.replace(tmp, RULES_FILE)  # атомарная замена: файл не останется «наполовину записанным»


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
                return pd.read_csv(io.BytesIO(raw), sep=None, engine="python", encoding=enc)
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
ss = st.session_state
for _k, _v in {
    "df": None, "raw": None, "file_name": None, "data_id": None,
    "history": [], "log": [], "version": 0, "flash": [], "limits_checked": False,
}.items():
    ss.setdefault(_k, _v)


def log_action(text):
    ss.log.append({"Время": datetime.now().strftime("%H:%M:%S"), "Действие": text})


def commit(new_df, action):
    """Единственная точка изменения данных: пишет историю и журнал."""
    ss.history.append(ss.df)
    ss.history = ss.history[-HISTORY_LIMIT:]
    ss.df = new_df
    ss.version += 1
    log_action(action)


def undo():
    if ss.history:
        ss.df = ss.history.pop()
        ss.version += 1
        log_action("Отмена последнего действия")


def flash(kind, text):
    ss.flash.append((kind, text))


def show_flash():
    for kind, text in ss.flash:
        getattr(st, kind)(text)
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
st.title("📊 Система валидации, аудита и очистки данных")

# =============================================================================
# БОКОВАЯ ПАНЕЛЬ
# =============================================================================
with st.sidebar:
    st.header("1. Загрузка данных")
    uploaded_file = st.file_uploader("Выберите файл (.xlsx, .xls, .csv, .json)", type=["xlsx", "xls", "csv", "json"])

    if uploaded_file is not None:
        raw = uploaded_file.getvalue()
        # Идентификатор файла: имя + размер + отпечаток начала и конца (повторная загрузка
        # файла с тем же именем, но другим содержимым теперь распознаётся)
        data_id = f"{uploaded_file.name}:{len(raw)}:{hashlib.md5(raw[:65536] + raw[-65536:]).hexdigest()}"
        if ss.data_id != data_id:
            try:
                df0 = read_bytes(uploaded_file.name, raw)
            except Exception as e:
                st.error(f"Ошибка при чтении файла: {e}")
            else:
                ss.raw, ss.file_name, ss.data_id = raw, uploaded_file.name, data_id
                ss.df, ss.history, ss.version, ss.limits_checked = df0.copy(), [], 0, False
                ss.log = []
                log_action(f"Загружен файл {uploaded_file.name}: {df0.shape[0]} строк, {df0.shape[1]} колонок")
                st.success("Файл загружен в память!")

    profile_name = None
    if ss.df is not None:
        stem = os.path.splitext(ss.file_name)[0]
        profile_name = st.text_input(
            "Профиль правил", value=stem, key=f"profile_{ss.data_id}",
            help="Правила замен, лимиты и логические проверки хранятся по профилям. "
                 "Укажите одно имя для нескольких файлов, чтобы использовать общие правила.",
        ).strip() or stem

        st.header("2. Действия")
        if st.button("↩️ Отменить последнее действие", disabled=not ss.history):
            undo()
            st.rerun()
        if st.button("🔄 Сбросить всё к исходному файлу"):
            ss.df = read_bytes(ss.file_name, ss.raw)  # из сохранённых байтов
            ss.history, ss.limits_checked = [], False
            ss.version += 1
            log_action("Сброс к исходному файлу")
            st.rerun()
        with st.expander("🧾 Журнал действий"):
            st.dataframe(pd.DataFrame(ss.log), hide_index=True)

# =============================================================================
# РАБОЧАЯ ОБЛАСТЬ
# =============================================================================
if ss.df is None:
    st.info("👈 Загрузите файл с данными в левой боковой панели, чтобы начать работу.")
    st.stop()

df = ss.df
store = load_store()
prof = store["profiles"].setdefault(profile_name, _empty_profile())
for _k, _v in _empty_profile().items():
    prof.setdefault(_k, _v)


def persist():
    save_store(store)


flash_box = st.container()          # всегда на месте
with flash_box:
    show_flash()

st.dataframe(df.head(PREVIEW_ROWS))
st.caption(
    f"Показаны первые {PREVIEW_ROWS} из {len(df)} строк."
    if len(df) > PREVIEW_ROWS else " "
)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Строк", df.shape[0])
c2.metric("Колонок", df.shape[1])
c3.metric("Всего пропусков", int(df.isnull().sum().sum()))
c4.metric("Лишних копий (полные дубликаты)", int(df.duplicated().sum()))

tab_eda, tab_dupl, tab_unique, tab_limits, tab_logic, tab_charts, tab_match, tab_export = st.tabs([
    "📋 Обзор и Пропуски (EDA)", "👯 Поиск дубликатов", "🔤 Уникальные значения",
    "⚖️ Числовые лимиты", "🔗 Логическая согласованность", "📈 Графики и анализ",
    "🔗 Объединение таблиц", "💾 Экспорт данных",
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
        from duplicate_matching import render_duplicate_tab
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
        from charts_tab import render_charts_tab
    except ImportError as e:
        st.error(f"Модуль анализа не загружен: {e}. Установите зависимости: pip install plotly scipy "
                 "и убедитесь, что файлы profiling.py, recommend.py, stats_tests.py, charts_tab.py лежат рядом с этим файлом.")
    else:
        render_charts_tab(df, ss.version, ss.data_id)

# -----------------------------------------------------------------------------
# ВКЛАДКА 7: ОБЪЕДИНЕНИЕ ТАБЛИЦ
# -----------------------------------------------------------------------------
with tab_match:
    try:
        from table_matching import render_matching_tab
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
