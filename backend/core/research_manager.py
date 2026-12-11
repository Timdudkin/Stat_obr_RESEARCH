"""Постоянные группы, шаблоны анализа и снимки результатов исследования.

Не импортирует Streamlit. SQLite хранит только описание объектов и сериализованные
пользователем результаты. Любой результат привязан к конкретной версии таблицы.
Никакой pickle и исполнения сохранённого кода.
"""
from __future__ import annotations

from io import StringIO
import json
from uuid import uuid4

import pandas as pd
import plotly.io as pio

from .exact_values import encode_frame, decode_frame, verify_frame
from .project_storage import ConflictError, ProjectStorage, _now, _uuid

MAX_ITEM_BYTES = 8_000_000
MAX_SPEC_BYTES = 100_000


def _json_bytes(obj: dict, max_bytes: int = MAX_SPEC_BYTES) -> str:
    payload = json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(payload.encode("utf-8")) > max_bytes:
        raise ValueError("Объект слишком большой для сохранения")
    return payload


def _serialize_item(item: dict) -> str:
    """Сохраняем графики и таблицы в безопасных JSON-представлениях."""
    title, body = item.get("title", ""), item.get("text", "")
    if not isinstance(title, str) or not title.strip() or len(title) > 300:
        raise ValueError("У результата должно быть название до 300 символов")
    if not isinstance(body, str):
        raise ValueError("Описание результата должно быть текстом")
    fig = item.get("fig")
    if fig is not None and not hasattr(fig, "to_json"):
        raise TypeError("График должен быть Plotly Figure или None")
    plan = item.get("analysis_spec")
    if plan is not None and not isinstance(plan, dict):
        raise TypeError("Параметры анализа должны быть словарём")
    summary = item.get("result_summary")
    if summary is not None and not isinstance(summary, dict):
        raise TypeError("Сводка статистического теста должна быть словарём")
    doc = {
        "format": 2, "title": title, "text": body,
        "subset": item.get("subset"), "analysis_spec": plan, "result_summary": summary,
        "figure": None if fig is None else fig.to_json(),
    }
    for name in ("table", "posthoc"):
        table = item.get(name)
        if table is not None and not isinstance(table, pd.DataFrame):
            raise TypeError(f"{name} должен быть pandas DataFrame или None")
        doc[name] = None if table is None else encode_frame(table).decode("utf-8")
        if table is not None:
            verify_frame(table, decode_frame(doc[name]))
    if doc["subset"] is not None and not isinstance(doc["subset"], str):
        raise TypeError("Описание подвыборки должно быть текстом")
    return _json_bytes(doc, MAX_ITEM_BYTES)


def _deserialize_item(payload: str) -> dict:
    obj = json.loads(payload)
    if obj.get("format") not in (1, 2):
        raise ValueError("Неизвестная версия результата")
    out = {"title": obj["title"], "text": obj["text"], "subset": obj.get("subset"),
           "analysis_spec": obj.get("analysis_spec"), "result_summary": obj.get("result_summary")}
    out["fig"] = pio.from_json(obj["figure"]) if obj.get("figure") is not None else None
    for name in ("table", "posthoc"):
        out[name] = (None if obj.get(name) is None else decode_frame(obj[name]) if obj["format"] == 2 else pd.read_json(StringIO(obj[name]), orient="split"))
    return out


class ResearchManager:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage
        self._init_schema()

    def _init_schema(self):
        # CREATE IF NOT EXISTS — безопасная миграция базы 0.1; старые версии не меняем.
        with self.storage._conn() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS research_groups (
                    dataset_id TEXT NOT NULL, group_id TEXT NOT NULL,
                    source_version INTEGER NOT NULL, spec_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(dataset_id, group_id),
                    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
                );
                CREATE TABLE IF NOT EXISTS research_reports (
                    id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL,
                    source_version INTEGER NOT NULL, result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
                );
                CREATE INDEX IF NOT EXISTS ix_research_reports_dataset
                    ON research_reports(dataset_id, created_at);
                CREATE TABLE IF NOT EXISTS research_presets (
                    id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL,
                    name TEXT NOT NULL, source_version INTEGER NOT NULL,
                    spec_json TEXT NOT NULL, created_at TEXT NOT NULL,
                    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
                );
                CREATE TABLE IF NOT EXISTS research_group_revisions (
                    dataset_id TEXT NOT NULL, group_id TEXT NOT NULL,
                    revision INTEGER NOT NULL, source_version INTEGER NOT NULL,
                    action TEXT NOT NULL, spec_json TEXT NOT NULL,
                    saved_at TEXT NOT NULL,
                    PRIMARY KEY(dataset_id, group_id, revision),
                    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
                );
            """)
            # Однократное сохранение старых определений групп при миграции из 0.3.
            # Повторный запуск миграции не создаёт новых ревизий.
            db.execute("""INSERT INTO research_group_revisions
                (dataset_id, group_id, revision, source_version, action, spec_json, saved_at)
                SELECT g.dataset_id, g.group_id, 1, g.source_version, 'baseline', g.spec_json, g.updated_at
                FROM research_groups g
                WHERE NOT EXISTS (
                    SELECT 1 FROM research_group_revisions h
                    WHERE h.dataset_id=g.dataset_id AND h.group_id=g.group_id)
            """)

    def _version(self, project_id: str, dataset_id: str, expected_version: int) -> int:
        actual = self.storage.get_dataset(project_id, dataset_id)["current_version"]
        if actual != expected_version:
            raise ConflictError("Версия таблицы изменилась; обновите страницу")
        return actual

    def list_groups(self, project_id: str, dataset_id: str) -> list[dict]:
        self.storage.get_dataset(project_id, dataset_id)
        with self.storage._conn() as db:
            rows = db.execute("SELECT * FROM research_groups WHERE dataset_id=? ORDER BY updated_at, group_id",
                              (_uuid(dataset_id),)).fetchall()
        return [{"id": row["group_id"], "source_version": row["source_version"],
                 "spec": json.loads(row["spec_json"]), "updated_at": row["updated_at"]} for row in rows]

    def save_group(self, project_id: str, dataset_id: str, spec: dict,
                   expected_version: int, group_id: str | None = None) -> str:
        self._version(project_id, dataset_id, expected_version)
        if not isinstance(spec, dict) or not isinstance(spec.get("name"), str) or not spec["name"].strip():
            raise ValueError("Группа должна иметь название")
        spec = {k: v for k, v in spec.items() if k not in ("_source_version", "_id")}
        gid = group_id or str(uuid4())
        if not isinstance(gid, str) or not gid.strip() or len(gid) > 120:
            raise ValueError("Недопустимый идентификатор группы")
        spec["id"] = gid
        payload = _json_bytes(spec)
        with self.storage._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT current_version FROM datasets WHERE id=? AND project_id=?",
                                 (_uuid(dataset_id), _uuid(project_id))).fetchone()
            if not current or current[0] != expected_version:
                raise ConflictError("Версия таблицы изменилась; обновите страницу")
            now = _now()
            db.execute("INSERT INTO research_groups VALUES (?,?,?,?,?) "
                       "ON CONFLICT(dataset_id,group_id) DO UPDATE SET "
                       "source_version=excluded.source_version,spec_json=excluded.spec_json,updated_at=excluded.updated_at",
                       (_uuid(dataset_id), gid, expected_version, payload, now))
            revision = db.execute("SELECT COALESCE(MAX(revision),0)+1 FROM research_group_revisions "
                                  "WHERE dataset_id=? AND group_id=?", (_uuid(dataset_id),gid)).fetchone()[0]
            db.execute("INSERT INTO research_group_revisions VALUES (?,?,?,?,?,?,?)",
                       (_uuid(dataset_id),gid,revision,expected_version,'save',payload,now))
        return gid

    def delete_group(self, project_id: str, dataset_id: str, group_id: str) -> None:
        self.storage.get_dataset(project_id, dataset_id)
        with self.storage._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT source_version,spec_json FROM research_groups WHERE dataset_id=? AND group_id=?",
                             (_uuid(dataset_id), group_id)).fetchone()
            if old:
                revision = db.execute("SELECT COALESCE(MAX(revision),0)+1 FROM research_group_revisions "
                                      "WHERE dataset_id=? AND group_id=?", (_uuid(dataset_id),group_id)).fetchone()[0]
                db.execute("INSERT INTO research_group_revisions VALUES (?,?,?,?,?,?,?)",
                           (_uuid(dataset_id),group_id,revision,old['source_version'],'delete',old['spec_json'],_now()))
                db.execute("DELETE FROM research_groups WHERE dataset_id=? AND group_id=?", (_uuid(dataset_id), group_id))

    def group_history(self, project_id: str, dataset_id: str, group_id: str) -> list[dict]:
        self.storage.get_dataset(project_id, dataset_id)
        with self.storage._conn() as db:
            rows = db.execute("SELECT * FROM research_group_revisions WHERE dataset_id=? AND group_id=? "
                              "ORDER BY revision DESC", (_uuid(dataset_id),group_id)).fetchall()
        return [{**dict(r), 'spec':json.loads(r['spec_json'])} for r in rows]

    def replace_groups(self, project_id: str, dataset_id: str, specs: list[dict], expected_version: int) -> None:
        """Импорт групп — одной транзакцией, без частичного удаления старых."""
        self._version(project_id, dataset_id, expected_version)
        if not isinstance(specs, list) or len(specs) > 12:
            raise ValueError("Можно сохранить не более 12 групп")
        items = [(str(uuid4()), _json_bytes(x)) for x in specs]
        with self.storage._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT current_version FROM datasets WHERE id=? AND project_id=?",
                                 (_uuid(dataset_id), _uuid(project_id))).fetchone()
            if not current or current[0] != expected_version:
                raise ConflictError("Версия таблицы изменилась; обновите страницу")
            old_groups = db.execute("SELECT group_id,source_version,spec_json FROM research_groups WHERE dataset_id=?",
                                    (_uuid(dataset_id),)).fetchall()
            for old in old_groups:
                revision = db.execute("SELECT COALESCE(MAX(revision),0)+1 FROM research_group_revisions "
                                      "WHERE dataset_id=? AND group_id=?", (_uuid(dataset_id),old['group_id'])).fetchone()[0]
                db.execute("INSERT INTO research_group_revisions VALUES (?,?,?,?,?,?,?)",
                           (_uuid(dataset_id),old['group_id'],revision,old['source_version'],'delete',old['spec_json'],_now()))
            db.execute("DELETE FROM research_groups WHERE dataset_id=?", (_uuid(dataset_id),))
            for gid, payload in items:
                spec = json.loads(payload)
                spec["id"] = gid
                now = _now()
                data = _json_bytes(spec)
                db.execute("INSERT INTO research_groups VALUES (?,?,?,?,?)",
                           (_uuid(dataset_id), gid, expected_version, data, now))
                db.execute("INSERT INTO research_group_revisions VALUES (?,?,?,?,?,?,?)",
                           (_uuid(dataset_id),gid,1,expected_version,'save',data,now))

    def add_report(self, project_id: str, dataset_id: str, source_version: int, item: dict) -> str:
        payload = _serialize_item(item)
        self._version(project_id, dataset_id, source_version)
        rid = str(uuid4())
        with self.storage._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT current_version FROM datasets WHERE id=? AND project_id=?",
                                 (_uuid(dataset_id), _uuid(project_id))).fetchone()
            if not current or current[0] != source_version:
                raise ConflictError("Данные изменились до сохранения результата")
            db.execute("INSERT INTO research_reports VALUES (?,?,?,?,?)",
                       (rid, _uuid(dataset_id), source_version, payload, _now()))
        return rid

    def list_reports(self, project_id: str, dataset_id: str, with_contents: bool = False) -> list[dict]:
        current = self.storage.get_dataset(project_id, dataset_id)["current_version"]
        cols = "id, source_version, created_at" + (", result_json" if with_contents else "")
        with self.storage._conn() as db:
            rows = db.execute(f"SELECT {cols} FROM research_reports WHERE dataset_id=? ORDER BY rowid",
                              (_uuid(dataset_id),)).fetchall()
        result = []
        for row in rows:
            record = {"id": row["id"], "source_version": row["source_version"],
                      "created_at": row["created_at"], "stale": row["source_version"] != current}
            if with_contents:
                record.update(_deserialize_item(row["result_json"]))
            result.append(record)
        return result

    def delete_report(self, project_id: str, dataset_id: str, result_id: str) -> None:
        self.storage.get_dataset(project_id, dataset_id)
        with self.storage._conn() as db:
            db.execute("DELETE FROM research_reports WHERE dataset_id=? AND id=?",
                       (_uuid(dataset_id), _uuid(result_id)))

    def clear_reports(self, project_id: str, dataset_id: str) -> None:
        self.storage.get_dataset(project_id, dataset_id)
        with self.storage._conn() as db:
            db.execute("DELETE FROM research_reports WHERE dataset_id=?", (_uuid(dataset_id),))

    def save_preset(self, project_id: str, dataset_id: str, name: str,
                    spec: dict, expected_version: int) -> str:
        self._version(project_id, dataset_id, expected_version)
        name = name.strip()
        if not name or len(name) > 120:
            raise ValueError("Название сценария должно содержать до 120 символов")
        if not isinstance(spec, dict):
            raise TypeError("Настройки сценария должны быть объектом")
        payload, preset_id = _json_bytes(spec), str(uuid4())
        with self.storage._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT current_version FROM datasets WHERE id=? AND project_id=?",
                                 (_uuid(dataset_id), _uuid(project_id))).fetchone()
            if not current or current[0] != expected_version:
                raise ConflictError("Версия таблицы изменилась; обновите страницу")
            db.execute("INSERT INTO research_presets VALUES (?,?,?,?,?,?)",
                       (preset_id, _uuid(dataset_id), name, expected_version, payload, _now()))
        return preset_id

    def list_presets(self, project_id: str, dataset_id: str) -> list[dict]:
        current = self.storage.get_dataset(project_id, dataset_id)["current_version"]
        with self.storage._conn() as db:
            rows = db.execute("SELECT * FROM research_presets WHERE dataset_id=? ORDER BY created_at, rowid",
                              (_uuid(dataset_id),)).fetchall()
        return [{"id": row["id"], "name": row["name"], "source_version": row["source_version"],
                 "spec": json.loads(row["spec_json"]), "stale": row["source_version"] != current}
                for row in rows]

    def delete_preset(self, project_id: str, dataset_id: str, preset_id: str) -> None:
        self.storage.get_dataset(project_id, dataset_id)
        with self.storage._conn() as db:
            db.execute("DELETE FROM research_presets WHERE dataset_id=? AND id=?", (_uuid(dataset_id), _uuid(preset_id)))
