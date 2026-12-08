"""Хранение неизменяемых результатов многократных визитов с историческим воспроизведением."""
from __future__ import annotations

import json
import math
from uuid import uuid4

from .identity_manager import IdentityManager
from .project_storage import ConflictError, ProjectStorage, _now, _uuid
from .repeated_visits import normalized_repeated_plan, repeated_visit_analysis


def _same_json_numbers(a, b) -> bool:
    """Полная проверка вложенного результата, а не только отдельных p и статистики."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(float(a), float(b), rel_tol=1e-10, abs_tol=1e-12)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same_json_numbers(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same_json_numbers(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


class RepeatedVisitsManager:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage
        self.identities = IdentityManager(storage)
        with storage._conn() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS repeated_visits_runs (
                    id TEXT PRIMARY KEY,
                    dataset_id TEXT NOT NULL,
                    source_version INTEGER NOT NULL,
                    identity_json TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
                );
                CREATE INDEX IF NOT EXISTS ix_repeated_visits_runs_dataset
                    ON repeated_visits_runs(dataset_id, created_at);
            """)

    def preview(self, project_id: str, dataset_id: str, plan: dict) -> dict:
        ds = self.storage.get_dataset(project_id, dataset_id)
        identity = self.identities.get(project_id, dataset_id)
        if not identity or identity["stale"]:
            raise ConflictError("Сначала подтвердите актуальную схему пациента/визита")
        frame = self.storage.load_dataset(project_id, dataset_id, ds["current_version"])
        return repeated_visit_analysis(frame, identity["spec"], plan)

    def save(self, project_id: str, dataset_id: str, version: int, plan: dict) -> str:
        ds = self.storage.get_dataset(project_id, dataset_id)
        if ds["current_version"] != version:
            raise ConflictError("Версия таблицы изменилась до сохранения")
        identity = self.identities.get(project_id, dataset_id)
        if not identity or identity["stale"] or identity["source_version"] != version:
            raise ConflictError("Необходимо подтвердить актуальную схему ID")
        frame = self.storage.load_dataset(project_id, dataset_id, version)
        parsed = normalized_repeated_plan(frame, identity["spec"], plan)
        result = repeated_visit_analysis(frame, identity["spec"], parsed)
        run_id = str(uuid4())
        with self.storage._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT current_version FROM datasets WHERE id=? AND project_id=?",
                             (_uuid(dataset_id), _uuid(project_id))).fetchone()
            verified = db.execute("SELECT source_version, schema_json FROM identity_schemas WHERE dataset_id=?",
                                  (_uuid(dataset_id),)).fetchone()
            if (row is None or row[0] != version or verified is None or
                    verified[0] != version or json.loads(verified[1]) != identity["spec"]):
                raise ConflictError("Версия данных или схема ID изменилась до сохранения")
            db.execute("INSERT INTO repeated_visits_runs VALUES (?,?,?,?,?,?,?)",
                       (run_id, _uuid(dataset_id), version,
                        json.dumps(identity["spec"], ensure_ascii=False),
                        json.dumps(parsed, ensure_ascii=False),
                        json.dumps(result, ensure_ascii=False, allow_nan=False), _now()))
        return run_id

    def list(self, project_id: str, dataset_id: str) -> list[dict]:
        ds = self.storage.get_dataset(project_id, dataset_id)
        with self.storage._conn() as db:
            rows = db.execute("SELECT * FROM repeated_visits_runs WHERE dataset_id=? "
                              "ORDER BY created_at DESC, rowid DESC", (_uuid(dataset_id),)).fetchall()
        current_identity = self.identities.get(project_id, dataset_id)
        result = []
        for row in rows:
            old_identity = json.loads(row["identity_json"])
            identity_changed = (current_identity is None or current_identity["stale"] or
                                old_identity != current_identity["spec"])
            result.append({"id": row["id"], "source_version": row["source_version"],
                           "created_at": row["created_at"],
                           "stale": row["source_version"] != ds["current_version"] or identity_changed,
                           "identity_changed": identity_changed,
                           "plan": json.loads(row["plan_json"]),
                           "result": json.loads(row["result_json"])})
        return result

    def replay(self, project_id: str, dataset_id: str, run_id: str) -> dict:
        self.storage.get_dataset(project_id, dataset_id)
        with self.storage._conn() as db:
            row = db.execute("SELECT * FROM repeated_visits_runs WHERE dataset_id=? AND id=?",
                             (_uuid(dataset_id), _uuid(run_id))).fetchone()
        if row is None:
            raise KeyError("Сохранённый расчёт не найден в этом наборе данных")
        frame = self.storage.load_dataset(project_id, dataset_id, row["source_version"])
        result = repeated_visit_analysis(frame, json.loads(row["identity_json"]),
                                         json.loads(row["plan_json"]))
        saved = json.loads(row["result_json"])
        return {"reproduced": _same_json_numbers(result, saved),
                "result": result, "saved_result": saved,
                "source_version": row["source_version"]}
