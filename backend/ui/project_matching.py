"""Сопоставление таблиц, уже содержащихся в выбранном проекте."""
from __future__ import annotations

import hashlib
import json
import streamlit as st

from core.project_storage import ConflictError
from core.project_matching import validate_fields
from modules.table_matching import KINDS, MODES
from ui.view_models import review_metrics


def render_project_matching(matching, project_id: str) -> None:
    storage = matching.storage
    items = storage.list_datasets(project_id)
    st.markdown("<div class='so-eyebrow'>Подготовка / Сопоставление</div>", unsafe_allow_html=True)
    st.title("Мастер объединения данных")
    st.caption("Исходные наборы остаются без изменений. Подтверждённые пары и параметры "
               "объединения сохраняются; результат появляется отдельной таблицей.")
    if len(items) < 2:
        st.info("Сначала загрузите не менее двух таблиц в проект.")
        return
    by_id = {x['id']:x for x in items}
    ids = list(by_id)
    fmt = lambda k: f"{by_id[k]['name']} · v{by_id[k]['current_version']}"
    st.subheader("1. Выберите источники")
    a,b = st.columns(2)
    left_id = a.selectbox("Таблица 1", ids, format_func=fmt, key=f"pm_left_{project_id}")
    right_id = b.selectbox("Таблица 2", ids, index=1, format_func=fmt, key=f"pm_right_{project_id}")
    if left_id == right_id:
        st.warning("Выберите разные таблицы")
        return
    lv = by_id[left_id]['current_version']; rv=by_id[right_id]['current_version']
    left=storage.load_dataset(project_id,left_id,lv)
    right=storage.load_dataset(project_id,right_id,rv)
    if left.empty or right.empty or not len(left.columns) or not len(right.columns):
        st.warning("Обе таблицы должны содержать строки и столбцы для сопоставления")
        return
    summary_l, summary_r = st.columns(2)
    summary_l.caption(f"Таблица 1: {len(left)} строк · {len(left.columns)} столбцов · версия {lv}")
    summary_r.caption(f"Таблица 2: {len(right)} строк · {len(right.columns)} столбцов · версия {rv}")
    st.subheader("2. Настройте сопоставление")
    st.caption("Выберите соответствующие поля и метод сравнения. Меняя настройки, запускайте поиск заново.")
    n = st.number_input("Количество полей сопоставления", 1, min(5,len(left.columns),len(right.columns)), 1, step=1,
                        key=f"pm_count_{project_id}")
    fields = []
    for i in range(int(n)):
        c1,c2,c3,c4=st.columns([2,2,2,1])
        lc=c1.selectbox(f"Поле {i+1} слева", list(left.columns), key=f"pm_l{i}_{project_id}_{left_id}")
        ri = list(right.columns).index(lc) if lc in right.columns else 0
        rc=c2.selectbox(f"Поле {i+1} справа", list(right.columns), index=ri,
                        key=f"pm_r{i}_{project_id}_{right_id}")
        kind=c3.selectbox("Тип сравнения", list(KINDS), format_func=KINDS.get,
                          key=f"pm_kind{i}_{project_id}")
        strict=c4.checkbox("Строго", value=False, disabled=kind not in ('exact','date'),
                           key=f"pm_strict{i}_{project_id}")
        fields.append({'left':lc,'right':rc,'kind':kind,'strict':strict if kind in ('exact','date') else False})
    mode = st.selectbox("Режим объединения", list(MODES), format_func=MODES.get, key=f"pm_mode_{project_id}")
    cutoff=st.slider("Минимальная похожесть, %", 50,100,80,key=f"pm_cutoff_{project_id}")
    top_n=st.slider("Кандидатов на запись",1,10,5,key=f"pm_top_{project_id}")
    signature = hashlib.sha256(json.dumps([left_id,right_id,lv,rv,fields,mode,cutoff,top_n],sort_keys=True,
                                         ensure_ascii=False).encode()).hexdigest()[:20]
    if st.button("Найти кандидатов", type='primary', key=f"pm_find_{signature}"):
        try:
            candidates=matching.candidates(project_id,left_id,right_id,lv,rv,fields,cutoff,top_n)
            st.session_state[f"pm_candidates_{project_id}"]=(signature,candidates)
        except (ValueError,ConflictError,TypeError) as exc:
            st.error(str(exc))
    record=st.session_state.get(f"pm_candidates_{project_id}")
    if record and record[0]!=signature:
        st.warning("Настройки/версии изменились: выполните поиск заново")
        return
    if record:
        st.divider()
        st.subheader("3. Проверьте найденные совпадения")
        candidates=record[1]
        st.caption(f"Найдено кандидатов: {len(candidates)}. Оценка сходства НЕ является вероятностью одной личности.")
        if candidates.empty:
            st.warning("Кандидаты не найдены. Проверьте поля и порог.")
            return
        clean=validate_fields(left,right,fields)
        config=matching.reviews.config(left_id,right_id,lv,rv,clean,mode,cutoff,top_n)
        saved=[r for r in matching.reviews.list(project_id) if r['config']==config]
        if saved:
            col_a,col_b=st.columns([3,1])
            chosen_review=col_a.selectbox('Сохранённые решения для этих настроек',
                    [r['id'] for r in saved],format_func=lambda rid: next(
                        (f"Проверка {r['updated_at'][:16]} · {len(r['decisions'])} решений"
                         for r in saved if r['id']==rid),rid),key=f'pm_review_picker_{signature}')
            if col_b.button('Загрузить',key=f'pm_restore_review_{signature}'):
                st.session_state[f'pm_restore_{signature}']=chosen_review
                st.session_state.pop(f'pm_editor_{signature}',None)
                st.session_state.pop(f'pm_active_review_{signature}',None)
                st.rerun()
        restored_id=st.session_state.get(f'pm_restore_{signature}')
        prior={}
        if restored_id:
            try:
                stored=matching.reviews.get(project_id,restored_id)
                if stored['config']==config:
                    prior={(d['left'],d['right']):d['decision'] for d in stored['decisions']}
            except (KeyError,ValueError):
                pass
        view=candidates.head(1000).copy()
        label_for={'approved':'Подтвердить','rejected':'Отклонить'}
        view.insert(0,'Решение',[label_for.get(prior.get((int(i),int(j))),'Не просмотрено')
                                 for i,j in zip(view['Строка 1'],view['Строка 2'])])
        for f in fields[:2]:
            view[f"Т1: {f['left']}"]=[str(left.iloc[int(i)-1][f['left']])[:90] for i in view['Строка 1']]
            view[f"Т2: {f['right']}"]=[str(right.iloc[int(j)-1][f['right']])[:90] for j in view['Строка 2']]
        if len(candidates)>1000:
            st.warning('Показаны первые 1000 кандидатов: дополнительные решения доступны после уточнения поиска.')
        edited=st.data_editor(view,hide_index=True,key=f'pm_editor_{signature}',
               column_config={'Решение':st.column_config.SelectboxColumn(
                   'Решение',options=['Не просмотрено','Подтвердить','Отклонить'],required=True)},
               disabled=[c for c in view.columns if c!='Решение'])
        mapping={'Подтвердить':'approved','Отклонить':'rejected'}
        decisions=[{'left':int(row['Строка 1']),'right':int(row['Строка 2']),
                    'decision':mapping[row['Решение']]}
                   for _,row in edited.iterrows() if row['Решение'] in mapping]
        digest=hashlib.sha256(json.dumps(decisions,sort_keys=True).encode()).hexdigest()
        pairs=[(d['left'],d['right']) for d in decisions if d['decision']=='approved']
        metrics = review_metrics(decisions, len(candidates))
        m1, m2, m3 = st.columns(3)
        m1.metric("Подтверждено", metrics["approved"])
        m2.metric("Отклонено", metrics["rejected"])
        m3.metric("Не просмотрено", metrics["unreviewed"])
        st.progress((metrics["approved"] + metrics["rejected"]) / max(len(candidates), 1),
                    text=f"Проверено {metrics['approved'] + metrics['rejected']} из {len(candidates)} кандидатов")
        if metrics["conflicting_left"] or metrics["conflicting_right"]:
            st.error("Одна запись подтверждена для нескольких пар. Разрешите конфликт 1:1 до сохранения.")
        st.caption("Оценка сходства не является вероятностью идентичности человека. "
                   "Решения относятся только к выбранным версиям источников.")
        if st.button('💾 Сохранить решения',key=f'pm_save_review_{signature}'):
            try:
                rid=matching.save_review(project_id,left_id,right_id,lv,rv,fields,decisions,
                    mode,cutoff,top_n,review_id=st.session_state.get(f'pm_active_review_{signature}'))
                st.session_state[f'pm_active_review_{signature}']=rid
                st.session_state[f'pm_review_digest_{signature}']=digest
                st.success('Решения записаны в проект. Они сохранятся после перезапуска.')
            except (ValueError,KeyError,ConflictError,TypeError) as exc:
                st.error(str(exc))
        active_id=st.session_state.get(f'pm_active_review_{signature}')
        saved_same=bool(active_id and st.session_state.get(f'pm_review_digest_{signature}')==digest)
        if active_id and not saved_same:
            st.warning('Вы изменили решения после сохранения: сохраните их повторно перед объединением.')
        st.divider()
        st.subheader("4. Проверьте итоговую таблицу")
        st.caption("Сначала сохраните решения. Затем настройте разрешение конфликтов и посмотрите результат.")
        resolution={}
        compare_map={}
        aliases_valid=True
        if mode!='rows':
            shared=sorted(set(left.columns)&set(right.columns),key=str)
            left_only=[c for c in left.columns if c not in right.columns]
            right_only=[c for c in right.columns if c not in left.columns]
            with st.expander('Сопоставить разные названия столбцов и выбрать правила'):
                st.caption('Сопоставление не переименовывает и не удаляет исходные столбцы. '
                           'Для объединения значений будет создан дополнительный столбец «__итог».')
                if left_only and right_only:
                    alias_n=st.number_input('Дополнительных пар столбцов',min_value=0,
                        max_value=min(4,len(left_only),len(right_only)),value=0,step=1,
                        key=f'pm_alias_count_{signature}')
                    for i in range(int(alias_n)):
                        a1,a2=st.columns(2)
                        lc=a1.selectbox(f'Столбец из таблицы 1 — пара {i+1}',left_only,
                                        key=f'pm_alias_l_{signature}_{i}')
                        rc=a2.selectbox(f'Столбец из таблицы 2 — пара {i+1}',right_only,
                                        key=f'pm_alias_r_{signature}_{i}')
                        compare_map[lc]=rc
                    if len(compare_map)!=int(alias_n) or len(set(compare_map.values()))!=len(compare_map):
                        st.error('Для сопоставления выберите разные столбцы слева и справа.')
                        aliases_valid=False
                options={'keep_both':'Сохранить отдельно','prefer_left':'Выбрать из таблицы 1',
                         'prefer_right':'Выбрать из таблицы 2',
                         'fill_missing':'Дополнить пропуски таблицы 1 из таблицы 2'}
                for i,col in enumerate(shared+list(compare_map)):
                    right_col=compare_map.get(col,col)
                    rule=st.selectbox(f'{col} ↔ {right_col}',list(options),format_func=options.get,
                                      key=f'pm_resolution_v06_{signature}_{col}_{right_col}')
                    if rule!='keep_both':
                        resolution[col]=rule
        else:
            st.caption('При добавлении строк используется объединение по вертикали; '
                       'сопоставление значений общих столбцов не применяется.')
        preview=None
        if pairs and saved_same and aliases_valid:
            try:
                preview=matching.preview(project_id,left_id,right_id,lv,rv,fields,pairs,
                                         mode,resolution,compare_map)
                st.subheader('Предпросмотр результата (без записи)')
                c1,c2,c3=st.columns(3)
                c1.metric('Строк результата',preview['rows'])
                c2.metric('Без пары слева',preview['left_unmatched'])
                c3.metric('Различий значений',preview['conflict_count'])
                with st.expander('Предпросмотр таблицы (первые 30 строк)'):
                    st.dataframe(preview['sample'],hide_index=True)
                if preview['conflicts']:
                    with st.expander('Просмотреть ВСЕ обнаруженные различия перед сохранением'):
                        st.dataframe(preview['conflicts'],hide_index=True)
            except (ValueError,KeyError,ConflictError) as exc:
                st.error(f'Ошибка предпросмотра: {exc}')
        approval_signature=hashlib.sha256(json.dumps(
            [resolution,compare_map,digest],ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:12]
        agreed=st.checkbox('Проверил предпросмотр, соответствия и правила конфликтов',
                           key=f'pm_agree_{signature}_{approval_signature}')
        if st.button('Создать новый набор данных',
                     disabled=not (pairs and agreed and saved_same and preview is not None),key=f'pm_commit_{signature}'):
            try:
                saved=matching.commit(project_id,left_id,right_id,lv,rv,fields,pairs,mode,cutoff,top_n,
                                       review_id=active_id,resolution=resolution,compare_map=compare_map)
                st.success(f"Создан новый набор: {saved['result_dataset']['name']} · "
                           f"{saved['result_rows']} строк; подтверждено пар: {saved['count']}; "
                           f"обнаружено различий в общих полях: {saved['conflicts']}")
                st.session_state.pop(f'pm_candidates_{project_id}',None)
                st.rerun()
            except (ValueError,ConflictError,TypeError,KeyError) as exc:
                st.error(str(exc))
    st.divider()
    runs=matching.list_runs(project_id)
    st.subheader(f"История объединений · {len(runs)}")
    for run in runs:
        with st.expander(f"Объединение {run['created_at'][:16]} · {len(run['pairs'])} пар"):
            st.caption(f"Исходники: {by_id.get(run['left_dataset_id'],{}).get('name','?')} "
                       f"v{run['left_version']} + "
                       f"{by_id.get(run['right_dataset_id'],{}).get('name','?')} v{run['right_version']}")
            st.json(run['parameters'])
            st.caption(f"Различий общих значений: {run['parameters'].get('conflict_count',0)}")
            if run['conflicts']:
                with st.expander('Посмотреть журнал конфликтов'):
                    st.dataframe(run['conflicts'][:100],hide_index=True)
            st.download_button('Скачать журнал пар (JSON)',
                               data=json.dumps({'pairs':run['pairs'], 'parameters':run['parameters']},ensure_ascii=False,indent=2),
                               file_name=f"match_{run['id']}.json",mime='application/json',key=f"pm_download_{run['id']}")
