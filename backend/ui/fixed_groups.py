"""Создание и проверка фиксированных групп по уникальным проверенным ключам."""
from __future__ import annotations

import streamlit as st

from core.group_membership import freeze_group, verify_fixed_group, identity_frame
from core.project_storage import ConflictError


def render_fixed_groups(research, identities, project_id: str, dataset_id: str):
    ds = research.storage.get_dataset(project_id, dataset_id)
    version = ds["current_version"]
    st.title("Группы по устойчивым ID")
    st.caption(f"{ds['name']} · v{version}")
    st.info("Фиксация группы сохраняет идентификаторы отдельных наблюдений. "
            "Для этого должна существовать проверенная схема ID, уникальная для каждой строки. "
            "Позиция строки и похожее ФИО не считаются достаточным идентификатором.")
    items = research.list_groups(project_id, dataset_id)
    sources = [x for x in items if x['source_version'] == version and x['spec'].get('source') in ('rows','conditions','columns')]
    try:
        df, tier = identity_frame(identities, project_id, dataset_id)
        st.success(f"Ключи проверены, доступен уникальный уровень: {tier}; {len(df)} наблюдений")
        ready = True
    except (ConflictError, ValueError, RuntimeError) as exc:
        ready = False
        st.warning(str(exc))
    if ready and sources:
        options = {x['id']: x for x in sources}
        gid = st.selectbox("Группа для фиксации", list(options), format_func=lambda x: options[x]['spec']['name'])
        current = options[gid]
        try:
            frozen = freeze_group(identities, project_id, dataset_id, current['spec'])
            st.write(f"Наблюдений в новой зафиксированной группе: **{len(frozen['member_ids'])}**")
            st.caption("Переход необратим для текущей спецификации: группа по условиям будет заменена на снимок ID. "
                       "Исходные данные останутся без изменений.")
            confirm = st.checkbox("Подтверждаю фиксацию текущего состава", key=f"frozen_confirm_{gid}_{version}")
            if st.button("Зафиксировать группу", disabled=not confirm):
                research.save_group(project_id, dataset_id, frozen, version, group_id=gid)
                st.success("Состав группы сохранён по ID")
                st.rerun()
        except (ValueError, RuntimeError, ConflictError) as exc:
            st.error(str(exc))
    elif ready:
        st.caption("Для фиксации сначала создайте группу в «Рабочий стол → Графики и анализ».")

    st.subheader("Зафиксированные группы")
    for record in items:
        if record['spec'].get('source') != 'ids':
            continue
        spec = record['spec']
        with st.container(border=True):
            st.write(f"**{spec['name']}** · {len(spec['member_ids'])} наблюдений · источник v{record['source_version']}")
            with st.expander("История состава группы"):
                for entry in research.group_history(project_id, dataset_id, record['id']):
                    st.caption(f"Ревизия {entry['revision']} · v{entry['source_version']} · "
                               f"{entry['action']} · {entry['saved_at']}")
            if record['source_version'] == version:
                st.caption("Привязана к актуальной версии; расчёты используют сохранённые ID.")
                continue
            if not ready:
                st.warning("Сначала перепроверьте ID для актуальной версии.")
                continue
            try:
                check = verify_fixed_group(identities, project_id, dataset_id, spec)
                st.write(f"Найдено: {check['found']} из {check['members']} · отсутствует: {check['missing']}")
                if check['ready']:
                    confirm = st.checkbox("Состав участников проверен", key=f"fixed_confirm_{record['id']}_{version}")
                    if st.button("Привязать к текущей версии", disabled=not confirm,
                                 key=f"fixed_rebind_{record['id']}_{version}"):
                        research.save_group(project_id, dataset_id, spec, version, group_id=record['id'])
                        st.rerun()
                else:
                    st.error("Часть ID отсутствует; автоматическое сокращение группы запрещено. "
                             "Сформируйте новую группу или исправьте данные.")
            except (ConflictError, ValueError, RuntimeError) as exc:
                st.error(str(exc))
