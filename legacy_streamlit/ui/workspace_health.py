"""Панель неразрушающей диагностики и резервного копирования проектов."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pandas as pd
import streamlit as st

from core.project_storage import ProjectStorage
from core.workspace_health import WorkspaceDoctor
from core.workspace_backup import WorkspaceArchive


def render_workspace_health(storage: ProjectStorage, backups_folder: Path) -> None:
    st.title('Целостность и резервные копии')
    st.caption('Проверка НЕ исправляет файлы и НЕ изменяет данные исследований.')
    deep = st.checkbox('Проверять также чтение и размеры всех версий таблиц', value=False,
                       help='При больших исследованиях может занять значительное время.')
    if st.button('🔎 Проверить рабочее пространство', type='primary'):
        try:
            st.session_state['workspace_health_report'] = WorkspaceDoctor(storage).check(deep=deep)
        except Exception as exc:
            st.error(f'Ошибка диагностики: {exc}')
    report = st.session_state.get('workspace_health_report')
    if report:
        stats = report['stats']
        st.markdown(f"**Проектов:** {stats['projects']} · **Таблиц:** {stats['datasets']} · "
                    f"**Версий:** {stats['versions']} · **Проверено файлов:** {stats['verified_files']}")
        if report['ok']:
            st.success('Критических нарушений не обнаружено.')
        else:
            st.error('Есть нарушения целостности. Не продолжайте редактирование до восстановления из копии.')
        if report['issues']:
            st.dataframe(pd.DataFrame(report['issues']), hide_index=True)
        else:
            st.caption('Предупреждений нет.')
    st.divider()
    st.subheader('Создать резервную копию всего Workspace')
    st.warning('ZIP **не зашифрован** и содержит ВСЕ проекты, исходные данные, историю и секреты псевдо-ID. '
               'Храните его в защищённом месте. Не публикуйте архив.')
    accepted = st.checkbox('Понимаю, что архив содержит конфиденциальные данные всех проектов',
                           key='backup_sensitive_ok')
    if st.button('Создать ZIP-копию', disabled=not accepted):
        try:
            backups_folder.mkdir(parents=True, exist_ok=True)
            filename = f"workspace_{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}.zip"
            destination = backups_folder / filename
            data = WorkspaceArchive(storage).create(destination)
            st.session_state['workspace_last_backup'] = data['path']
            st.success(f"Создана резервная копия ({data['projects']} проектов). "
                       f"Файл находится в {destination}")
        except (OSError, ValueError, RuntimeError) as exc:
            st.error(f'Не удалось создать архив: {exc}')
    path = st.session_state.get('workspace_last_backup')
    if path and Path(path).is_file():
        if Path(path).stat().st_size <= 50 * 1024 * 1024:
            st.download_button('📥 Скачать последнюю копию', data=Path(path).read_bytes(),
                               file_name=Path(path).name, mime='application/zip')
        else:
            st.info('Архив больше 50 МБ: скопируйте его из указанной папки вручную.')
    st.caption('Восстановление выполняется из командной строки **в новую пустую директорию**. '
               'Инструкция: docs/BACKUP_RECOVERY.md. Автоматического восстановления поверх текущих данных нет.')
