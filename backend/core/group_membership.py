"""Снимки групп по проверенным ID, независимые от позиций строк.

Зафиксированная группа — снимок участников, а не динамическая формула.
Не создаём суррогатные ID из номера строки или ФИО автоматически.
"""
from __future__ import annotations

import pandas as pd

from core.identity_manager import ID_COLUMNS, IdentityManager
from core.project_storage import ConflictError
from modules.group_builder import group_mask

MAX_MEMBERS = 2000  # ограничения хранения spec JSON и отзывчивости интерфейса


def identity_frame(identities: IdentityManager, project_id: str, dataset_id: str) -> tuple[pd.DataFrame, str]:
    saved = identities.get(project_id, dataset_id)
    if not saved or saved["stale"]:
        raise ConflictError("Для этой версии таблицы сначала сохраните/проверьте схему ID в разделе «Идентификаторы»")
    df = identities.export_with_ids(project_id, dataset_id)
    # Важно выбирать только уникальный ключ на уровне *строки*, а не пациента.
    for tier in ("measurement", "visit", "patient"):
        col = ID_COLUMNS[tier]
        if col in df and df[col].notna().all() and df[col].is_unique:
            return df, tier
    raise ValueError("Для фиксации состава нужен уникальный ключ каждого наблюдения; "
                     "настройте ключ визита/измерения. Ключ пациента повторяется.")


def freeze_group(identities: IdentityManager, project_id: str, dataset_id: str, spec: dict) -> dict:
    """Преобразует существующую группу в неизменяемый список ID на текущей версии."""
    if spec.get("source") not in ("rows", "conditions", "columns"):
        raise ValueError("Зафиксировать можно только исходную группу по строкам, условиям или колонкам")
    df, tier = identity_frame(identities, project_id, dataset_id)
    selected = df.loc[group_mask(df, spec, len(df))]
    if selected.empty:
        raise ValueError("Нельзя зафиксировать пустую группу")
    if len(selected) > MAX_MEMBERS:
        raise ValueError(f"Слишком большая группа (максимум {MAX_MEMBERS} объектов). Разделите выборку")
    col = ID_COLUMNS[tier]
    members = sorted(selected[col].tolist())
    return {"name": spec["name"], "source": "ids", "x": spec["x"], "y": spec["y"],
            "id_tier": tier, "member_ids": members, "original_source": spec["source"]}


def verify_fixed_group(identities: IdentityManager, project_id: str, dataset_id: str, spec: dict) -> dict:
    """Обоснование ручного переподтверждения после смены версии данных."""
    df, tier = identity_frame(identities, project_id, dataset_id)
    expected = spec.get("id_tier")
    if expected != tier:
        # В новой версии может быть детальнее ключ — ID у уровней намеренно разные.
        raise ValueError("Уровень уникального идентификатора изменился. Восстановите прежнюю схему")
    col = ID_COLUMNS[tier]
    members = spec.get("member_ids")
    if not isinstance(members, list) or not members or len(members) != len(set(members)) or any(not isinstance(i, str) for i in members):
        raise ValueError("Некорректный список ID группы")
    present = set(df[col])
    missing = set(members) - present
    return {"members": len(members), "found": len(members) - len(missing),
            "missing": len(missing), "ready": not missing,
            "source_rows": len(df)}
