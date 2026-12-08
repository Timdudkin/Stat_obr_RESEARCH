"""Интеграционная проверка реальной Parquet-ветки, когда установлен pyarrow."""
import pandas as pd
import pytest

pytest.importorskip('pyarrow', reason='В среде сборки отсутствует pyarrow')

from core.project_storage import ProjectStorage
from core.workspace_health import WorkspaceDoctor


def test_parquet_versions_and_integrity(tmp_path):
    store = ProjectStorage(tmp_path / 'workspace')
    pid = store.create_project('Parquet QA')['id']
    df = pd.DataFrame({'id': ['001', '002'], 'x': [1.5, 2.5]})
    ds = store.add_dataset(pid, 'example.csv', df.to_csv(index=False).encode(), df)['id']
    assert store.list_versions(pid, ds)[0]['format'] == 'parquet'
    assert store.load_dataset(pid, ds).equals(df)
    assert WorkspaceDoctor(store).check(deep=True)['ok']
