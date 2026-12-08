"""Неизменяемые снимки парного анализа по визитам (SQLite, без Streamlit)."""
from __future__ import annotations

import json
from uuid import uuid4

from .identity_manager import IdentityManager
from .longitudinal import normalized_paired_plan, paired_visit_analysis
from .project_storage import ConflictError, ProjectStorage, _now, _uuid


class LongitudinalManager:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage
        self.identities = IdentityManager(storage)
        with storage._conn() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS longitudinal_runs (
                    id TEXT PRIMARY KEY,
                    dataset_id TEXT NOT NULL,
                    source_version INTEGER NOT NULL,
                    identity_json TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
                );
                CREATE INDEX IF NOT EXISTS ix_longitudinal_runs_dataset
                    ON longitudinal_runs(dataset_id, created_at);
            """)

    def preview(self, project_id: str, dataset_id: str, plan: dict) -> dict:
        ds = self.storage.get_dataset(project_id, dataset_id)
        identity = self.identities.get(project_id, dataset_id)
        if not identity or identity["stale"]:
            raise ConflictError("Сначала подтвердите схему ключей пациента и визита для текущей версии данных")
        frame = self.storage.load_dataset(project_id, dataset_id, ds["current_version"])
        return paired_visit_analysis(frame, identity["spec"], plan)

    def save(self, project_id: str, dataset_id: str, version: int, plan: dict) -> str:
        ds = self.storage.get_dataset(project_id, dataset_id)
        if ds["current_version"] != version:
            raise ConflictError("Версия таблицы изменилась до сохранения")
        identity = self.identities.get(project_id, dataset_id)
        if not identity or identity["stale"] or identity["source_version"] != version:
            raise ConflictError("Нужно подтвердить актуальную схему идентификаторов")
        frame = self.storage.load_dataset(project_id, dataset_id, version)
        parsed = normalized_paired_plan(frame, identity["spec"], plan)
        result = paired_visit_analysis(frame, identity["spec"], parsed)
        rid = str(uuid4())
        with self.storage._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            now = db.execute("SELECT current_version FROM datasets WHERE id=? AND project_id=?",
                             (_uuid(dataset_id), _uuid(project_id))).fetchone()
            schema_row = db.execute("SELECT source_version, schema_json FROM identity_schemas WHERE dataset_id=?",
                                    (_uuid(dataset_id),)).fetchone()
            if not now or now[0] != version or not schema_row or schema_row[0] != version or json.loads(schema_row[1]) != identity["spec"]:
                raise ConflictError("Данные или схема ключей изменились до сохранения")
            db.execute("INSERT INTO longitudinal_runs VALUES (?,?,?,?,?,?,?)",
                       (rid, _uuid(dataset_id), version,
                        json.dumps(identity["spec"], ensure_ascii=False),
                        json.dumps(parsed, ensure_ascii=False),
                        json.dumps(result, ensure_ascii=False, allow_nan=False), _now()))
        return rid

    def list(self, project_id: str, dataset_id: str) -> list[dict]:
        ds = self.storage.get_dataset(project_id, dataset_id)
        with self.storage._conn() as db:
            rows = db.execute("SELECT * FROM longitudinal_runs WHERE dataset_id=? ORDER BY created_at DESC, rowid DESC",
                              (_uuid(dataset_id),)).fetchall()
        current_identity = self.identities.get(project_id, dataset_id)
        output = []
        for row in rows:
            old_identity = json.loads(row["identity_json"])
            schema_changed = (current_identity is None or current_identity["stale"]
                              or old_identity != current_identity["spec"])
            output.append({"id": row["id"], "source_version": row["source_version"],
                           "created_at": row["created_at"],
                           "stale": row["source_version"] != ds["current_version"] or schema_changed,
                           "identity_changed": schema_changed,
                           "identity_spec": old_identity,
                           "plan": json.loads(row["plan_json"]),
                           "result": json.loads(row["result_json"])})
        return output

    def replay(self, project_id: str, dataset_id: str, run_id: str) -> dict:
        self.storage.get_dataset(project_id, dataset_id)
        with self.storage._conn() as db:
            row = db.execute("SELECT * FROM longitudinal_runs WHERE dataset_id=? AND id=?",
                             (_uuid(dataset_id), _uuid(run_id))).fetchone()
        if row is None:
            raise KeyError("Сохранённый анализ не найден в этом наборе данных")
        df = self.storage.load_dataset(project_id, dataset_id, row["source_version"])
        result = paired_visit_analysis(df, json.loads(row["identity_json"]), json.loads(row["plan_json"]))
        previous = json.loads(row["result_json"])
        fields = ("n_complete_pairs", "statistic", "p", "mean_change", "median_change")
        from math import isclose
        reproduced = all(
            isclose(result[k], previous[k], rel_tol=1e-10, abs_tol=1e-12)
            if isinstance(result[k], (int, float)) and not isinstance(result[k], bool)
            else result[k] == previous[k]
            for k in fields
        )
        return {"reproduced": reproduced, "result": result, "saved_result": previous,
                "source_version": row["source_version"]}
