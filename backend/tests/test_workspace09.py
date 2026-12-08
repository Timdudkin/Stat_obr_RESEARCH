"""Workspace 0.9: 3+ визита, полные блоки, воспроизводимость и связи исследований."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from core.identity_manager import IdentityManager
from core.longitudinal import paired_visit_analysis
from core.project_storage import ConflictError, ProjectStorage
from core.repeated_visits import (_holm_adjust, normalized_repeated_plan,
                                 repeated_visit_analysis)
from core.repeated_visits_manager import RepeatedVisitsManager
from core.study_manager import StudyManager
from core.workspace_backup import WorkspaceArchive


def make_case(tmp_path, patients=12, visits=4):
    store = ProjectStorage(tmp_path / "projects")
    project = store.create_project("Три и более визита")["id"]
    records = []
    for pid in range(patients):
        for v in range(visits):
            records.append({"patient": f"P-{pid:03d}", "visit": f"V{v+1}",
                            "measurement": f"test-{pid}",
                            "score": float(20 + pid*.3 + v*.4 + (pid % 4)*v*.22),
                            "other": "safe"})
    frame = pd.DataFrame(records)
    ds = store.add_dataset(project, 'multi.csv', frame.to_csv(index=False).encode(), frame)['id']
    schema = {"patient": ["patient"], "visit": ["visit"], "measurement": ["measurement"]}
    IdentityManager(store).save(project, ds, schema, 1)
    plan = {"outcome": "score", "visits": [[f"V{i+1}"] for i in range(visits)],
            "method": "friedman", "posthoc": True}
    return store, project, ds, frame, schema, plan


def test_friedman_scipy_and_kendall_w(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    result = repeated_visit_analysis(df, spec, plan)
    pivot = df.pivot(index="patient", columns="visit", values="score")
    expected = stats.friedmanchisquare(*(pivot[f"V{i+1}"] for i in range(4)))
    assert result["p"] == pytest.approx(expected.pvalue)
    assert result["statistic"] == pytest.approx(expected.statistic)
    assert result["kendall_w"] == pytest.approx(expected.statistic / (12 * 3))
    assert result["n_complete_patients"] == 12
    assert result["n_visits"] == 4
    assert len(result["posthoc"]) == 6
    assert all(pair["p_holm"] >= pair["p_raw"] for pair in result["posthoc"])
    assert "P-001" not in json.dumps(result)


def test_pairwise_holm_matches_statsmodels_if_installed(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    result = repeated_visit_analysis(df, spec, plan)
    pivot = df.pivot(index="patient", columns="visit", values="score")
    for pair in result["posthoc"]:
        a, b = pair["first_visit"][0], pair["second_visit"][0]
        expected = stats.wilcoxon(pivot[b] - pivot[a], method=pair['p_method'])
        assert pair["p_raw"] == pytest.approx(expected.pvalue)
    assert _holm_adjust([0.01, 0.03, 0.001]) == pytest.approx([0.02, 0.03, 0.003])


def test_row_order_does_not_change_statistics(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    expected = repeated_visit_analysis(df, spec, plan)
    shuffled = repeated_visit_analysis(df.sample(frac=1, random_state=99).reset_index(drop=True), spec, plan)
    for name in ["p", "statistic", "kendall_w", "n_complete_patients"]:
        assert shuffled[name] == pytest.approx(expected[name])
    assert shuffled["posthoc"] == expected["posthoc"]


def test_incomplete_visits_not_used(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    df = df[~((df.patient == "P-000") & (df.visit == "V4"))].copy()
    df.loc[(df.patient == "P-001") & (df.visit == "V3"), 'score'] = np.nan
    result = repeated_visit_analysis(df, spec, plan)
    assert result["n_complete_patients"] == 10
    assert result["n_incomplete_visits"] == 1
    assert result["n_missing_outcome"] == 1
    assert result["n_selected_rows"] == 47
    assert any("Исключены" in w for w in result["warnings"])


def test_many_extra_visits_are_ignored(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    plan['visits'] = plan['visits'][:3]
    result = repeated_visit_analysis(df, spec, plan)
    assert result["n_selected_rows"] == 12 * 3
    assert result["n_visits"] == 3
    assert len(result["posthoc"]) == 3


def test_duplicate_same_patient_visit_fails(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    extra = df.iloc[[0]].copy()
    extra['measurement'] = 'another-measurement'
    df = pd.concat([df, extra], ignore_index=True)
    with pytest.raises(ValueError, match="повторных записей"):
        repeated_visit_analysis(df, spec, plan)


def test_nonnumeric_selected_visits_fail(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    df['score'] = df['score'].astype(object)
    df.loc[3, "score"] = 'не число'
    with pytest.raises(ValueError, match="некорректных"):
        repeated_visit_analysis(df, spec, plan)


def test_nonnumeric_unselected_visits_do_not_block(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    plan['visits'] = plan['visits'][:3]
    df['score'] = df['score'].astype(object)
    df.loc[df.visit == 'V4', 'score'] = 'не число'
    assert repeated_visit_analysis(df, spec, plan)['n_complete_patients'] == 12


@pytest.mark.parametrize('bad', [
    {'visits': [['V1'], ['V2']]},
    {'visits': [['V1'], ['V2'], ['V2']]},
    {'visits': [['V1'], ['V2'], ['BAD']]},
    {'visits': [['V1'], ['V2'], 'V3']},
    {'visits': [['V1'], ['V2'], ['V3'], ['V4'], ['V5']]},
    {'outcome': 'patient'},
    {'outcome': 'unknown'},
    {'method': 'auto'},
    {'posthoc': 'yes'},
])
def test_invalid_plan_rejected(tmp_path, bad):
    _, _, _, df, spec, plan = make_case(tmp_path)
    with pytest.raises((ValueError, TypeError)):
        normalized_repeated_plan(df, spec, {**plan, **bad})


def test_small_complete_case_sample_fails(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    df = df[df.patient.isin(['P-000', 'P-001'])].copy()
    with pytest.raises(ValueError, match='минимум 3'):
        repeated_visit_analysis(df, spec, plan)


def test_degenerate_all_visits_same_fails(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    df['score'] = df['patient'].str[2:].astype(int) + 10
    with pytest.raises(ValueError, match='вырожден'):
        repeated_visit_analysis(df, spec, plan)


def test_no_posthoc_when_disabled(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    plan['posthoc'] = False
    result = repeated_visit_analysis(df, spec, plan)
    assert result['posthoc'] == []


def test_replay_on_old_version_and_stale_flag(tmp_path):
    store, p, d, df, spec, plan = make_case(tmp_path)
    mgr = RepeatedVisitsManager(store)
    rid = mgr.save(p, d, 1, plan)
    assert mgr.replay(p, d, rid)['reproduced']
    changed = df.copy()
    changed.loc[0, 'score'] += 3
    store.commit_dataset(p, d, changed, 'edit score', expected_version=1)
    assert mgr.list(p, d)[0]['stale']
    assert mgr.replay(p, d, rid)['reproduced']
    with pytest.raises(ConflictError):
        mgr.save(p, d, 1, plan)


def test_schema_changed_marks_stale_without_losing_snapshot(tmp_path):
    store, p, d, df, spec, plan = make_case(tmp_path)
    mgr = RepeatedVisitsManager(store)
    rid = mgr.save(p, d, 1, plan)
    IdentityManager(store).save(p, d, {"patient": ['patient'], "visit": ['visit'], "measurement": []}, 1)
    assert mgr.list(p, d)[0]['identity_changed']
    assert mgr.replay(p, d, rid)['reproduced']


def test_detect_tampered_posthoc_not_only_main_p(tmp_path):
    store, p, d, df, spec, plan = make_case(tmp_path)
    mgr = RepeatedVisitsManager(store)
    rid = mgr.save(p, d, 1, plan)
    with store._conn() as db:
        saved = json.loads(db.execute("SELECT result_json FROM repeated_visits_runs WHERE id=?", (rid,)).fetchone()[0])
        saved['posthoc'][0]['p_holm'] = 0.001
        db.execute("UPDATE repeated_visits_runs SET result_json=? WHERE id=?", (json.dumps(saved), rid))
    assert mgr.replay(p, d, rid)['reproduced'] is False


def test_project_isolation(tmp_path):
    store, p, d, df, spec, plan = make_case(tmp_path)
    mgr = RepeatedVisitsManager(store)
    rid = mgr.save(p, d, 1, plan)
    other = store.create_project('different')['id']
    with pytest.raises(KeyError):
        mgr.list(other, d)
    with pytest.raises(KeyError):
        mgr.replay(other, d, rid)


def test_study_links_repeated_runs_and_checks_staleness(tmp_path):
    store, p, d, df, spec, plan = make_case(tmp_path)
    mgr = RepeatedVisitsManager(store)
    rid = mgr.save(p, d, 1, plan)
    studies = StudyManager(store)
    study_id = studies.save(p, d, 1, {
        'name': 'Динамика', 'question': 'Менялся ли показатель?',
        'design': 'repeated', 'repeated_ids': [rid],
    })
    study = next(x for x in studies.list(p, d) if x['id'] == study_id)
    assert study['spec']['repeated_ids'] == [rid]
    assert not study['stale']
    store.commit_dataset(p, d, df.copy(), 'next version', expected_version=1)
    assert next(x for x in studies.list(p, d) if x['id'] == study_id)['stale']


def test_study_does_not_allow_foreign_run(tmp_path):
    store, p, d, df, spec, plan = make_case(tmp_path)
    new_project = store.create_project('other')['id']
    new_ds = store.add_dataset(new_project, 'other.csv', df.to_csv(index=False).encode(), df)['id']
    IdentityManager(store).save(new_project, new_ds, spec, 1)
    rid = RepeatedVisitsManager(store).save(new_project, new_ds, 1, plan)
    with pytest.raises(ValueError, match='не найден'):
        StudyManager(store).save(p, d, 1, {'name':'A', 'question':'B',
                                            'design':'repeated', 'repeated_ids':[rid]})


def test_backup_restore_preserves_analysis_and_study(tmp_path):
    store, p, d, df, spec, plan = make_case(tmp_path)
    rid = RepeatedVisitsManager(store).save(p, d, 1, plan)
    studies = StudyManager(store)
    study = studies.save(p, d, 1, {'name': 'Динамика', 'question': 'Как меняется?',
                                  'design': 'repeated', 'repeated_ids': [rid]})
    archive = tmp_path / 'full.zip'
    WorkspaceArchive(store).create(archive)
    destination = tmp_path / 'restored'
    WorkspaceArchive.restore(archive, destination)
    restored = ProjectStorage(destination)
    assert RepeatedVisitsManager(restored).replay(p, d, rid)['reproduced']
    assert StudyManager(restored).list(p, d)[0]['id'] == study


def test_legacy_paired_run_still_works(tmp_path):
    store, p, d, df, spec, plan = make_case(tmp_path)
    paired = {'baseline': ['V1'], 'followup':['V2'], 'outcome':'score', 'method':'paired_t'}
    assert paired_visit_analysis(df, spec, paired)['n_complete_pairs'] == 12


def test_binary_outcome_rejected(tmp_path):
    _, _, _, df, spec, plan = make_case(tmp_path)
    df['score'] = (df['visit'] == 'V1').astype(int)
    with pytest.raises(ValueError, match='Кохрана'):
        repeated_visit_analysis(df, spec, plan)
