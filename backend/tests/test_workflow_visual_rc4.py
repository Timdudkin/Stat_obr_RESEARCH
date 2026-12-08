"""Проверка логики нового интерфейса без необходимости запускать Streamlit."""

import pandas as pd
import pytest

from ui.view_models import PAGE_SIZES, review_metrics, study_links, table_window


def test_paginate_from_original_positions_not_dataframe_index():
    frame = pd.DataFrame({'ФИО': ['Иванов', 'Сидоров', 'Иванова', 'Петров'],
                          'Число': [1, 2, 3, 4]}, index=[500, 20, 500, 80])
    window = table_window(frame, column='ФИО', query='ИВАН', page=1, size=25)
    assert window.positions == (0, 2)
    assert window.frame['№ исходной строки'].tolist() == [1, 3]
    assert frame.index.tolist() == [500, 20, 500, 80]


def test_query_is_literal_not_regular_expression():
    frame = pd.DataFrame({'Код': ['A.01', 'A301', 'a.01', None]})
    result = table_window(frame, query='a.0', size=25)
    assert result.positions == (0, 2)


def test_search_across_multiple_columns_and_missing_values():
    frame = pd.DataFrame({'Группа':['Контроль',None,'Опыт'], 'Имя':['Первый', 'СОРОК', 'Третий']})
    result = table_window(frame, query='сорок', size=25)
    assert result.positions == (1,)


def test_page_limits_not_mutating_original_frame():
    frame = pd.DataFrame({'x': range(61)})
    win = table_window(frame, page=2, size=50)
    assert len(win.frame) == 11
    assert win.pages == 2
    assert win.positions[0] == 50
    assert win.frame.iloc[0]['№ исходной строки'] == 51
    assert len(frame) == 61 and '№ исходной строки' not in frame


def test_page_out_of_range_clamped_and_empty_result():
    frame = pd.DataFrame({'x':['abc']})
    assert table_window(frame, page=80, size=25).page == 1
    empty = table_window(frame, query='не встречается', size=25)
    assert empty.total == 0 and not empty.positions and empty.pages == 1


@pytest.mark.parametrize('page,size,column',[(0,25,None),(1,30,None),(1,25,'нет')])
def test_reject_invalid_window_params(page,size,column):
    with pytest.raises(ValueError):
        table_window(pd.DataFrame({'x':[1]}), page=page, size=size, column=column)


def test_review_ui_is_summary_only_and_detects_bad_1_to_1():
    decisions = [
        {'left':1,'right':1,'decision':'approved'},
        {'left':1,'right':2,'decision':'approved'},
        {'left':2,'right':2,'decision':'rejected'},
    ]
    summary = review_metrics(decisions, 6)
    assert summary == {'approved':2,'rejected':1,'unreviewed':3,
                       'conflicting_left':1,'conflicting_right':0}
    assert len(decisions) == 3


def test_no_implicit_matching_approvals():
    assert review_metrics([],5)['unreviewed'] == 5
    with pytest.raises(ValueError):
        review_metrics([{'left':1,'right':1,'decision':'approved'}],0)


def test_study_counts_all_result_kinds_without_modifying_spec():
    spec={'group_ids':['g1'], 'preset_ids':['p1','p2'], 'report_ids':['r1'],
          'longitudinal_ids':['l1'], 'repeated_ids':['m1']}
    assert study_links(spec) == {'groups':1,'plans':2,'results':3}
    assert study_links({}) == {'groups':0,'plans':0,'results':0}
    assert spec['group_ids'] == ['g1']


def test_real_ui_uses_window_and_stage_logic():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1] / 'ui'
    editor=(root/'cell_editor.py').read_text(encoding='utf-8')
    matching=(root/'project_matching.py').read_text(encoding='utf-8')
    study=(root/'studies.py').read_text(encoding='utf-8')
    assert 'table_window(' in editor and 'editor.prepare(' in editor and 'editor.apply(' in editor
    assert 'review_metrics(' in matching and 'matching.preview(' in matching
    assert 'matching.commit(' in matching
    assert 'tab_editor, tab_library = st.tabs(' in study and 'studies.save(' in study
