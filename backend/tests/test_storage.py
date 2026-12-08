"""Тесты ядра не импортируют Streamlit: бизнес-логика должна быть автономной."""
from io import BytesIO
import pandas as pd
import pytest

from core.project_storage import ConflictError, ProjectStorage
from core.operation_manager import OperationManager


def make_csv(df):
    return df.to_csv(index=False).encode("utf-8-sig")


def test_project_dataset_persist_and_restore(tmp_path):
    store = ProjectStorage(tmp_path)
    p = store.create_project("Исследование")
    data = pd.DataFrame({"Пол": ["Ж", "М"], "Показатель": [1.5, 3.4]})
    raw = make_csv(data)
    ds = store.add_dataset(p["id"], "участники.csv", raw, data)
    assert store.load_source_bytes(p["id"], ds["id"]) == raw
    assert store.load_dataset(p["id"], ds["id"]).equals(data)
    assert store.list_datasets(p["id"])[0]["current_version"] == 1
    changed = data.copy()
    changed.loc[0, "Показатель"] = 4.5
    op = OperationManager(store)
    assert op.apply(p["id"], ds["id"], changed, "Исправлено значение", 1) == 2
    assert store.load_dataset(p["id"], ds["id"], 1).equals(data)
    assert store.load_dataset(p["id"], ds["id"], 2).equals(changed)
    assert len(store.list_versions(p["id"], ds["id"])) == 2
    with pytest.raises(ConflictError):
        op.apply(p["id"], ds["id"], changed, "Устаревшее окно", 1)
    # Закрыли программу: создаём новый объект на существующей базе данных.
    reopened = ProjectStorage(tmp_path)
    assert reopened.list_projects()[0]["name"] == "Исследование"
    assert reopened.load_dataset(p["id"], ds["id"]).equals(changed)
    assert OperationManager(reopened).restore(p["id"], ds["id"], 1, 2) == 3
    assert reopened.load_dataset(p["id"], ds["id"]).equals(data)
    assert len(reopened.list_actions(p["id"], ds["id"])) == 3
    assert reopened.load_source_bytes(p["id"], ds["id"]) == raw


def test_isolation_and_bad_ids(tmp_path):
    s = ProjectStorage(tmp_path)
    p1 = s.create_project("P1")
    p2 = s.create_project("P2")
    df = pd.DataFrame({"id": ["001", "002"], "value": [2, 4]})
    d = s.add_dataset(p1["id"], "table.csv", make_csv(df), df)
    assert s.list_datasets(p2["id"]) == []
    with pytest.raises(KeyError):
        s.load_dataset(p2["id"], d["id"])
    with pytest.raises(ValueError):
        s.get_project("../../secrets")
    assert s.load_dataset(p1["id"], d["id"])["id"].tolist() == ["001", "002"]


def test_source_integrity(tmp_path):
    s = ProjectStorage(tmp_path)
    p = s.create_project("Контроль")
    frame = pd.DataFrame({"x": [1, 2]})
    d = s.add_dataset(p["id"], "x.csv", make_csv(frame), frame)
    source_path = tmp_path / d["source_path"]
    source_path.write_text("tampered", encoding="utf-8")
    with pytest.raises(IOError, match="Контрольная сумма"):
        s.load_source_bytes(p["id"], d["id"])
