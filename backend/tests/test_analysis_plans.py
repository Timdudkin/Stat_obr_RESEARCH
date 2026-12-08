"""Сохранение сценария: параметры фильтра и статистики, повторный расчёт."""
import pandas as pd
import pytest

from core.analysis_plans import normalized_plan, run_analysis_plan, filtered_frame
from core.project_storage import ProjectStorage
from core.research_manager import ResearchManager


def test_paired_plan_persist_and_replay(tmp_path):
    df = pd.DataFrame({"Patient": ["01", "02", "03", "04", "05", "06"],
                       "Before": [2., 3., 5., 7., 9., 13.],
                       "After": [3., 5., 6., 8., 11., 14.]})
    s = ProjectStorage(tmp_path)
    p = s.create_project("Парные измерения")
    d = s.add_dataset(p["id"], "paired.csv", df.to_csv(index=False).encode(), df)
    plan = {"columns": ["Before", "After"],
            "roles": {"Before": "continuous", "After": "continuous"},
            "row_filter": {"mode": "rows", "rows": [0, 1, 2, 3, 4]},
            "paired": True, "chart": None}
    stored = normalized_plan(plan, df)
    research = ResearchManager(s)
    pid = research.save_preset(p["id"], d["id"], "До и после", stored, 1)
    loaded = ResearchManager(ProjectStorage(tmp_path)).list_presets(p["id"], d["id"])[0]
    assert loaded["id"] == pid and not loaded["stale"]
    assert loaded["spec"]["paired"] is True
    assert loaded["spec"]["row_filter"]["rows"] == [0, 1, 2, 3, 4]
    result = run_analysis_plan(s.load_dataset(p["id"], d["id"]), loaded["spec"])
    assert result["n"] == 5
    assert result["result"].n == 5
    s.commit_dataset(p["id"], d["id"], df, "Новая версия", 1)
    assert research.list_presets(p["id"], d["id"])[0]["stale"]


def test_filter_numeric_category_and_graph_replay():
    df = pd.DataFrame({"Group": ["A", "B", "A", "B", "A", "A", "B", "B"],
                       "X": [1., 2., 3., 4., 5., 6., 7., 8.],
                       "Y": [2.1, 3.5, 6.2, 8.0, 10.2, 13., 14., 16.]})
    plan = {"columns": ["X", "Y"], "roles": {"X": "continuous", "Y": "continuous"},
            "row_filter": {"mode": "range", "column": "X", "lower": 2, "upper": 8},
            "paired": False, "chart": "scatter"}
    result = run_analysis_plan(df, plan)
    assert result["n"] == 7 and result["figure"] is not None
    assert len(filtered_frame(df, {"mode": "values", "column": "Group", "values": ["A"]})) == 4
    assert result["result"].n == 7


def test_plan_reject_invalid_or_stale_parameters():
    df = pd.DataFrame({"X": [1, 2, 3], "Y": [4., 5., 6.]})
    with pytest.raises(ValueError):
        normalized_plan({"columns": ["missing"], "row_filter": {"mode": "all"}}, df)
    with pytest.raises(ValueError):
        normalized_plan({"columns": ["X"], "row_filter": {"mode": "rows", "rows": [1, 9]}}, df)
    with pytest.raises(ValueError):
        normalized_plan({"columns": ["X"], "row_filter": {"mode": "range", "column": "X", "lower": 2, "upper": 1}}, df)
    with pytest.raises(ValueError):
        run_analysis_plan(df, {"columns": ["X"], "paired": True})
    with pytest.raises(ValueError):
        run_analysis_plan(df, {"columns": ["X", "Y"], "roles": {"X": "continuous", "Y": "continuous"},
                               "row_filter": {"mode": "rows", "rows": [0]}, "paired": False})


def test_report_replay_provenance_and_legacy_format(tmp_path):
    from core.research_manager import _deserialize_item, _serialize_item
    df = pd.DataFrame({"X": [1., 2., 3., 4., 5., 6.], "Y": [2., 4., 6., 8., 10., 12.]})
    s = ProjectStorage(tmp_path)
    p = s.create_project("Воспроизводимость")
    d = s.add_dataset(p["id"], "data.csv", df.to_csv(index=False).encode(), df)
    plan = normalized_plan({"columns": ["X", "Y"], "roles": {"X": "continuous", "Y": "continuous"},
                            "row_filter": {"mode": "all"}, "paired": False, "chart": "scatter"}, df)
    initial = run_analysis_plan(df, plan)
    record = {"title": "Тест", "text": "Связь показателей", "fig": initial["figure"],
              "analysis_spec": plan, "result_summary": {"method": initial["result"].name,
                  "n": int(initial["result"].n), "p": float(initial["result"].p)}}
    saved = ResearchManager(s)
    saved.add_report(p["id"], d["id"], 1, record)
    found = ResearchManager(ProjectStorage(tmp_path)).list_reports(p["id"], d["id"], with_contents=True)[0]
    repeated = run_analysis_plan(s.load_dataset(p["id"], d["id"], found["source_version"]), found["analysis_spec"])
    assert repeated["result"].p == pytest.approx(found["result_summary"]["p"])
    legacy = _deserialize_item(_serialize_item({"title": "Старый", "text": "Без плана"}))
    assert legacy["analysis_spec"] is None and legacy["result_summary"] is None


def test_filter_ranges_and_missing_categories_rejected():
    df = pd.DataFrame({"X": [1, 2, 3, 4], "Category": ["A", "B", "A", "B"]})
    with pytest.raises(ValueError, match="пределы"):
        normalized_plan({"columns": ["X"], "row_filter": {"mode": "range", "column": "X", "lower": 0, "upper": 10}}, df)
    with pytest.raises(ValueError, match="целые"):
        normalized_plan({"columns": ["X"], "row_filter": {"mode": "range", "column": "X", "lower": 1.1, "upper": 3}}, df)
    with pytest.raises(ValueError, match="отсутствующие"):
        normalized_plan({"columns": ["X"], "row_filter": {"mode": "values", "column": "Category", "values": ["C"]}}, df)
    with pytest.raises(ValueError, match="уровень"):
        normalized_plan({"columns": ["X"], "alpha": 0.01}, df)
