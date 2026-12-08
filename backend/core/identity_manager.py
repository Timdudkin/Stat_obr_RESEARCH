"""Явное сопоставление сущностей пациента / визита / измерения.

Не пытается определить, что два ФИО означают одного человека. Пользователь
выбирает достоверные ключи; повторяемые HMAC-ID создаются лишь для полных
составных ключей. Никаких модификаций исходного DataFrame.
"""
from __future__ import annotations

from datetime import date, datetime
from hashlib import sha256
import hmac
import json
import os
import unicodedata

import pandas as pd

from .project_storage import ConflictError, ProjectStorage, _now, _uuid

ID_COLUMNS = {"patient": "__stobr_patient_id", "visit": "__stobr_visit_id", "measurement": "__stobr_measurement_id"}
MAX_KEY_PARTS = 5


def validate_spec(df: pd.DataFrame, spec: dict) -> dict:
    """Проверить названия ключей. Не утверждает тождество лиц."""
    if not isinstance(spec, dict):
        raise TypeError("Схема идентификаторов должна быть объектом")
    result = {}
    seen = set()
    for tier in ("patient", "visit", "measurement"):
        cols = spec.get(tier, [])
        if not isinstance(cols, list) or len(cols) > MAX_KEY_PARTS or any(not isinstance(x, str) for x in cols):
            raise ValueError(f"Некорректный список столбцов уровня {tier}")
        if len(cols) != len(set(cols)) or any(x not in df.columns for x in cols):
            raise ValueError(f"Столбцы уровня {tier} отсутствуют или повторяются")
        if seen.intersection(cols):
            raise ValueError("Один столбец не должен выступать ключом разных уровней")
        seen.update(cols)
        result[tier] = list(cols)
    if not result["patient"]:
        raise ValueError("Нужен как минимум один проверенный ключ пациента")
    if result["measurement"] and not result["visit"]:
        raise ValueError("Для измерений сначала задайте ключ визита")
    if any(c in df.columns for c in ID_COLUMNS.values()):
        raise ValueError("Таблица содержит зарезервированное имя служебного идентификатора")
    return result


def _part(value) -> str | None:
    try:
        missing = pd.isna(value)
    except (TypeError, ValueError):
        raise ValueError("Неподдерживаемый тип значения ключа") from None
    if not isinstance(missing, (bool, int)):
        raise ValueError("Ключ должен содержать одно скалярное значение")
    if missing:
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, str):
        x = unicodedata.normalize("NFC", value).strip()
        return x if x else None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if float(value).is_integer():
            return str(int(value))
        return str(value)
    return str(value)


def _rows(df: pd.DataFrame, columns: list[str]) -> list[tuple[str, ...] | None]:
    if not columns:
        return [None] * len(df)
    result = []
    for row in df[columns].itertuples(index=False, name=None):
        values = tuple(_part(v) for v in row)
        result.append(None if any(x is None for x in values) else values)
    return result


def audit_identifiers(df: pd.DataFrame, spec: dict) -> dict:
    """Результаты в разрезе уровней. Повторение пациента или визита нормально."""
    plan = validate_spec(df, spec)
    patients = _rows(df, plan["patient"])
    visits = _rows(df, plan["visit"])
    measures = _rows(df, plan["measurement"])
    p_keys = patients
    v_keys = [(p, v) if p is not None and v is not None else None for p, v in zip(patients, visits)] if plan["visit"] else []
    m_keys = [(v, m) if v is not None and m is not None else None for v, m in zip(v_keys, measures)] if plan["measurement"] else []
    def counts(keys):
        return len({k for k in keys if k is not None}), sum(k is None for k in keys)
    p_unique, p_missing = counts(p_keys)
    v_unique, v_missing = counts(v_keys) if v_keys else (0, 0)
    m_unique, m_missing = counts(m_keys) if m_keys else (0, 0)
    duplicate_measurements = (len(m_keys) - m_missing - m_unique) if m_keys else 0
    return {
        "rows": len(df), "patients": p_unique, "visits": v_unique,
        "measurements": m_unique, "missing_patient": p_missing,
        "missing_visit": v_missing, "missing_measurement": m_missing,
        "duplicate_measurements": duplicate_measurements,
        "valid": p_missing == 0 and (not v_keys or v_missing == 0)
                 and (not m_keys or m_missing == 0 and duplicate_measurements == 0),
        "warnings": ([f"Пациент: пропущены ключи в {p_missing} строках"] if p_missing else [])
        + ([f"Визит: неполный ключ в {v_missing} строках"] if v_missing else [])
        + ([f"Измерение: неполный ключ в {m_missing} строках"] if m_missing else [])
        + ([f"Измерение: {duplicate_measurements} повторных составных ключей"] if duplicate_measurements else []),
    }


class IdentityManager:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage
        with self.storage._conn() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS identity_schemas (
                dataset_id TEXT PRIMARY KEY, source_version INTEGER NOT NULL,
                schema_json TEXT NOT NULL, updated_at TEXT NOT NULL,
                FOREIGN KEY(dataset_id) REFERENCES datasets(id))""")

    def get(self, project_id: str, dataset_id: str) -> dict | None:
        current = self.storage.get_dataset(project_id, dataset_id)["current_version"]
        with self.storage._conn() as db:
            row = db.execute("SELECT * FROM identity_schemas WHERE dataset_id=?", (_uuid(dataset_id),)).fetchone()
        return ({"source_version": row["source_version"], "spec": json.loads(row["schema_json"]),
                 "stale": row["source_version"] != current} if row else None)

    def save(self, project_id: str, dataset_id: str, spec: dict, expected_version: int) -> dict:
        current = self.storage.get_dataset(project_id, dataset_id)["current_version"]
        if current != expected_version:
            raise ConflictError("Версия таблицы изменилась; проверьте ключи заново")
        df = self.storage.load_dataset(project_id, dataset_id, expected_version)
        plan = validate_spec(df, spec)
        audit = audit_identifiers(df, plan)
        if not audit["valid"]:
            raise ValueError("Исправьте неполные и повторяющиеся ключи перед сохранением: " + "; ".join(audit["warnings"]))
        # Генерация секрета — после проверки, но до коммита. При сбое не меняем существующие ключи.
        self._get_secret(project_id, create=True)
        with self.storage._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute("SELECT current_version FROM datasets WHERE project_id=? AND id=?",
                             (_uuid(project_id), _uuid(dataset_id))).fetchone()
            if cur is None or cur[0] != expected_version:
                raise ConflictError("Версия таблицы изменилась; проверьте ключи заново")
            db.execute("INSERT INTO identity_schemas VALUES (?,?,?,?) ON CONFLICT(dataset_id) DO UPDATE SET "
                       "source_version=excluded.source_version, schema_json=excluded.schema_json, updated_at=excluded.updated_at",
                       (_uuid(dataset_id), expected_version, json.dumps(plan, ensure_ascii=False), _now()))
        return audit

    def _get_secret(self, project_id: str, create: bool = False) -> bytes:
        self.storage.get_project(project_id)
        path = self.storage._project_dir(project_id) / ".identity_key"
        if create and not path.exists():
            # Нельзя тихо переиздать секрет: существующие псевдо-ID станут другими.
            with self.storage._conn() as db:
                existing = db.execute("SELECT COUNT(*) FROM identity_schemas s JOIN datasets d ON d.id=s.dataset_id "
                                      "WHERE d.project_id=?", (_uuid(project_id),)).fetchone()[0]
            if existing:
                raise RuntimeError("Утрачен секрет существующих идентификаторов. Восстановите .identity_key из резервной копии")
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                pass
            else:
                with os.fdopen(fd, "wb") as f:
                    f.write(os.urandom(32))
        if not path.is_file():
            raise RuntimeError("Секрет идентификаторов отсутствует. Не генерируйте новый поверх старого проекта: восстановите резервную копию!")
        secret = path.read_bytes()
        if len(secret) != 32:
            raise RuntimeError("Повреждён секрет идентификаторов проекта")
        return secret

    def export_with_ids(self, project_id: str, dataset_id: str) -> pd.DataFrame:
        stored = self.get(project_id, dataset_id)
        if not stored:
            raise ValueError("Схема идентификаторов не настроена")
        if stored["stale"]:
            raise ConflictError("Схема относится к предыдущей версии; сначала перепроверьте её")
        df = self.storage.load_dataset(project_id, dataset_id)
        spec = validate_spec(df, stored["spec"])
        audit = audit_identifiers(df, spec)
        if not audit["valid"]:
            raise ValueError("Схема ключей не прошла проверку")
        secret = self._get_secret(project_id)
        p = _rows(df, spec["patient"])
        v = _rows(df, spec["visit"])
        m = _rows(df, spec["measurement"])
        def identifier(level, value):
            # JSON tuple structure keeps composite key boundaries explicit.
            msg = json.dumps([level, value], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            return f"{level[0].upper()}-{hmac.new(secret, msg, sha256).hexdigest()[:32]}"
        out = df.copy().reset_index(drop=True)
        out[ID_COLUMNS["patient"]] = [identifier("patient", x) for x in p]
        if spec["visit"]:
            combinations = list(zip(p, v))
            out[ID_COLUMNS["visit"]] = [identifier("visit", x) for x in combinations]
        if spec["measurement"]:
            combinations = list(zip(p, v, m))
            out[ID_COLUMNS["measurement"]] = [identifier("measurement", x) for x in combinations]
        return out
