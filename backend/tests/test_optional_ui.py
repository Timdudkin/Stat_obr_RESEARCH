"""Настоящие Streamlit AppTest-проверки. Выполняются, только если установлен Streamlit.

В RC2 они НЕ подменяются моками. Отсутствующая зависимость => честный skip.
"""
from pathlib import Path

import pytest

streamlit = pytest.importorskip('streamlit', reason='В среде сборки нет Streamlit')
from streamlit.testing.v1 import AppTest

from core.project_storage import ProjectStorage

APP = Path(__file__).resolve().parents[1] / 'app.py'


def test_empty_workspace_opens_without_errors(tmp_path, monkeypatch):
    monkeypatch.setenv('STOBR_PROJECTS_DIR', str(tmp_path / 'isolated_projects'))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception, [str(x.message) for x in app.exception]
    assert (tmp_path / 'isolated_projects' / 'workspace.sqlite3').exists()


def test_existing_project_dashboard_and_dataset_switch(tmp_path, monkeypatch):
    directory = tmp_path / 'isolated_projects'
    monkeypatch.setenv('STOBR_PROJECTS_DIR', str(directory))
    store = ProjectStorage(directory)
    project_id = store.create_project('Приёмочный тест')['id']
    app = AppTest.from_file(str(APP), default_timeout=30)
    app.session_state['selected_project_id'] = project_id
    app.run()
    assert not app.exception, [str(x.message) for x in app.exception]
    assert any('Приёмочный тест' in x.value for x in app.title)


def test_research_lab_sidebar_contains_six_sections(tmp_path, monkeypatch):
    monkeypatch.setenv('STOBR_PROJECTS_DIR', str(tmp_path / 'isolated_projects'))
    store = ProjectStorage(tmp_path / 'isolated_projects')
    project_id = store.create_project('Тест навигации')['id']
    app = AppTest.from_file(str(APP), default_timeout=30)
    app.session_state['selected_project_id'] = project_id
    app.run()
    assert not app.exception, [str(x.message) for x in app.exception]
    groups = [x for x in app.sidebar.radio if len(x.options) == 6]
    assert groups, 'Нет групповой навигации Research Lab'
    assert 'Исследования' in groups[0].options
    groups[0].set_value('Данные').run()
    assert not app.exception, [str(x.message) for x in app.exception]
    assert any('Рабочий стол' in x.options for x in app.sidebar.selectbox)
