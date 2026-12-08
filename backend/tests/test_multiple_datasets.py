"""Сквозной тест импорта нескольких таблиц в проект."""
import pandas as pd
from core.project_storage import ProjectStorage


def test_two_datasets_in_one_project_survive_reopen(tmp_path):
    store = ProjectStorage(tmp_path)
    project = store.create_project("Измерения")
    a = pd.DataFrame({"Идентификатор": ["001", "002"], "Рост": [170, 180]})
    b = pd.DataFrame({"Идентификатор": ["001", "002"], "Вес": [65.0, 79.5]})
    da = store.add_dataset(project["id"], "measurements.csv", a.to_csv(index=False).encode(), a)
    db = store.add_dataset(project["id"], "survey.csv", b.to_csv(index=False).encode(), b)
    reopened = ProjectStorage(tmp_path)
    assert {x["id"] for x in reopened.list_datasets(project["id"])} == {da["id"], db["id"]}
    assert reopened.load_dataset(project["id"], da["id"]).equals(a)
    assert reopened.load_dataset(project["id"], db["id"]).equals(b)
