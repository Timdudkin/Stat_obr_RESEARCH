"""Постоянное локальное хранилище исследовательских проектов.

Решение: SQLite хранит метаданные и журнал; исходные файлы и версии DataFrame —
в отдельных непрозрачно названных файлах. Исходники никогда не перезаписываются.
Никакого pickle: при отсутствии pyarrow используется точный JSON-table-v2 (проверяемый fallback).
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO, StringIO
import importlib.util
import os
from pathlib import Path
import sqlite3
import tempfile
from uuid import UUID, uuid4
from typing import Callable

import pandas as pd

from core.exact_values import encode_frame, decode_frame, verify_frame


class ConflictError(RuntimeError):
    """Версия изменилась параллельно; пользователь должен обновить данные."""


def _uuid(value: str) -> str:
    """Не допускаем произвольных путей из пользовательского ввода."""
    return str(UUID(str(value)))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _atomic_write(path: Path, content: bytes) -> None:
    """Пишем рядом с назначением, затем атомарно заменяем файл."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_path = tempfile.mkstemp(prefix=".writing_", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp_path, path)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def _serialize_frame(df: pd.DataFrame) -> tuple[bytes, str]:
    """Prefer Parquet; verify exact round-trip before any persistent write."""
    if importlib.util.find_spec("pyarrow") is not None:
        out = BytesIO()
        df.to_parquet(out, index=False, engine="pyarrow")
        payload = out.getvalue()
        verify_frame(df, pd.read_parquet(BytesIO(payload), engine="pyarrow"))
        return payload, "parquet"
    payload = encode_frame(df)
    verify_frame(df, decode_frame(payload))
    return payload, "json-table-v2"


def _deserialize_frame(payload: bytes, fmt: str) -> pd.DataFrame:
    if fmt == "parquet":
        if importlib.util.find_spec("pyarrow") is None:
            raise RuntimeError("Для открытия этого проекта установите pyarrow: pip install pyarrow")
        return pd.read_parquet(BytesIO(payload), engine="pyarrow")
    if fmt == "json-table-v2":
        return decode_frame(payload)
    if fmt == "json-table":
        return pd.read_json(StringIO(payload.decode("utf-8")), orient="table")
    raise ValueError(f"Неизвестный формат снимка: {fmt}")



def _safe_data_path(root: Path, relative: str, *, project_id: str,
                    dataset_id: str, kind: str, version: int | None = None,
                    fmt: str | None = None) -> Path:
    """Строго ограниченный путь к исходнику или снимку одного датасета.

    Нормализация старых Windows-путей допускается для переносимых копий,
    но произвольные абсолютные, родительские пути и symlink наружу запрещены.
    """
    from pathlib import PurePosixPath

    if not isinstance(relative, str) or not relative or "\x00" in relative:
        raise IOError("Некорректный путь данных в проекте")
    normalized = relative.replace("\\", "/")
    part = PurePosixPath(normalized)
    if part.is_absolute() or '..' in part.parts or '.' in part.parts or ':' in normalized:
        raise IOError("Путь данных выходит за границы проекта")
    pid, did = _uuid(project_id), _uuid(dataset_id)
    if kind == 'source':
        suffix = part.suffix.lower()
        if suffix not in {'.csv', '.xlsx', '.xls', '.json'}:
            raise IOError("Недопустимый формат исходного файла")
        expected = (pid, 'sources', did + suffix)
    elif kind == 'snapshot':
        if version is None or int(version) < 1 or fmt not in {'parquet', 'json-table', 'json-table-v2'}:
            raise IOError("Некорректная версия или формат снимка")
        ext = 'parquet' if fmt == 'parquet' else 'json'
        expected = (pid, 'datasets', did, f'v{int(version):06d}.{ext}')
    else:
        raise ValueError("Неизвестный тип файла проекта")
    if part.parts != expected:
        raise IOError("Файл не принадлежит указанному проекту и набору данных")
    # Отдельная проверка resolve() предотвращает выход по подставленному symlink.
    dest = (root / Path(*part.parts)).resolve()
    if not dest.is_relative_to(root.resolve()):
        raise IOError("Путь данных выходит за пределы рабочего пространства")
    return dest


class ProjectStorage:
    """Изолированное ядро: этот класс можно использовать без запуска веб-интерфейса."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "workspace.sqlite3"
        self._init_db()

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path, timeout=20)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._conn() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS projects (
                  id TEXT PRIMARY KEY, name TEXT NOT NULL,
                  description TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS datasets (
                  id TEXT PRIMARY KEY, project_id TEXT NOT NULL,
                  name TEXT NOT NULL, source_path TEXT NOT NULL, source_sha256 TEXT NOT NULL,
                  current_version INTEGER NOT NULL, created_at TEXT NOT NULL,
                  FOREIGN KEY(project_id) REFERENCES projects(id)
                );
                CREATE TABLE IF NOT EXISTS versions (
                  dataset_id TEXT NOT NULL, number INTEGER NOT NULL,
                  path TEXT NOT NULL, format TEXT NOT NULL, sha256 TEXT NOT NULL,
                  rows INTEGER NOT NULL, cols INTEGER NOT NULL,
                  operation TEXT NOT NULL, created_at TEXT NOT NULL,
                  PRIMARY KEY (dataset_id, number),
                  FOREIGN KEY(dataset_id) REFERENCES datasets(id)
                );
                CREATE TABLE IF NOT EXISTS actions (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  project_id TEXT NOT NULL, dataset_id TEXT NOT NULL,
                  version INTEGER NOT NULL, operation TEXT NOT NULL, created_at TEXT NOT NULL
                );
            """)

    def _project_dir(self, project_id: str) -> Path:
        return self.root / _uuid(project_id)

    def project_rules_path(self, project_id: str) -> Path:
        self.get_project(project_id)
        return self._project_dir(project_id) / "rules.json"

    def create_project(self, name: str, description: str = "") -> dict:
        name = name.strip()
        if not name:
            raise ValueError("Введите название проекта")
        pid, created = str(uuid4()), _now()
        with self._conn() as db:
            db.execute("INSERT INTO projects VALUES (?,?,?,?)", (pid, name, description.strip(), created))
        self._project_dir(pid).mkdir(parents=True, exist_ok=True)
        return self.get_project(pid)

    def get_project(self, project_id: str) -> dict:
        with self._conn() as db:
            row = db.execute("SELECT * FROM projects WHERE id=?", (_uuid(project_id),)).fetchone()
        if row is None:
            raise KeyError("Проект не найден")
        return dict(row)

    def list_projects(self) -> list[dict]:
        with self._conn() as db:
            rows = db.execute("SELECT * FROM projects ORDER BY created_at DESC, name").fetchall()
        return [dict(r) for r in rows]

    def rename_project(self, project_id: str, name: str) -> None:
        if not name.strip():
            raise ValueError("Название не может быть пустым")
        self.get_project(project_id)
        with self._conn() as db:
            db.execute("UPDATE projects SET name=? WHERE id=?", (name.strip(), _uuid(project_id)))

    def get_dataset(self, project_id: str, dataset_id: str) -> dict:
        with self._conn() as db:
            row = db.execute("SELECT * FROM datasets WHERE project_id=? AND id=?", (_uuid(project_id), _uuid(dataset_id))).fetchone()
        if row is None:
            raise KeyError("Набор данных не найден в выбранном проекте")
        return dict(row)

    def list_datasets(self, project_id: str) -> list[dict]:
        self.get_project(project_id)
        with self._conn() as db:
            rows = db.execute("SELECT * FROM datasets WHERE project_id=? ORDER BY created_at, name", (_uuid(project_id),)).fetchall()
        return [dict(r) for r in rows]

    def add_dataset(self, project_id: str, filename: str, raw: bytes, df: pd.DataFrame, *,
                    finalize: Callable[[sqlite3.Connection, str], None] | None = None) -> dict:
        """Импорт: оригинал и первая версия фиксируются одновременно с метаданными.

        finalize позволяет атомарно записать связанные метаданные (например,
        журнал объединения) в ТОЙ ЖЕ SQLite-транзакции. Исключение откатывает
        импорт и удаляет его исходный файл/снимок, не затрагивая другие данные.
        """
        self.get_project(project_id)
        if not filename.strip() or not raw:
            raise ValueError("Нужен непустой исходный файл")
        if df.columns.has_duplicates:
            raise ValueError("Для версионирования необходимо различать названия колонок")
        dataset_id, now = str(uuid4()), _now()
        suffix = Path(filename).suffix.lower()
        if suffix not in {".xlsx", ".xls", ".csv", ".json"}:
            raise ValueError("Неподдерживаемый формат исходного файла")
        base = self._project_dir(project_id)
        original = base / "sources" / f"{dataset_id}{suffix}"
        payload, fmt = _serialize_frame(df)
        snapshot = base / "datasets" / dataset_id / f"v000001.{ 'parquet' if fmt == 'parquet' else 'json' }"
        try:
            _atomic_write(original, raw)
            _atomic_write(snapshot, payload)
            with self._conn() as db:
                db.execute("INSERT INTO datasets VALUES (?,?,?,?,?,?,?)",
                           (dataset_id, _uuid(project_id), filename, original.relative_to(self.root).as_posix(), sha256(raw).hexdigest(), 1, now))
                db.execute("INSERT INTO versions VALUES (?,?,?,?,?,?,?,?,?)",
                           (dataset_id, 1, snapshot.relative_to(self.root).as_posix(), fmt, sha256(payload).hexdigest(), len(df), len(df.columns), "Импорт исходного файла", now))
                db.execute("INSERT INTO actions(project_id,dataset_id,version,operation,created_at) VALUES (?,?,?,?,?)",
                           (_uuid(project_id), dataset_id, 1, "Импорт исходного файла", now))
                if finalize is not None:
                    finalize(db, dataset_id)
        except Exception:
            original.unlink(missing_ok=True)
            snapshot.unlink(missing_ok=True)
            raise
        return self.get_dataset(project_id, dataset_id)

    def load_source_bytes(self, project_id: str, dataset_id: str) -> bytes:
        ds = self.get_dataset(project_id, dataset_id)
        path = _safe_data_path(self.root, ds["source_path"],
                               project_id=project_id, dataset_id=dataset_id,
                               kind='source')
        data = path.read_bytes()
        if sha256(data).hexdigest() != ds["source_sha256"]:
            raise IOError("Контрольная сумма исходного файла не совпадает")
        return data

    def list_versions(self, project_id: str, dataset_id: str) -> list[dict]:
        self.get_dataset(project_id, dataset_id)
        with self._conn() as db:
            rows = db.execute("SELECT * FROM versions WHERE dataset_id=? ORDER BY number DESC", (_uuid(dataset_id),)).fetchall()
        return [dict(r) for r in rows]

    def load_dataset(self, project_id: str, dataset_id: str, version: int | None = None) -> pd.DataFrame:
        ds = self.get_dataset(project_id, dataset_id)
        number = ds["current_version"] if version is None else int(version)
        with self._conn() as db:
            row = db.execute("SELECT * FROM versions WHERE dataset_id=? AND number=?", (_uuid(dataset_id), number)).fetchone()
        if row is None:
            raise KeyError("Запрошенная версия не найдена")
        path = _safe_data_path(self.root, row["path"],
                               project_id=project_id, dataset_id=dataset_id,
                               kind='snapshot', version=number, fmt=row['format'])
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != row["sha256"]:
            raise IOError("Повреждён снимок данных: контрольная сумма не совпадает")
        return _deserialize_frame(raw, row["format"])

    def commit_dataset(self, project_id: str, dataset_id: str, df: pd.DataFrame,
                       operation: str, expected_version: int, *,
                       finalize: Callable[[sqlite3.Connection, int], None] | None = None) -> int:
        """Каждое изменение — НОВАЯ версия. Оптимистическая защита от перезаписи."""
        if not operation.strip() or df.columns.has_duplicates:
            raise ValueError("Требуется описание операции и уникальные имена колонок")
        payload, fmt = _serialize_frame(df)
        base = self._project_dir(project_id)
        output = None
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT current_version FROM datasets WHERE id=? AND project_id=?", (_uuid(dataset_id), _uuid(project_id))).fetchone()
            if row is None:
                raise KeyError("Набор данных не найден")
            if row["current_version"] != expected_version:
                raise ConflictError("Данные изменены в другой сессии. Обновите выбранную таблицу")
            number = expected_version + 1
            output = base / "datasets" / _uuid(dataset_id) / f"v{number:06d}.{ 'parquet' if fmt == 'parquet' else 'json' }"
            wrote_new_snapshot = False
            try:
                # Не затираем оставшийся от прерванного сохранения снимок.
                # Его сначала должен диагностировать/разобрать исследователь.
                output = _safe_data_path(self.root, output.relative_to(self.root).as_posix(),
                                         project_id=project_id, dataset_id=dataset_id,
                                         kind='snapshot', version=number, fmt=fmt)
                if output.exists() or output.is_symlink():
                    raise ConflictError("Снимок новой версии уже существует на диске; "
                                        "проверьте целостность проекта")
                _atomic_write(output, payload)
                wrote_new_snapshot = True
                now = _now()
                db.execute("INSERT INTO versions VALUES (?,?,?,?,?,?,?,?,?)",
                           (_uuid(dataset_id), number, output.relative_to(self.root).as_posix(), fmt,
                            sha256(payload).hexdigest(), len(df), len(df.columns), operation.strip(), now))
                db.execute("UPDATE datasets SET current_version=? WHERE id=?", (number, _uuid(dataset_id)))
                db.execute("INSERT INTO actions(project_id,dataset_id,version,operation,created_at) VALUES (?,?,?,?,?)",
                           (_uuid(project_id), _uuid(dataset_id), number, operation.strip(), now))
                # Хук только для метаданных той же версии в ОДНОЙ транзакции SQLite.
                # Исключение приводит к rollback всей версии и удалению нового снимка.
                if finalize is not None:
                    finalize(db, number)
            except Exception:
                if wrote_new_snapshot and output is not None:
                    output.unlink(missing_ok=True)
                raise
        return number

    def list_actions(self, project_id: str, dataset_id: str | None = None) -> list[dict]:
        self.get_project(project_id)
        with self._conn() as db:
            if dataset_id:
                self.get_dataset(project_id, dataset_id)
                rows = db.execute("SELECT * FROM actions WHERE project_id=? AND dataset_id=? ORDER BY id DESC", (_uuid(project_id), _uuid(dataset_id))).fetchall()
            else:
                rows = db.execute("SELECT * FROM actions WHERE project_id=? ORDER BY id DESC", (_uuid(project_id),)).fetchall()
        return [dict(r) for r in rows]
