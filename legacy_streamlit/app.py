"""Единая точка входа Streamlit: маршруты проекта и подключённый старый анализ.

Запуск: streamlit run app.py
Сам Streamlit не управляет постоянным состоянием: ProjectStorage расположен вне UI.
"""
import os
from pathlib import Path
import streamlit as st
st.set_page_config(page_title="Stat_obr · Research Lab", page_icon="🔬", layout="wide")
import pandas as pd

from core.project_storage import ConflictError, ProjectStorage
from core.project_manager import ProjectManager
from core.dataset_manager import DatasetManager
from core.operation_manager import OperationManager
from core.research_manager import ResearchManager
from core.identity_manager import IdentityManager
from core.project_matching import ProjectMatching
from core.study_manager import StudyManager
from core.row_lineage import RowLineage
from core.cell_editor import ControlledCellEditor
from core.longitudinal_manager import LongitudinalManager
from core.repeated_visits_manager import RepeatedVisitsManager
from ui.projects import render_project_home
from ui.workbench import read_bytes, render_workbench
from ui.navigation import render_navigation
from ui.dashboard import render_dashboard
from ui.theme import inject_theme


ROOT = Path(__file__).resolve().parent
# Позволяет испытать приложение в изолированном каталоге БЕЗ риска
# изменить реальные проекты. При обычном запуске используется ./projects.
WORKSPACE_ROOT = Path(os.environ.get("STOBR_PROJECTS_DIR", str(ROOT / "projects"))).expanduser().resolve()
storage = ProjectStorage(WORKSPACE_ROOT)
manager = ProjectManager(storage)
datasets = DatasetManager(storage)
operations = OperationManager(storage)
research = ResearchManager(storage)
identities = IdentityManager(storage)
matching = ProjectMatching(storage)
studies = StudyManager(storage)
lineage = RowLineage(storage)
cell_editor = ControlledCellEditor(storage)
longitudinal = LongitudinalManager(storage)
repeated = RepeatedVisitsManager(storage)
state = st.session_state
inject_theme()

project_id = state.get("selected_project_id")
if project_id is None:
    selected = render_project_home(manager)
    if selected:
        state["selected_project_id"] = selected
        st.rerun()
    st.stop()

try:
    project = storage.get_project(project_id)
except (KeyError, ValueError):
    st.error("Выбранный проект отсутствует или недоступен.")
    if st.button("Вернуться к проектам"):
        state.pop("selected_project_id", None)
        st.rerun()
    st.stop()

page = render_navigation(project_id, project["name"])
with st.sidebar.expander("Добавить таблицы", expanded=False):
    files = st.file_uploader(
        "Excel, CSV или JSON", type=["xlsx", "xls", "csv", "json"],
        accept_multiple_files=True, key=f"upload_{project_id}",
    )
    if st.button("Добавить выбранные файлы", disabled=not files, key=f"upload_button_{project_id}"):
        added, errors = [], []
        for upload in files:
            try:
                raw = upload.getvalue()
                frame = read_bytes(upload.name, raw)
                result = datasets.register(project_id, upload.name, raw, frame)
                added.append(result["name"])
            except Exception as exc:
                errors.append(f"{upload.name}: {exc}")
        if added:
            state[f"imported_{project_id}"] = f"Добавлено таблиц: {len(added)}"
        if errors:
            state[f"import_errors_{project_id}"] = errors
        st.rerun()

if note := state.pop(f"imported_{project_id}", None):
    st.success(note)
for error in state.pop(f"import_errors_{project_id}", []):
    st.error(error)

all_datasets = datasets.storage.list_datasets(project_id)
by_id = {x["id"]: x for x in all_datasets}
selected_dataset = None
if all_datasets:
    selected_dataset = st.sidebar.selectbox(
        "Текущий набор данных", options=list(by_id),
        format_func=lambda dataset_id: f"{by_id[dataset_id]['name']} (v{by_id[dataset_id]['current_version']})",
        key=f"dataset_selector_{project_id}",
    )

if page == "Обзор":
    render_dashboard(storage, research, studies, project, all_datasets, selected_dataset)

elif page == "Целостность и резервные копии":
    from ui.workspace_health import render_workspace_health
    render_workspace_health(storage, WORKSPACE_ROOT.parent / "backups")

elif page == "Рабочий стол":
    if selected_dataset is None:
        st.info("Добавьте таблицу и выберите её в боковой панели.")
    else:
        try:
            render_workbench(storage, project_id, selected_dataset, research)
        except ConflictError as exc:
            st.warning(f"Конфликт изменений: {exc}. Обновите страницу перед продолжением работы.")

elif page == "Редактор ячеек":
    if selected_dataset is None:
        st.info("Выберите набор данных.")
    else:
        from ui.cell_editor import render_cell_editor
        render_cell_editor(cell_editor, project_id, selected_dataset)

elif page == "Исследовательские материалы":
    st.title("Материалы исследования")
    if selected_dataset is None:
        st.info("Выберите набор данных.")
    else:
        from ui.research import render_research_overview
        render_research_overview(research, project_id, selected_dataset)

elif page == "Группы по ID":
    if selected_dataset is None:
        st.info("Выберите набор данных")
    else:
        from ui.fixed_groups import render_fixed_groups
        render_fixed_groups(research, identities, project_id, selected_dataset)

elif page == "Объединение в проекте":
    from ui.project_matching import render_project_matching
    render_project_matching(matching, project_id)

elif page == "Исследования":
    if selected_dataset is None:
        st.info("Выберите набор данных")
    else:
        from ui.studies import render_studies
        render_studies(studies, research, project_id, selected_dataset)

elif page == "Идентификаторы":
    if selected_dataset is None:
        st.info("Выберите набор данных.")
    else:
        from ui.identities import render_identities
        render_identities(identities, project_id, selected_dataset)

elif page == "Повторные измерения":
    if selected_dataset is None:
        st.info("Выберите набор данных")
    else:
        from ui.longitudinal import render_longitudinal
        render_longitudinal(longitudinal, project_id, selected_dataset)

elif page == "Три и более визита":
    if selected_dataset is None:
        st.info("Выберите набор данных")
    else:
        from ui.repeated_visits import render_repeated_visits
        render_repeated_visits(repeated, project_id, selected_dataset)

elif page == "Происхождение строк":
    st.title('Происхождение строк')
    st.caption('Внутренний UUID отслеживает неизменённую уникальную строку; '
               'это НЕ подтверждённый идентификатор пациента или измерения.')
    if selected_dataset is None:
        st.info('Выберите таблицу проекта.')
    else:
        current=storage.get_dataset(project_id,selected_dataset)['current_version']
        selected_version=st.selectbox('Версия данных',list(range(1,current+1))[::-1])
        try:
            rows=lineage.snapshot(project_id,selected_dataset,selected_version)
            counts=pd.Series([r['status'] for r in rows]).value_counts() if rows else pd.Series(dtype=int)
            st.write('Строк:',len(rows),'· Уникально перенесено:',int(counts.get('preserved',0)),
                     '· Неоднозначные дубликаты:',int(counts.get('duplicate_ambiguous',0)))
            st.dataframe(pd.DataFrame([{'Строка':r['row_position']+1,'UUID строки':r['row_id'],
                                       'Статус':r['status']} for r in rows[:250]]),hide_index=True)
            if len(rows)>250:
                st.caption('Показаны первые 250 строк.')
            if selected_version>1:
                diff=lineage.compare(project_id,selected_dataset,selected_version-1,selected_version)
                st.subheader('Сравнение с предыдущей версией')
                st.json(diff)
        except (ValueError,KeyError,IOError) as exc:
            st.error(str(exc))

elif page == "История версий":
    st.title("История версий и восстановление")
    if selected_dataset is None:
        st.info("Сначала добавьте набор данных.")
    else:
        versions = storage.list_versions(project_id, selected_dataset)
        st.dataframe(pd.DataFrame([{
            "Версия": v["number"], "Дата": v["created_at"],
            "Строк": v["rows"], "Столбцов": v["cols"],
            "Действие": v["operation"]
        } for v in versions]), hide_index=True)
        current = storage.get_dataset(project_id, selected_dataset)["current_version"]
        chosen = st.selectbox("Версия для просмотра", [v["number"] for v in versions])
        frame = storage.load_dataset(project_id, selected_dataset, chosen)
        st.dataframe(frame.head(100))
        st.caption(f"Предпросмотр: максимум 100 строк. Активная версия — {current}.")
        if chosen != current:
            confirm = st.checkbox("Подтверждаю создание новой версии из выбранного снимка")
            if st.button("Восстановить как новую версию", disabled=not confirm):
                try:
                    operations.restore(project_id, selected_dataset, chosen, current)
                    state.pop("workspace_active_dataset", None)
                    st.rerun()
                except ConflictError as exc:
                    st.error(str(exc))
