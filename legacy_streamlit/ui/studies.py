"""Редактор исследовательских вопросов без автоматической генерации выводов."""
from __future__ import annotations

import streamlit as st

from core.project_storage import ConflictError
from core.study_manager import DESIGNS
from ui.view_models import study_links


def render_studies(studies,research,project_id:str,dataset_id:str):
    ds=studies.storage.get_dataset(project_id,dataset_id)
    version=ds['current_version']
    st.markdown("<div class='so-eyebrow'>Исследования / Гипотезы</div>", unsafe_allow_html=True)
    st.title('Конструктор исследований')
    st.caption(f"Датасет: {ds['name']} · версия {version}")
    st.info('Здесь сохраняется план исследования и его связи с результатами. '
            'Для вычислений используйте «Рабочий стол»; карточки сами по себе не вычисляют статистику.')
    gs=[x for x in research.list_groups(project_id,dataset_id) if x['source_version']==version]
    ps=[x for x in research.list_presets(project_id,dataset_id) if x['source_version']==version]
    rs=[x for x in research.list_reports(project_id,dataset_id) if x['source_version']==version]
    all_items=studies.list(project_id,dataset_id)
    k1, k2, k3 = st.columns(3)
    k1.metric('Карточек исследований', len(all_items))
    k2.metric('Актуальных карточек', sum(not x['stale'] for x in all_items))
    k3.metric('Требуют проверки', sum(x['stale'] for x in all_items))
    st.caption('Карточка фиксирует научный вопрос и происхождение результатов; расчёты запускаются отдельно.')
    tab_editor, tab_library = st.tabs(['Создать или изменить', 'Сохранённые исследования'])
    with tab_editor:
        options={x['id']:x for x in all_items if not x['stale']}
        choice=st.selectbox('Карточка для редактирования', ['__new__']+list(options),
                            format_func=lambda v:'➕ Новое исследование' if v=='__new__' else options[v]['spec']['name'])
        old=options[choice]['spec'] if choice in options else {}
        with st.form(f"study_{dataset_id}_{version}_{choice}"):
            st.markdown("#### 1. Исследовательский вопрос")
            st.caption("Сформулируйте цель и гипотезу до выбора результатов.")
            name=st.text_input('Название исследования',value=old.get('name',''))
            question=st.text_area('Исследовательский вопрос',value=old.get('question',''))
            hypothesis=st.text_area('Гипотеза (необязательно)',value=old.get('hypothesis',''))
            design=st.selectbox('Дизайн',list(DESIGNS),format_func=DESIGNS.get,
                                index=list(DESIGNS).index(old.get('design','exploratory')))
            st.markdown('#### 2. Материалы и результаты')
            st.caption('Можно привязать только данные и расчёты из актуальной версии источника.')
            group_ids=st.multiselect('Группы', [x['id'] for x in gs],
                                     default=[x for x in old.get('group_ids',[]) if x in {g['id'] for g in gs}],
                                     format_func=lambda v:next(x['spec']['name'] for x in gs if x['id']==v))
            preset_ids=st.multiselect('Сценарии расчётов',[x['id'] for x in ps],
                                      default=[x for x in old.get('preset_ids',[]) if x in {p['id'] for p in ps}],
                                      format_func=lambda v:next(x['name'] for x in ps if x['id']==v))
            report_ids=st.multiselect('Результаты',[x['id'] for x in rs],
                                      default=[x for x in old.get('report_ids',[]) if x in {r['id'] for r in rs}],
                                      format_func=lambda v:f'Результат {v[:8]}')
            from core.longitudinal_manager import LongitudinalManager
            pair_runs = [r for r in LongitudinalManager(studies.storage).list(project_id, dataset_id)
                         if not r['stale']]
            run_ids = {r['id'] for r in pair_runs}
            longitudinal_ids = st.multiselect('Анализы повторных визитов', [r['id'] for r in pair_runs],
                default=[rid for rid in old.get('longitudinal_ids', []) if rid in run_ids],
                format_func=lambda rid: next(
                    f"{r['plan']['outcome']} ({r['result']['n_complete_pairs']} пар)"
                    for r in pair_runs if r['id'] == rid))
            from core.repeated_visits_manager import RepeatedVisitsManager
            repeated_runs = [r for r in RepeatedVisitsManager(studies.storage).list(project_id, dataset_id) if not r['stale']]
            repeated_ids_set = {r['id'] for r in repeated_runs}
            repeated_ids = st.multiselect('Анализы 3+ визитов', [r['id'] for r in repeated_runs],
                default=[rid for rid in old.get('repeated_ids', []) if rid in repeated_ids_set],
                format_func=lambda rid: next(
                    f"{r['plan']['outcome']} ({r['result']['n_complete_patients']} пациентов, {r['result']['n_visits']} визита)"
                    for r in repeated_runs if r['id'] == rid))
            st.markdown('#### 3. Интерпретация и ограничения')
            notes=st.text_area('Замечания и ограничения',value=old.get('notes',''))
            submit=st.form_submit_button('Сохранить карточку',type='primary')
        if submit:
            try:
                ident=studies.save(project_id,dataset_id,version,{
                    'name':name,'question':question,'hypothesis':hypothesis,
                    'design':design,'group_ids':group_ids,'preset_ids':preset_ids,
                    'report_ids':report_ids,'longitudinal_ids':longitudinal_ids,
                    'repeated_ids':repeated_ids,'notes':notes},study_id=None if choice=='__new__' else choice)
                st.success(f'Сохранено: {ident[:8]}')
                st.rerun()
            except (ValueError,TypeError,ConflictError,KeyError) as exc:
                st.error(str(exc))
    with tab_library:
        st.subheader(f'Библиотека исследований · {len(all_items)}')
        if not all_items:
            st.info('Пока нет карточек. Создайте первую во вкладке слева.')
        for item in all_items:
            spec=item['spec']
            with st.container(border=True):
                st.write(f"**{spec['name']}** · ревизия {item['revision']}")
                st.caption(f"Данные v{item['source_version']}"+(' · ⚠️ устаревшее' if item['stale'] else ' · актуальное'))
                if item.get('dependencies_changed'):
                    st.warning('Связанная группа была изменена или удалена после сохранения исследования. '                           'Для корректной интерпретации создайте новую карточку.')
                st.write(spec['question'])
                if spec['hypothesis']:
                    st.caption(f"Гипотеза: {spec['hypothesis']}")
                counts = study_links(spec)
                st.caption(f"Связи: {counts['groups']} групп · {counts['plans']} сценариев · {counts['results']} результатов")
                with st.expander('История изменений карточки'):
                    for rev in studies.history(project_id,dataset_id,item['id']):
                        st.caption(f"Ревизия {rev['revision']} · {rev['saved_at']}")
