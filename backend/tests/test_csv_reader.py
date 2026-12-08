"""Строковые идентификаторы нельзя разрушать неявной конверсией в число."""
import pandas as pd
from core.csv_reader import read_csv_preserve_leading_zeros


def test_csv_preserves_id_zero_prefix_and_regular_numbers():
    raw = 'patient_id;visit;age;S\n001;A;20;1.5\n1;A;40;2.5\n002;B;30;3.5\n'.encode('utf-8')
    df = read_csv_preserve_leading_zeros(raw, 'utf-8')
    assert df['patient_id'].tolist() == ['001', '1', '002']
    assert pd.api.types.is_numeric_dtype(df['age'])
    assert df['S'].mean() == 2.5


def test_csv_without_zero_prefix_keeps_inferred_numeric():
    raw = b'x,y\n1,2.5\n2,3.5\n'
    df = read_csv_preserve_leading_zeros(raw, 'utf-8')
    assert pd.api.types.is_integer_dtype(df['x'])
    assert pd.api.types.is_float_dtype(df['y'])
