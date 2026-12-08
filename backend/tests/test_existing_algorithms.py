"""Минимальные защитные тесты прежних алгоритмов; не заменяют верификацию статистики."""
import pandas as pd
import numpy as np
import pytest
from modules.group_builder import parse_rows, condition_mask
from modules.duplicate_matching import group_duplicates, fuzzy_duplicates
from modules.table_matching import name_similarity, validate_pairs
from modules.stats_tests import adjust_pvalues


def test_group_row_numbers_are_one_based():
    indexes, invalid = parse_rows('1-3, 5', total=5)
    assert indexes == {0, 1, 2, 4}
    assert invalid == []


def test_missing_not_equal_zero():
    df = pd.DataFrame({'x': [0, '', None, '1']})
    mask = condition_mask(df, {'column':'x','operator':'missing'})
    assert mask.tolist() == [False, True, True, False]


def test_duplicate_and_name_safety():
    df = pd.DataFrame({'ФИО':['Иванов Иван', 'Иванов Иван', 'Петров Пётр']})
    assert len(group_duplicates(df, ['ФИО'])) == 1
    assert name_similarity('Иванов Иван Иванович', 'Иванов И И') > 70
    with pytest.raises(ValueError):
        validate_pairs([(1, 1), (2, 1)], 2, 2)


def test_holm_multiple_comparison_adjustments():
    actual = adjust_pvalues([0.01, 0.02, 0.5], method='holm')
    np.testing.assert_allclose(actual, [0.03, 0.04, 0.5], atol=1e-12)
