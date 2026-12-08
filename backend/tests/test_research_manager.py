"""Тесты 0.2: повторное открытие, изоляция, устаревание групп и сохранение графиков."""
import json
from io import BytesIO

import pandas as pd
import plotly.graph_objects as go
import pytest

from core.project_storage import ConflictError, ProjectStorage
from core.research_manager import ResearchManager
from modules.group_builder import group_mask


def fixture_project(tmp_path):
    storage = ProjectStorage(tmp_path)
    proj = storage.create_project("Тестовое исследование")
    data = pd.DataFrame({"Пациент": ["А", "Б", "В"], "Возраст": [25, 60, 70], "S": [1.2, 2.3, 3.4]})
    ds = storage.add_dataset(proj["id"], "patients.csv", data.to_csv(index=False).encode(), data)
    return storage, proj, ds, data


def test_groups_persist_and_expire_on_new_version(tmp_path):
    st, p, d, df = fixture_project(tmp_path)
    svc = ResearchManager(st)
    spec = {"name": "Пожилые", "source": "conditions", "x": "Возраст", "y": "S",
            "join": "and", "conditions": [{"column": "Возраст", "operator": "between", "lower": "60", "upper": "80"}]}
    gid = svc.save_group(p["id"], d["id"], spec, 1)
    svc2 = ResearchManager(ProjectStorage(tmp_path))  # новая программа / сессия
    found = svc2.list_groups(p["id"], d["id"])
    assert found[0]["id"] == gid
    assert found[0]["source_version"] == 1
    assert group_mask(df, found[0]["spec"], 3).tolist() == [False, True, True]
    st.commit_dataset(p["id"], d["id"], df.drop(index=1).reset_index(drop=True), "Удалён участник", 1)
    found = svc2.list_groups(p["id"], d["id"])
    assert found[0]["source_version"] != st.get_dataset(p["id"], d["id"])["current_version"]
    with pytest.raises(ConflictError):
        svc2.save_group(p["id"], d["id"], spec, expected_version=1, group_id=gid)
    svc2.save_group(p["id"], d["id"], spec, expected_version=2, group_id=gid)
    assert svc2.list_groups(p["id"], d["id"])[0]["source_version"] == 2
    svc2.delete_group(p["id"], d["id"], gid)
    assert svc2.list_groups(p["id"], d["id"]) == []


def test_atomic_group_import_and_isolation(tmp_path):
    st, p, d, df = fixture_project(tmp_path)
    p2 = st.create_project("Другое исследование")
    svc = ResearchManager(st)
    a = {"name": "A", "source": "columns", "x": "Возраст", "y": "S"}
    svc.replace_groups(p["id"], d["id"], [a], 1)
    one = svc.list_groups(p["id"], d["id"])
    assert len(one) == 1
    with pytest.raises(ValueError):
        svc.replace_groups(p["id"], d["id"], [{"name": "X", "bad": float("nan")}], 1)
    assert svc.list_groups(p["id"], d["id"]) == one
    with pytest.raises(KeyError):
        svc.save_group(p2["id"], d["id"], a, 1)
    with pytest.raises(KeyError):
        svc.list_groups(p2["id"], d["id"])


def test_persistent_reports_with_plotly_fig_and_tables(tmp_path):
    st, p, d, df = fixture_project(tmp_path)
    svc = ResearchManager(st)
    fig = go.Figure(data=[go.Scatter(x=[1, 2, 3], y=[4, 5, 6], mode="lines")])
    report = {"title": "Результат", "fig": fig, "table": df[["Возраст", "S"]],
              "posthoc": pd.DataFrame({"a": [1.0], "p": [0.03]}),
              "text": "Уровень значимости p=0,03", "subset": "Возраст больше 20"}
    ident = svc.add_report(p["id"], d["id"], 1, report)
    reopened = ResearchManager(ProjectStorage(tmp_path))
    items = reopened.list_reports(p["id"], d["id"], with_contents=True)
    assert len(items) == 1 and items[0]["id"] == ident and not items[0]["stale"]
    assert items[0]["title"] == "Результат"
    assert items[0]["fig"].data[0].y == (4, 5, 6)
    pd.testing.assert_frame_equal(items[0]["table"], df[["Возраст", "S"]].reset_index(drop=True))
    assert items[0]["posthoc"]["p"].iloc[0] == 0.03
    st.commit_dataset(p["id"], d["id"], df.assign(S=[1, 2, 3]), "Повторная очистка", 1)
    assert reopened.list_reports(p["id"], d["id"])[0]["stale"]
    with pytest.raises(ConflictError):
        reopened.add_report(p["id"], d["id"], 1, report)
    reopened.delete_report(p["id"], d["id"], ident)
    assert reopened.list_reports(p["id"], d["id"]) == []


def test_presets_survive_reopen_and_mark_stale(tmp_path):
    st, p, d, df = fixture_project(tmp_path)
    svc = ResearchManager(st)
    ident = svc.save_preset(p["id"], d["id"], "Тест связи", {"columns": ["Возраст", "S"], "roles": {"S": "continuous"}}, 1)
    assert ResearchManager(ProjectStorage(tmp_path)).list_presets(p["id"], d["id"])[0]["id"] == ident
    st.commit_dataset(p["id"], d["id"], df, "Сохранение новой версии", 1)
    assert svc.list_presets(p["id"], d["id"])[0]["stale"]
    svc.delete_preset(p["id"], d["id"], ident)
    assert svc.list_presets(p["id"], d["id"]) == []


def test_reject_bad_result_objects_and_bad_scopes(tmp_path):
    st, p, d, df = fixture_project(tmp_path)
    svc = ResearchManager(st)
    with pytest.raises(TypeError):
        svc.add_report(p["id"], d["id"], 1, {"title": "Плохой график", "fig": object()})
    with pytest.raises(ValueError):
        svc.add_report(p["id"], d["id"], 1, {"title": "  ", "fig": None})
    with pytest.raises(ValueError):
        svc.save_preset(p["id"], d["id"], " ", {}, 1)
    with pytest.raises(ValueError):
        svc.save_group(p["id"], d["id"], {"name": "X", "invalid": float("nan")}, 1)
    other = st.create_project("Other")
    with pytest.raises(KeyError):
        svc.list_reports(other["id"], d["id"])
    with pytest.raises(KeyError):
        svc.list_presets(other["id"], d["id"])


def test_upgrade_previous_sqlite_schema(tmp_path):
    st, p, d, df = fixture_project(tmp_path)
    with st._conn() as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE name='research_groups'").fetchone() is None
    svc = ResearchManager(st)
    assert svc.list_reports(p["id"], d["id"]) == []
    with st._conn() as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE name='research_groups'").fetchone() is not None
