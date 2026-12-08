"""Нечёткое сопоставление и контролируемое объединение двух таблиц.

Все функции обработки чистые: они не меняют исходные DataFrame.
"""
from __future__ import annotations

import hashlib
import io
import re
import unicodedata
from collections import defaultdict

import numpy as np
import pandas as pd
from rapidfuzz import fuzz
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import min_weight_full_bipartite_matching


MODES = {"columns": "Добавить столбцы", "rows": "Добавить строки", "full": "Полное объединение"}
KINDS = {"name": "ФИО (нечётко)", "text": "Текст (нечётко)", "exact": "Точное совпадение", "date": "Дата"}


def normalize_text(value) -> str:
    if pd.isna(value):
        return ""
    text = unicodedata.normalize("NFKC", str(value)).casefold().replace("ё", "е")
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def normalize_field(value, kind: str) -> str:
    if pd.isna(value) or str(value).strip() == "":
        return ""
    if kind == "date":
        try:
            return pd.to_datetime(value, dayfirst=True, errors="raise").strftime("%Y-%m-%d")
        except (ValueError, TypeError, OverflowError):
            return ""
    return normalize_text(value)


def _given_name_similarity(a: str, b: str) -> float:
    """Инициалы учитываем осторожно: совпадение первой буквы ещё не равенство имён."""
    if (len(a) == 1 or len(b) == 1) and a[0] == b[0]:
        return 94.0
    return float(fuzz.ratio(a, b))


def _name_tokens(value: str) -> list[str]:
    """Разворачивает «Иванов ИИ» в «иванов и и».

    После нормализации вариант «Иванов И.И.» уже представлен тремя
    токенами. Двухбуквенный блок разбираем только после фамилии.
    """
    tokens = value.split()
    if (len(tokens) == 2 and len(tokens[1]) == 2
            and tokens[1].isalpha()):
        return [tokens[0], tokens[1][0], tokens[1][1]]
    return tokens


def name_similarity(a: str, b: str) -> float:
    """ФИО: фамилия 60%, имя 30%, отчество 10% (если оно есть у обоих).

    Нельзя объявлять совпадением двух разных пациентов только потому,
    что у них одинаковое имя. Полностью отсутствующее отчество не штрафуется.
    """
    left, right = _name_tokens(a), _name_tokens(b)
    if not left or not right:
        return 0.0
    if len(left) < 2 or len(right) < 2:
        # Одного токена недостаточно для уверенного сопоставления личности.
        return min(float(fuzz.ratio(a, b)), 70.0)

    options = [(right[0], right[1], right[2:])]
    # Некоторые источники записывают «Имя Фамилия», а не «Фамилия Имя».
    options.append((right[1], right[0], right[2:]))
    best = 0.0
    for surname_b, first_b, rest_b in options:
        surname = float(fuzz.ratio(left[0], surname_b))
        first = _given_name_similarity(left[1], first_b)
        # Фамилия и имя должны быть хотя бы умеренно похожими по отдельности.
        if surname < 70 or first < 65:
            continue
        if left[2:] and rest_b:
            patronymic = _given_name_similarity(left[2], rest_b[0])
            score = 0.60 * surname + 0.30 * first + 0.10 * patronymic
            # Совсем разное отчество — повод для ручной проверки.
            if patronymic < 70:
                score = min(score, 80.0)
        else:
            score = 0.65 * surname + 0.35 * first
        best = max(best, score)
    return best


def _score(a: str, b: str, kind: str) -> float:
    if kind in ("exact", "date"):
        return 100.0 if a == b else 0.0
    if kind == "name":
        return name_similarity(a, b)
    return float(fuzz.ratio(a, b))


def _normalized_columns(df: pd.DataFrame, fields: list[dict], side: str) -> list[list[str]]:
    return [[normalize_field(v, f["kind"]) for v in df[f[side]].tolist()] for f in fields]


def score_pair(left_vals, right_vals, fields: list[dict]):
    total, sum_weights, matched = 0.0, 0.0, 0
    for a, b, field in zip(left_vals, right_vals, fields):
        if not a or not b:
            continue
        val = _score(a, b, field["kind"])
        if field["kind"] == "name" and val == 0:
            return None  # одно совпавшее имя не делает двух людей одним пациентом
        if field.get("strict", False) and val != 100:
            return None
        weight = float(field.get("weight", 1))
        total += val * weight
        sum_weights += weight
        matched += 1
    return (total / sum_weights, matched) if sum_weights else None


def find_candidates(left: pd.DataFrame, right: pd.DataFrame, fields: list[dict],
                    cutoff: float = 65, top_n: int = 10, max_comparisons: int = 2_000_000) -> pd.DataFrame:
    """Лучшие кандидаты для каждой строки слева. Нумерация строк с 1; решения не принимаются.

    Большие таблицы требуют хотя бы одного обязательного точного поля для блокировки.
    """
    if not fields:
        raise ValueError("Выберите хотя бы одно поле сопоставления")
    for field in fields:
        if field["left"] not in left or field["right"] not in right or field["kind"] not in KINDS:
            raise ValueError("Недопустимое соответствие столбцов")
    if len({(f["left"], f["right"]) for f in fields}) != len(fields):
        raise ValueError("Одну и ту же пару полей нельзя использовать несколько раз")
    lv, rv = _normalized_columns(left, fields, "left"), _normalized_columns(right, fields, "right")
    strict_indices = [i for i, f in enumerate(fields) if f.get("strict") and f["kind"] in ("exact", "date")]
    right_blocks = None
    if strict_indices:
        right_blocks = defaultdict(list)
        for j in range(len(right)):
            key = tuple(rv[k][j] for k in strict_indices)
            if all(key):
                right_blocks[key].append(j)
        comparisons = sum(len(right_blocks.get(tuple(lv[k][i] for k in strict_indices), []))
                          for i in range(len(left))
                          if all(lv[k][i] for k in strict_indices))
        if comparisons > max_comparisons:
            raise ValueError("Слишком много кандидатов даже после обязательного сравнения. "
                             "Добавьте более точное поле (например, дату рождения или ID), "
                             "чтобы не сравнивать миллионы пар.")
    elif len(left) * len(right) > max_comparisons:
        raise ValueError("Таблицы слишком велики для перебора всех пар. Добавьте обязательное точное поле "
                         "(например, дату рождения) или уменьшите выборки.")

    rows = []
    for i in range(len(left)):
        if right_blocks is not None:
            key = tuple(lv[k][i] for k in strict_indices)
            candidates = right_blocks.get(key, []) if all(key) else []
        else:
            candidates = range(len(right))
        best = []
        values_a = [col[i] for col in lv]
        for j in candidates:
            item = score_pair(values_a, [col[j] for col in rv], fields)
            if item is None or item[0] < cutoff:
                continue
            best.append((round(item[0], 2), item[1], j))
        best.sort(key=lambda tup: (-tup[0], -tup[1], tup[2]))
        for rank, (score, compared, j) in enumerate(best[:top_n], 1):
            rows.append({"Строка 1": i + 1, "Строка 2": j + 1, "Сходство, %": score,
                         "Сравнено полей": compared, "Место": rank})
    return pd.DataFrame(rows, columns=["Строка 1", "Строка 2", "Сходство, %", "Сравнено полей", "Место"])


def suggested_automatic_pairs(candidates: pd.DataFrame, score_threshold=98.0,
                              min_fields: int = 2, min_margin: float = 5.0) -> set[tuple[int, int]]:
    """Лучшие взаимно однозначные пары без конфликтов и близких конкурентов."""
    if candidates.empty:
        return set()
    top = candidates.loc[candidates["Место"].eq(1)]
    right_counts = top["Строка 2"].value_counts()
    proposals = set()
    # Группировка за один проход: на десятках тысяч записей не фильтруем всю
    # таблицу заново для каждого пациента.
    by_left = {key: group.sort_values("Место") for key, group in candidates.groupby("Строка 1", sort=False)}
    for _, row in top.iterrows():
        competitors = by_left[row["Строка 1"]]
        margin = (row["Сходство, %"] - competitors.iloc[1]["Сходство, %"]
                  if len(competitors) > 1 else 100.0)
        if (row["Сходство, %"] >= score_threshold and row["Сравнено полей"] >= min_fields
                and margin >= min_margin and right_counts[row["Строка 2"]] == 1):
            proposals.add((int(row["Строка 1"]), int(row["Строка 2"])))
    return proposals


def globally_optimal_pairs(candidates: pd.DataFrame, left_len: int, right_len: int,
                           score_threshold: float = 95.0, min_fields: int = 2) -> set[tuple[int, int]]:
    """Глобальное 1:1 сопоставление: сначала максимум пар, затем сумма сходства.

    Неподходящие пары не создаются. Каждая строка слева имеет фиктивную
    «без пары» колонку, поэтому решение существует и при неполном покрытии.
    Оптимизация выполняется только среди кандидатов, найденных ранее.
    """
    if left_len == 0 or right_len == 0 or candidates.empty:
        return set()
    eligible = candidates.loc[(candidates["Сходство, %"] >= score_threshold)
                              & (candidates["Сравнено полей"] >= min_fields)]
    if eligible.empty:
        return set()
    left_indices = eligible["Строка 1"].to_numpy(dtype=int) - 1
    right_indices = eligible["Строка 2"].to_numpy(dtype=int) - 1
    if (np.any(left_indices < 0) or np.any(left_indices >= left_len)
            or np.any(right_indices < 0) or np.any(right_indices >= right_len)):
        raise ValueError("Кандидаты содержат номера строк за пределами таблиц")
    dummy_indices = np.arange(left_len)
    rows = np.concatenate([left_indices, dummy_indices])
    cols = np.concatenate([right_indices, right_len + dummy_indices])
    # Стоимость настоящего совпадения 1..2; пропуска — больше возможного
    # изменения суммы стоимостей всех настоящих пар.
    # Значит, прежде всего максимизируем число совпадений, а затем их качество.
    real_costs = 1.0 + (100.0 - eligible["Сходство, %"].to_numpy(dtype=float)) / 100.0
    costs = np.concatenate([real_costs, np.full(left_len, 2.0 * (left_len + 1))])
    graph = coo_matrix((costs, (rows, cols)),
                       shape=(left_len, right_len + left_len)).tocsr()
    matched_left, matched_right = min_weight_full_bipartite_matching(graph)
    return {(int(i) + 1, int(j) + 1) for i, j in zip(matched_left, matched_right)
            if j < right_len}


def resolve_checked_conflicts(candidates: pd.DataFrame, checked: set[tuple[int, int]],
                              left_len: int, right_len: int) -> tuple[set[tuple[int, int]], set[tuple[int, int]]]:
    """Оставляет максимум отмеченных пар без повторного использования строк.

    При равном числе пар предпочитает более высокое сходство. Удалённые
    отметки возвращаются отдельно для обязательного предупреждения в UI.
    """
    if not checked:
        return set(), set()
    selected = candidates.loc[[tuple(map(int, pair)) in checked
                               for pair in zip(candidates["Строка 1"], candidates["Строка 2"])]]
    resolved = globally_optimal_pairs(selected, left_len, right_len,
                                       score_threshold=0, min_fields=0)
    return resolved, checked - resolved


def _name_parts_match(a: str, b: str) -> tuple[bool, str]:
    """Жёсткие правила для автоматического, но не ручного, принятия ФИО."""
    aa, bb = _name_tokens(a), _name_tokens(b)
    if len(aa) < 2 or len(bb) < 2:
        return False, "Неполное ФИО"
    options = [bb, [bb[1], bb[0], *bb[2:]]]
    for name_b in options:
        if aa[0] != name_b[0]:
            continue
        first_a, first_b = aa[1], name_b[1]
        if first_a != first_b and not (first_a[0] == first_b[0] and min(len(first_a), len(first_b)) == 1):
            continue
        if len(aa) >= 3 and len(name_b) >= 3:
            patron_a, patron_b = aa[2], name_b[2]
            if patron_a != patron_b and not (patron_a[0] == patron_b[0]
                                              and min(len(patron_a), len(patron_b)) == 1):
                return False, "Противоречие в отчестве"
        return True, "Фамилия совпадает; имя и отчество совместимы"
    return False, "Фамилия или имя не совпадают достаточно надёжно"


def classify_automatic_matches(left: pd.DataFrame, right: pd.DataFrame,
                               candidates: pd.DataFrame, fields: list[dict],
                               threshold: float = 95.0, margin: float = 5.0
                               ) -> tuple[set[tuple[int, int]], pd.DataFrame]:
    """Консервативная автоматизация без ручных галочек и с причинами отказа.

    Никакой процент не трактуется как вероятность идентичности. Записи с
    противоречиями, конкурирующими кандидатами и одним слабым полем
    остаются неподтверждёнными.
    """
    cols = ["Строка 1", "Строка 2", "Статус", "Причина", "Сходство, %"]
    if candidates.empty:
        return set(), pd.DataFrame([{"Строка 1": i, "Строка 2": None,
                                     "Статус": "Не найдено", "Причина": "Нет кандидатов",
                                     "Сходство, %": None} for i in range(1, len(left) + 1)], columns=cols)
    normalized_left = _normalized_columns(left, fields, "left")
    normalized_right = _normalized_columns(right, fields, "right")
    has_name = any(f["kind"] == "name" for f in fields)
    allowed = []
    rejected = {}
    for _, item in candidates.iterrows():
        i, j = int(item["Строка 1"]), int(item["Строка 2"])
        reason = None
        meaningful_fields = 0
        for k, field in enumerate(fields):
            a, b = normalized_left[k][i - 1], normalized_right[k][j - 1]
            if not a or not b:
                continue
            if field["kind"] == "name":
                compatible, explanation = _name_parts_match(a, b)
                if not compatible:
                    reason = explanation
                    break
            elif field["kind"] in ("exact", "date"):
                if a != b:
                    reason = f"Противоречие: {field['left']} / {field['right']}"
                    break
            elif fuzz.ratio(a, b) < 95:
                reason = f"Неуверенное совпадение текста: {field['left']}"
                break
            meaningful_fields += 1
        # Для одного поля ФИО полное совпадение всех трёх частей допустимо;
        # инициалы или отсутствующее отчество требуют независимого поля.
        if reason is None and meaningful_fields < 2:
            full_name_match = False
            if has_name:
                for k, field in enumerate(fields):
                    if field["kind"] != "name":
                        continue
                    a, b = _name_tokens(normalized_left[k][i - 1]), _name_tokens(normalized_right[k][j - 1])
                    full_name_match = len(a) >= 3 and a == b and all(len(x) > 1 for x in a[:3])
            if not full_name_match:
                reason = "Недостаточно независимых полей для автоматического принятия"
        if reason is None and item["Сходство, %"] < threshold:
            reason = "Сходство ниже порога автоматического принятия"
        if reason:
            rejected[(i, j)] = reason
        else:
            allowed.append(item.to_dict())

    eligible = pd.DataFrame(allowed, columns=candidates.columns)
    assigned = globally_optimal_pairs(eligible, len(left), len(right), 0, 0)
    left_options = {int(key): group for key, group in eligible.groupby("Строка 1")}
    right_options = {int(key): group for key, group in eligible.groupby("Строка 2")}
    lookup = {(int(r["Строка 1"]), int(r["Строка 2"])): float(r["Сходство, %"])
              for _, r in candidates.iterrows()}
    accepted = set()
    for i, j in assigned:
        score = lookup[i, j]
        # Сравниваем с другими строками, а не с таким же числом баллов.
        left_competitors = left_options[i].loc[left_options[i]["Строка 2"] != j]
        right_competitors = right_options[j].loc[right_options[j]["Строка 1"] != i]
        if (not left_competitors.empty and score - left_competitors["Сходство, %"].max() < margin):
            continue
        if (not right_competitors.empty and score - right_competitors["Сходство, %"].max() < margin):
            continue
        accepted.add((i, j))

    chosen = {i: j for i, j in accepted}
    by_left = {int(key): group.sort_values("Место") for key, group in candidates.groupby("Строка 1")}
    detail = []
    for i in range(1, len(left) + 1):
        group = by_left.get(i)
        if i in chosen:
            j = chosen[i]
            detail.append({"Строка 1": i, "Строка 2": j, "Статус": "Автоматически принято",
                           "Причина": "Однозначная пара без противоречий",
                           "Сходство, %": lookup[i, j]})
        elif group is None or group.empty:
            detail.append({"Строка 1": i, "Строка 2": None, "Статус": "Не найдено",
                           "Причина": "Нет кандидатов при заданном пороге поиска", "Сходство, %": None})
        else:
            top = group.iloc[0]
            j = int(top["Строка 2"])
            reason = rejected.get((i, j), "Есть конкурирующие кандидаты или занята подходящая строка")
            has_plausible_name = (not has_name or any(
                (int(r["Строка 1"]), int(r["Строка 2"])) not in rejected or
                "Недостаточно" in rejected.get((int(r["Строка 1"]), int(r["Строка 2"])), "") or
                "порога" in rejected.get((int(r["Строка 1"]), int(r["Строка 2"])), "")
                for _, r in group.iterrows()))
            status = "Неоднозначно" if has_plausible_name else "Не найдено"
            detail.append({"Строка 1": i, "Строка 2": j, "Статус": status,
                           "Причина": reason, "Сходство, %": float(top["Сходство, %"])})
    return accepted, pd.DataFrame(detail, columns=cols)


def unmatched_diagnostics(left: pd.DataFrame, right: pd.DataFrame,
                          candidates: pd.DataFrame, selected: set[tuple[int, int]],
                          threshold: float, min_fields: int,
                          fields: list[dict]) -> pd.DataFrame:
    """Объясняет отсутствие выбранной пары для каждой строки первой таблицы."""
    selected_left = {i for i, _ in selected}
    used_right = {j for _, j in selected}
    grouped = {int(i): group for i, group in candidates.groupby("Строка 1", sort=False)}
    names = [f["left"] for f in fields[:2] if f["left"] in left]
    rows = []
    for i in range(1, len(left) + 1):
        if i in selected_left:
            continue
        group = grouped.get(i)
        best = None if group is None or group.empty else float(group["Сходство, %"].max())
        if group is None or group.empty:
            reason = "Не найдено кандидатов при первичном поиске"
            suggestions = ""
        else:
            suggestions = ", ".join(map(str, group.sort_values("Место")["Строка 2"].astype(int).tolist()))
            valid = group.loc[(group["Сходство, %"] >= threshold)
                              & (group["Сравнено полей"] >= min_fields)]
            if (group["Сравнено полей"] < min_fields).all():
                reason = "Недостаточно сопоставленных полей"
            elif valid.empty:
                reason = "Сходство ниже порога автоматической отметки"
            elif all(int(j) in used_right for j in valid["Строка 2"]):
                reason = "Все подходящие строки второй таблицы уже заняты"
            else:
                reason = "Не выбрано в текущем режиме; проверьте кандидатов"
        record = {"Строка 1": i, "Причина": reason,
                  "Лучшее сходство, %": best, "Кандидаты (строки 2)": suggestions}
        for name in names:
            record[f"Т1: {name}"] = str(left.iloc[i - 1][name])[:100]
        rows.append(record)
    return pd.DataFrame(rows, columns=["Строка 1", "Причина", "Лучшее сходство, %",
                                        "Кандидаты (строки 2)"] + [f"Т1: {name}" for name in names])


def validate_pairs(pairs: list[tuple[int, int]], left_len: int, right_len: int) -> list[tuple[int, int]]:
    clean = [(int(i), int(j)) for i, j in pairs]
    if any(not (1 <= i <= left_len and 1 <= j <= right_len) for i, j in clean):
        raise ValueError("Номер строки выходит за пределы таблицы")
    if len({i for i, _ in clean}) != len(clean) or len({j for _, j in clean}) != len(clean):
        raise ValueError("Одна строка сопоставлена более чем с одной другой строкой. "
                         "Для текущего объединения требуется соответствие 1:1.")
    return clean


def merge_confirmed(left: pd.DataFrame, right: pd.DataFrame, pairs: list[tuple[int, int]],
                    mode: str, fields: list[dict]) -> pd.DataFrame:
    """Три режима, без потерь исходных значений и без изменения входных данных."""
    if mode not in MODES:
        raise ValueError("Неизвестный режим объединения")
    pairs = validate_pairs(pairs, len(left), len(right))
    ldf, rdf = left.reset_index(drop=True).copy(), right.reset_index(drop=True).copy()
    lookup = {i - 1: j - 1 for i, j in pairs}
    used_right = {j for j in lookup.values()}

    if mode == "rows":
        # Выровнять названия столбцов, если пользователь указал их как соответствующие.
        rename = {f["right"]: f["left"] for f in fields
                  if f["right"] != f["left"] and f["left"] not in rdf.columns}
        if len(set(rename.values())) != len(rename):
            raise ValueError("Несколько столбцов второй таблицы сопоставлены одному столбцу первой")
        renamed = rdf.rename(columns=rename)
        extra = renamed.loc[[j for j in range(len(renamed)) if j not in used_right]]
        return pd.concat([ldf, extra], ignore_index=True, sort=False)

    # Совпадающие имена остаются в обоих источниках: значения второй таблицы
    # получают суффикс, чтобы не перезаписать результаты первого исследования.
    right_names = {}
    occupied = set(ldf.columns)
    for name in rdf.columns:
        target = name if name not in occupied else f"{name}__таблица2"
        while target in occupied:
            target += "_2"
        right_names[name] = target
        occupied.add(target)
    rr = rdf.rename(columns=right_names)
    right_indexer = [lookup.get(i) for i in range(len(ldf))]
    aligned = rr.reindex(right_indexer).reset_index(drop=True)
    output = pd.concat([ldf, aligned], axis=1)

    if mode == "full":
        missing_right = [j for j in range(len(rr)) if j not in used_right]
        if missing_right:
            tail = pd.DataFrame(index=range(len(missing_right)), columns=output.columns)
            for c in rr.columns:
                tail[c] = rr.loc[missing_right, c].to_numpy()
            output = pd.concat([output, tail], ignore_index=True)
    return output


def audit_matches(left: pd.DataFrame, right: pd.DataFrame, candidates: pd.DataFrame,
                  approved: list[tuple[int, int]]) -> dict[str, pd.DataFrame]:
    """Воспроизводимый список принятых пар, записей без пары и конфликтов значений."""
    accepted = set(approved)
    matched_left = {i for i, _ in accepted}
    matched_right = {j for _, j in accepted}
    matched = candidates.loc[[tuple(pair) in accepted for pair in zip(candidates["Строка 1"], candidates["Строка 2"])]]
    conflicts = []
    for i, j in approved:
        for c in left.columns.intersection(right.columns):
            a, b = left.iloc[i - 1][c], right.iloc[j - 1][c]
            if pd.notna(a) and pd.notna(b) and normalize_text(a) != normalize_text(b):
                conflicts.append({"Строка 1": i, "Строка 2": j, "Столбец": c,
                                  "Таблица 1": str(a), "Таблица 2": str(b)})
    return {
        "Подтвержденные пары": matched.reset_index(drop=True),
        "Без пары 1": left.iloc[[i for i in range(len(left)) if i + 1 not in matched_left]].reset_index(drop=True),
        "Без пары 2": right.iloc[[j for j in range(len(right)) if j + 1 not in matched_right]].reset_index(drop=True),
        "Конфликты": pd.DataFrame(conflicts, columns=["Строка 1", "Строка 2", "Столбец", "Таблица 1", "Таблица 2"]),
    }


def _render_result(left, right, candidates, fields, mode, commit, audit_extra=None):
    import streamlit as st  # зависимость требуется только для отрисовки UI
    ss = st.session_state
    result = ss.match_result
    audit = audit_matches(left, right, candidates, ss.match_approved)
    if audit_extra is not None:
        audit["Решения алгоритма"] = audit_extra
    st.success(f"Результат: {len(result)} строк, {len(result.columns)} столбцов. "
               f"Подтверждено соответствий: {ss.match_result_pairs}.")
    m1, m2, m3 = st.columns(3)
    m1.metric("Без пары в таблице 1", len(audit["Без пары 1"]))
    m2.metric("Без пары в таблице 2", len(audit["Без пары 2"]))
    m3.metric("Конфликтующих ячеек", len(audit["Конфликты"]))
    if not audit["Конфликты"].empty:
        with st.expander("Конфликты значений (не обязательно ошибки идентификации)"):
            st.dataframe(audit["Конфликты"].head(300), hide_index=True)
    st.dataframe(result.head(200))
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        result.to_excel(writer, index=False, sheet_name="Merged")
        for title, table in audit.items():
            table.to_excel(writer, index=False, sheet_name=title[:31])
    st.download_button("📥 Скачать результат и журнал сопоставления (.xlsx)", data=buf.getvalue(),
                       file_name="merged_data.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.warning("Сопоставление ФИО не доказывает идентичность пациента. Для реальных медицинских данных "
               "используйте независимые идентификаторы, если они доступны, и храните журнал решений.")
    if st.button("✅ Использовать результат в основном анализе", key="match_use_result"):
        commit(result.copy(), f"Объединены две таблицы ({MODES[mode]}, подтверждено пар: {ss.match_result_pairs})")
        ss.pop("match_result", None)
        st.rerun()


def render_matching_tab(left: pd.DataFrame, version: int, data_id: str, read_bytes, commit):
    import streamlit as st  # зависимость требуется только для отрисовки UI
    """Streamlit-вкладка. Изменяет основную таблицу только после явного подтверждения."""
    ss = st.session_state
    st.subheader("Нечёткое объединение двух таблиц")
    st.caption("Первая таблица — текущий датасет приложения. Загрузите вторую таблицу, "
               "выберите поля сопоставления и проверьте предложенные пары. "
               "Все вычисления локальные; исходные файлы не изменяются.")
    uploaded = st.file_uploader("Вторая таблица", type=["xlsx", "xls", "csv", "json"], key="match_second_file")
    if uploaded is None:
        return
    raw = uploaded.getvalue()
    second_id = f"{uploaded.name}:{hashlib.sha256(raw).hexdigest()}"
    if ss.get("match_second_id") != second_id:
        try:
            ss.match_right = read_bytes(uploaded.name, raw)
        except Exception as e:
            st.error(f"Не удалось прочитать вторую таблицу: {e}")
            return
        ss.match_second_id = second_id
        ss.pop("match_result", None)
        ss.pop("match_candidates", None)
    right = ss.match_right
    if left.empty or right.empty:
        st.warning("Для сопоставления в обеих таблицах должны быть строки.")
        return
    st.caption(f"Первая таблица: {len(left)} строк; вторая: {len(right)} строк.")
    mode = st.radio("Способ объединения", list(MODES), format_func=MODES.get,
                    horizontal=True, key="match_merge_mode")
    st.info({"columns": "Все строки первой таблицы сохраняются. Для подтверждённых пар добавляются "
                        "показатели из второй; совпадающие названия столбцов получают суффикс.",
             "rows": "Сначала сохраняются все строки первой таблицы; из второй добавляются "
                     "только строки, не участвующие в подтверждённых парах.",
             "full": "Сохраняются все строки первой таблицы, их подтверждённые пары дополняются "
                     "новыми столбцами; остальные строки второй добавляются отдельно."}[mode])

    st.markdown("**Критерии сопоставления**")
    count = st.number_input("Количество полей сопоставления", min_value=1, max_value=5,
                            value=2 if len(left.columns) > 1 and len(right.columns) > 1 else 1,
                            key="match_fields_count")
    fields = []
    for index in range(int(count)):
        a, b, c, d = st.columns([2, 2, 1.7, 1])
        lcol = a.selectbox(f"Поле {index + 1} — таблица 1", list(left.columns),
                           index=min(index, len(left.columns)-1), key=f"match_left_{index}")
        rcols = list(right.columns)
        rdefault = lcol if lcol in right else rcols[min(index, len(rcols)-1)]
        rcol = b.selectbox("Таблица 2", rcols, index=rcols.index(rdefault), key=f"match_right_{index}")
        default_kind = "name" if any(t in str(lcol).casefold() for t in ("фио", "фамил", "имя")) else "exact"
        if any(t in str(lcol).casefold() for t in ("дата", "рожд", "др")):
            default_kind = "date"
        kind = c.selectbox("Тип сравнения", list(KINDS), format_func=KINDS.get,
                           index=list(KINDS).index(default_kind), key=f"match_kind_{index}")
        weight = d.number_input("Вес", min_value=1, max_value=10, value=3 if index == 0 else 5,
                                key=f"match_weight_{index}")
        strict = st.checkbox(f"Поле {index + 1}: обязательно точное совпадение (при противоречии исключить пару)",
                             value=False, disabled=kind not in ("exact", "date"), key=f"match_strict_{index}")
        fields.append({"left": lcol, "right": rcol, "kind": kind,
                       "weight": weight, "strict": bool(strict and kind in ("exact", "date"))})

    cutoff = st.slider("Минимальная похожесть кандидата, %", 40, 100, 65, key="match_cutoff")
    signature = (data_id, version, second_id, mode, cutoff,
                 tuple((f["left"], f["right"], f["kind"], f["weight"], f["strict"]) for f in fields))
    if st.button("🔎 Найти возможные соответствия", type="primary"):
        try:
            with st.spinner("Сравниваем записи..."):
                ss.match_candidates = find_candidates(left, right, fields, cutoff=cutoff)
            ss.match_signature = signature
            ss.pop("match_result", None)
        except ValueError as e:
            st.error(f"Не удалось выполнить сопоставление: {e}")
            return
    if ss.get("match_signature") != signature:
        if "match_candidates" in ss:
            st.warning("Настройки изменились. Повторите поиск соответствий.")
        return

    candidates = ss.get("match_candidates")
    if candidates is None:
        return
    st.markdown("**Проверка кандидатов**")
    if candidates.empty:
        st.warning("Похожих пар не найдено. Можно снизить порог или изменить поля сопоставления.")
    workflow = st.radio("Режим объединения", ["auto", "manual"], horizontal=True,
                        format_func={"auto": "⚡ Автоматически (без галочек)",
                                     "manual": "Ручная настройка соответствий"}.get,
                        key="match_workflow")
    if workflow == "auto":
        threshold = st.slider("Минимальное сходство для автоматического принятия, %",
                              80, 100, 95, key="match_auto_threshold")
        margin = st.slider("Минимальный отрыв от конкурирующих кандидатов, процентных пунктов",
                           0, 20, 5, key="match_auto_margin")
        accepted, details = classify_automatic_matches(left, right, candidates, fields,
                                                        threshold=threshold, margin=margin)
        counts = details["Статус"].value_counts()
        a, b, c = st.columns(3)
        a.metric("🟢 Автоматически сопоставлены", int(counts.get("Автоматически принято", 0)))
        b.metric("🟡 Неоднозначные", int(counts.get("Неоднозначно", 0)))
        c.metric("🔴 Без кандидата", int(counts.get("Не найдено", 0)))
        st.caption("Автоматически принимаются только пары без противоречий и близких конкурентов. "
                   "Остальные записи сохраняются без пары; ручные галочки не нужны.")
        with st.expander("Поиск пациента и объяснение решения"):
            query = st.text_input("Найти по ФИО или номеру строки", key="match_auto_query")
            display = details
            if query.strip():
                by_number = pd.Series(False, index=details.index)
                if query.strip().isdigit():
                    by_number = details["Строка 1"].eq(int(query.strip()))
                search_fields = [f["left"] for f in fields if f["kind"] == "name"]
                if search_fields:
                    name_values = left.iloc[details["Строка 1"].to_numpy(dtype=int)-1][search_fields[0]].astype(str)
                    by_number = by_number | pd.Series(name_values.str.contains(
                        query.strip(), case=False, regex=False).to_numpy(), index=details.index)
                display = details.loc[by_number]
            st.dataframe(display.head(500), hide_index=True)
            if query.strip() and not display.empty:
                indices = set(display["Строка 1"].astype(int))
                st.dataframe(candidates.loc[candidates["Строка 1"].isin(indices)].head(300), hide_index=True)
        st.download_button("📥 Скачать полный журнал решений (.csv)",
                           details.to_csv(index=False).encode("utf-8-sig"),
                           file_name="automatic_matching_decisions.csv", mime="text/csv")
        auto_signature = (signature, "automatic", threshold, margin, tuple(sorted(accepted)))
        if st.button("🧩 Объединить все уверенные совпадения", type="primary"):
            try:
                ss.match_result = merge_confirmed(left, right, sorted(accepted), mode, fields)
                ss.match_approved = sorted(accepted)
                ss.match_result_signature = auto_signature
                ss.match_result_pairs = len(accepted)
            except ValueError as e:
                st.error(f"Не удалось объединить таблицы: {e}")
        if ss.get("match_result_signature") == auto_signature and "match_result" in ss:
            _render_result(left, right, candidates, fields, mode, commit, details)
        return
    bulk = st.radio("Массовая отметка галочек", ["safe", "best", "global", "none"], horizontal=True,
                    format_func={"safe": "Только уверенные (≥98%, минимум 2 поля)",
                                 "best": "Лучшие уникальные пары по порогу",
                                 "global": "Глобальный подбор 1:1 (максимум пар)",
                                 "none": "Никого не отмечать"}.get,
                    key="match_bulk_mode")
    bulk_threshold = 98
    allow_one_field = False
    if bulk in ("best", "global"):
        bulk_threshold = st.slider("Минимальное сходство для массовой отметки, %", 70, 100, 95,
                                   key="match_bulk_threshold")
        allow_one_field = st.checkbox("Разрешить массовую отметку при сравнении только одного поля (например, ФИО)",
                                      value=False, key="match_bulk_one_field",
                                      help="Одинаковые ФИО могут принадлежать разным людям. "
                                           "Подтверждайте такой выбор только после проверки записей.")
    min_auto_fields = 1 if bulk in ("best", "global") and allow_one_field else 2
    if bulk == "none":
        auto = set()
    elif bulk == "global":
        auto = globally_optimal_pairs(candidates, len(left), len(right),
                                      score_threshold=bulk_threshold, min_fields=min_auto_fields)
        st.warning("Глобальный алгоритм старается сопоставить максимум строк, в том числе выбирая "
                   "второго или третьего кандидата. Это не подтверждает личность пациента: "
                   "проверьте предложенные пары и используйте дополнительные поля, если они есть.")
    else:
        auto = suggested_automatic_pairs(candidates, score_threshold=bulk_threshold,
                                         min_fields=min_auto_fields)
    st.caption(f"Массово предложено отметить {len(auto)} уникальных пар из {len(candidates)} кандидатов. "
               "Это предварительный выбор — объединение выполняется только после отдельного подтверждения.")
    diagnostic = unmatched_diagnostics(left, right, candidates, auto,
                                       bulk_threshold, min_auto_fields, fields)
    st.caption(f"Без предложенной пары в первой таблице: {len(diagnostic)} из {len(left)}; "
               f"во второй: {len(right) - len({j for _, j in auto})} из {len(right)}.")
    with st.expander("🔎 Почему строки остались без пары?"):
        st.dataframe(diagnostic.head(300), hide_index=True)
        st.download_button("📥 Скачать все причины (.csv)",
                           data=diagnostic.to_csv(index=False).encode("utf-8-sig"),
                           file_name="unmatched_diagnostics.csv", mime="text/csv")
    review = candidates.copy()
    review["Подтвердить"] = [tuple(pair) in auto for pair in zip(review["Строка 1"], review["Строка 2"])]
    for index, field in enumerate(fields[:2]):
        review[f"Т1: {field['left']}"] = [str(left.iloc[i-1][field['left']])[:80] for i in review["Строка 1"]]
        review[f"Т2: {field['right']}"] = [str(right.iloc[j-1][field['right']])[:80] for j in review["Строка 2"]]
    st.caption("Показанные галочки — только предварительное предложение. Проверьте пары, "
               "снимите неверные галочки и подтвердите результат отдельной кнопкой.")
    full_review_csv = review.to_csv(index=False).encode("utf-8-sig")
    if len(review) > 3000:
        st.warning("В таблице ручной проверки показаны первые 3000 кандидатов. "
                   "Массовая отметка применяется ко всем найденным парам, включая остальные. "
                   "Для проверки скрытых кандидатов выгрузите полный список или сузьте выборку.")
        review = review.head(3000)
    st.download_button("📥 Скачать полный список кандидатов (.csv)",
                       data=full_review_csv,
                       file_name="matching_candidates.csv", mime="text/csv")
    visible_pairs = {(int(i), int(j)) for i, j in zip(review["Строка 1"], review["Строка 2"])}
    edited = st.data_editor(review, hide_index=True,
                            key=f"match_review_{hash((signature, bulk, bulk_threshold, allow_one_field))}",
                            disabled=[c for c in review.columns if c != "Подтвердить"],
                            column_config={"Подтвердить": st.column_config.CheckboxColumn("Подтвердить")})
    manually_checked = {(int(r["Строка 1"]), int(r["Строка 2"]))
                        for _, r in edited.iterrows() if r["Подтвердить"]}
    checked = (auto - visible_pairs) | manually_checked
    clean_checked, removed_checks = resolve_checked_conflicts(
        candidates, checked, len(left), len(right))
    approved = sorted(clean_checked)
    if removed_checks:
        st.warning(f"Обнаружены пересекающиеся галочки: {len(removed_checks)} пар исключено, "
                   "поскольку одна строка не может относиться сразу к нескольким пациентам. "
                   "Ниже показаны исключённые отметки. Проверьте выбор до объединения.")
        rejected = candidates.loc[[tuple(map(int, pair)) in removed_checks for pair in
                                   zip(candidates["Строка 1"], candidates["Строка 2"])]]
        st.dataframe(rejected, hide_index=True)
    approval_signature = (signature, tuple(sorted(approved)))
    st.caption(f"Отмечено пар: {len(approved)}. Неотмеченные кандидаты не будут объединены.")
    if st.button("🧩 Сформировать предварительное объединение"):
        try:
            ss.match_result = merge_confirmed(left, right, approved, mode, fields)
            ss.match_result_signature = approval_signature
            ss.match_result_pairs = len(approved)
            ss.match_approved = approved
        except ValueError as e:
            st.error(f"Нельзя объединить таблицы: {e}")
            return

    if ss.get("match_result_signature") != approval_signature or "match_result" not in ss:
        return
    diagnostic_final = unmatched_diagnostics(
        left, right, candidates, set(ss.match_approved), bulk_threshold, min_auto_fields, fields)
    _render_result(left, right, candidates, fields, mode, commit, diagnostic_final)
