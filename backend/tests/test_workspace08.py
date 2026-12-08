"""Проверки парного анализа визитов и версии Workspace 0.8."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from core.identity_manager import IdentityManager
from core.longitudinal import available_visits, normalized_paired_plan, paired_visit_analysis
from core.longitudinal_manager import LongitudinalManager
from core.project_storage import ConflictError, ProjectStorage
from core.workspace_backup import WorkspaceArchive


def sample(tmp_path, size=12):
    store = ProjectStorage(tmp_path / 'projects')
    project = store.create_project('Longitudinal')['id']
    rng = np.arange(size, dtype=float)
    before = (10 + rng * 0.5)
    after = before + (1 + (rng % 4) * 0.7)
    df = pd.DataFrame({'patient': [f'P-{i:02d}' for i in range(size)] * 2,
                       'visit': ['до'] * size + ['после'] * size,
                       'measurement': [f'M{i}' for i in range(size)] * 2,
                       'result': list(before) + list(after), 'sex': ['Ж', 'М'] * size})
    dataset = store.add_dataset(project, 'visits.csv', df.to_csv(index=False).encode(), df)['id']
    scheme = {'patient': ['patient'], 'visit': ['visit'], 'measurement': ['measurement']}
    im = IdentityManager(store)
    im.save(project, dataset, scheme, 1)
    plan = {'baseline': ['до'], 'followup': ['после'], 'outcome': 'result', 'method': 'paired_t'}
    return store, project, dataset, df, scheme, plan


def test_paired_t_matches_scipy_and_counts(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    result = paired_visit_analysis(df, scheme, plan)
    n = len(df) // 2
    expected = stats.ttest_rel(df['result'].to_numpy()[n:], df['result'].to_numpy()[:n])
    assert result['n_complete_pairs'] == n
    assert result['n_patients_selected'] == n
    assert result['p'] == pytest.approx(expected.pvalue)
    assert result['statistic'] == pytest.approx(expected.statistic)
    assert result['mean_change'] == pytest.approx(np.mean(df['result'].to_numpy()[n:] - df['result'].to_numpy()[:n]))
    assert result['cohen_dz'] > 0
    assert result['mean_change_ci95'][0] < result['mean_change'] < result['mean_change_ci95'][1]
    assert 'P-00' not in json.dumps(result)


def test_same_results_after_row_shuffle(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    a = paired_visit_analysis(df, scheme, plan)
    b = paired_visit_analysis(df.sample(frac=1, random_state=17).reset_index(drop=True), scheme, plan)
    for key in ['n_complete_pairs','p','mean_change','median_change','statistic']:
        assert a[key] == pytest.approx(b[key])


def test_wilcoxon_matches_scipy(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    plan['method'] = 'wilcoxon'
    result = paired_visit_analysis(df, scheme, plan)
    n = len(df) // 2
    expected = stats.wilcoxon(df['result'].to_numpy()[n:] - df['result'].to_numpy()[:n])
    assert result['p'] == pytest.approx(expected.pvalue)
    assert result['mean_change_ci95'] is None
    assert result['cohen_dz'] is None


def test_incomplete_pairs_and_missing_value_are_reported(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    df = df[~((df['patient'] == 'P-00') & (df['visit'] == 'после'))].copy()
    df = df[~((df['patient'] == 'P-01') & (df['visit'] == 'до'))].copy()
    df.loc[(df['patient'] == 'P-02') & (df['visit'] == 'после'), 'result'] = np.nan
    result = paired_visit_analysis(df, scheme, plan)
    assert result['n_complete_pairs'] == 9
    assert result['n_baseline_only'] == 1
    assert result['n_followup_only'] == 1
    assert result['n_missing_outcome'] == 1
    assert result['n_rows_selected'] == 22


def test_duplicate_per_patient_visit_is_blocked_even_when_measurements_unique(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    extra = df.iloc[[0]].copy()
    extra['measurement'] = 'M-different'
    df = pd.concat([df, extra], ignore_index=True)
    with pytest.raises(ValueError, match='повторных записей'):
        paired_visit_analysis(df, scheme, plan)


def test_no_patient_key_or_visit_key(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    with pytest.raises(ValueError):
        paired_visit_analysis(df, {'patient':['patient'], 'visit':[], 'measurement':[]}, plan)
    with pytest.raises(ValueError):
        paired_visit_analysis(df, {'patient':['absent'], 'visit':['visit']}, plan)


def test_invalid_visit_selection_or_method(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    for change in [{'baseline':['после']}, {'baseline':['нет']}, {'method':'auto'},
                   {'outcome':'patient'}, {'followup':['неизвестно']}, {'baseline':'до'}]:
        invalid = {**plan, **change}
        with pytest.raises((TypeError, ValueError)):
            normalized_paired_plan(df, scheme, invalid)


def test_malformed_numeric_blocked_and_commas_supported(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    df['result'] = df['result'].astype(str).str.replace('.', ',', regex=False)
    assert paired_visit_analysis(df, scheme, plan)['n_complete_pairs'] == 12
    df.loc[1, 'result'] = 'неизвестно'
    with pytest.raises(ValueError, match='некорректных чисел'):
        paired_visit_analysis(df, scheme, plan)


def test_small_sample_and_constant_difference_blocked(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    df = df[df['patient'].isin(['P-00', 'P-01'])]
    with pytest.raises(ValueError, match='Недостаточно полных пар'):
        paired_visit_analysis(df, scheme, plan)
    _, _, _, df, scheme, plan = sample(tmp_path)
    df.loc[df['visit'] == 'после', 'result'] = df.loc[df['visit'] == 'до', 'result'].to_numpy() + 1
    with pytest.raises(ValueError, match='постоянны'):
        paired_visit_analysis(df, scheme, plan)


def test_wilcoxon_zero_difference_is_descriptive(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    df.loc[df['visit'] == 'после', 'result'] = df.loc[df['visit'] == 'до', 'result'].to_numpy()
    plan['method'] = 'wilcoxon'
    r = paired_visit_analysis(df, scheme, plan)
    assert r['p'] == 1 and r['statistic'] == 0
    assert any('вырожден' in w for w in r['warnings'])


def test_composite_visit_works(tmp_path):
    _, _, _, df, scheme, plan = sample(tmp_path)
    df['site'] = ['A'] * len(df)
    scheme['visit'] = ['visit', 'site']
    plan['baseline'] = ['до', 'A']
    plan['followup'] = ['после', 'A']
    assert available_visits(df, scheme) == [['до','A'], ['после','A']]
    assert paired_visit_analysis(df, scheme, plan)['n_complete_pairs'] == 12


def test_manager_persists_and_replays_historical_version(tmp_path):
    s, p, d, df, scheme, plan = sample(tmp_path)
    lm = LongitudinalManager(s)
    rid = lm.save(p, d, 1, plan)
    assert lm.replay(p, d, rid)['reproduced']
    changed = df.copy()
    changed['result'] += 2
    s.commit_dataset(p, d, changed, 'values shifted', expected_version=1)
    assert lm.list(p, d)[0]['stale']
    assert lm.replay(p, d, rid)['reproduced']
    with pytest.raises(ConflictError):
        lm.save(p, d, 1, plan)
    reopened = LongitudinalManager(ProjectStorage(s.root))
    assert reopened.list(p, d)[0]['id'] == rid
    assert reopened.replay(p, d, rid)['reproduced']


def test_manager_rejects_foreign_project(tmp_path):
    s, p, d, _, _, plan = sample(tmp_path)
    lm = LongitudinalManager(s)
    new_p = s.create_project('Foreign')['id']
    with pytest.raises(KeyError):
        lm.list(new_p, d)
    with pytest.raises(KeyError):
        lm.save(new_p, d, 1, plan)
    rid = lm.save(p, d, 1, plan)
    with pytest.raises(KeyError):
        lm.replay(new_p, d, rid)


def test_manager_requires_current_verified_identity(tmp_path):
    s, p, d, df, _, plan = sample(tmp_path)
    lm = LongitudinalManager(s)
    s.commit_dataset(p, d, df, 'reimport', 1)
    with pytest.raises(ConflictError, match='ключ'):
        lm.preview(p, d, plan)
    with pytest.raises(ConflictError):
        lm.save(p, d, 2, plan)


def test_backup_restores_paired_studies(tmp_path):
    s, p, d, _, _, plan = sample(tmp_path)
    rid = LongitudinalManager(s).save(p, d, 1, plan)
    archive = tmp_path / 'backup.zip'
    WorkspaceArchive(s).create(archive)
    restored = tmp_path / 'restored'
    WorkspaceArchive.restore(archive, restored)
    reopened = LongitudinalManager(ProjectStorage(restored))
    assert reopened.list(p, d)[0]['id'] == rid
    assert reopened.replay(p, d, rid)['reproduced']


def test_tampered_saved_statistic_detected(tmp_path):
    s, p, d, _, _, plan = sample(tmp_path)
    lm = LongitudinalManager(s)
    rid = lm.save(p, d, 1, plan)
    with s._conn() as db:
        obj = json.loads(db.execute('SELECT result_json FROM longitudinal_runs WHERE id=?', (rid,)).fetchone()[0])
        obj['p'] = 0.000001
        db.execute('UPDATE longitudinal_runs SET result_json=? WHERE id=?', (json.dumps(obj), rid))
    assert not lm.replay(p, d, rid)['reproduced']


def test_saved_analysis_marked_stale_when_identity_schema_changed(tmp_path):
    s, p, d, df, scheme, plan = sample(tmp_path)
    lm = LongitudinalManager(s)
    rid = lm.save(p, d, 1, plan)
    # По-прежнему корректные проверенные ключи — но схема была явно пересмотрена.
    IdentityManager(s).save(p, d, {"patient": ["patient"], "visit": ["visit"], "measurement": []}, 1)
    items = lm.list(p, d)
    assert items[0]['id'] == rid
    assert items[0]['identity_changed'] and items[0]['stale']
    assert lm.replay(p, d, rid)['reproduced']  # вычисление по исторической схеме


def test_study_card_can_link_longitudinal_run_and_detect_schema_change(tmp_path):
    from core.study_manager import StudyManager
    s, p, d, df, _, plan = sample(tmp_path)
    lm = LongitudinalManager(s)
    run = lm.save(p, d, 1, plan)
    studies = StudyManager(s)
    spec = {'name': 'Повторные визиты', 'question': 'Изменился ли результат?',
            'design': 'repeated', 'longitudinal_ids': [run]}
    study_id = studies.save(p, d, 1, spec)
    saved = studies.list(p, d)[0]
    assert saved['id'] == study_id
    assert saved['spec']['longitudinal_ids'] == [run]
    assert not saved['stale']
    IdentityManager(s).save(p, d, {'patient':['patient'], 'visit':['visit'], 'measurement':[]}, 1)
    updated = studies.list(p, d)[0]
    assert updated['stale'] and updated['dependencies_changed']
    with pytest.raises(ValueError, match='устаревшие'):
        studies.save(p, d, 1, spec)


def test_study_card_disallows_other_dataset_run(tmp_path):
    from core.study_manager import StudyManager
    s, p, d, df, _, plan = sample(tmp_path)
    rid = LongitudinalManager(s).save(p, d, 1, plan)
    other = s.add_dataset(p, 'other.csv', df.to_csv(index=False).encode(), df)['id']
    with pytest.raises(ValueError):
        StudyManager(s).save(p, other, 1, {'name':'Чужая ссылка', 'question':'Проверка',
                                         'longitudinal_ids':[rid]})
