"""Карточки исследовательских вопросов и их явные связи с результатами.

Карточка — спецификация, не медицинский диагноз и не расчёт статистики.
Каждая ревизия сохраняется; ссылки проверяются по dataset и версии.
"""
from __future__ import annotations

import json
from uuid import uuid4

from core.project_storage import ConflictError, ProjectStorage, _now, _uuid
from core.research_manager import ResearchManager
from core.longitudinal_manager import LongitudinalManager
from core.repeated_visits_manager import RepeatedVisitsManager

DESIGNS = {'independent': 'Независимые наблюдения',
           'paired': 'Парные измерения',
           'repeated': 'Повторные измерения',
           'exploratory': 'Разведочный анализ'}


def _clean_text(value, limit, required=False):
    if not isinstance(value,str) or len(value)>limit or (required and not value.strip()):
        raise ValueError(f"Некорректный текст (до {limit} символов)")
    return value.strip()


class StudyManager:
    def __init__(self, storage:ProjectStorage):
        self.storage=storage
        with storage._conn() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS studies (
                    id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL,
                    source_version INTEGER NOT NULL,
                    revision INTEGER NOT NULL,
                    spec_json TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    FOREIGN KEY(dataset_id) REFERENCES datasets(id));
                CREATE INDEX IF NOT EXISTS ix_studies_dataset
                    ON studies(dataset_id, updated_at);
                CREATE TABLE IF NOT EXISTS study_history (
                    study_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    spec_json TEXT NOT NULL, saved_at TEXT NOT NULL,
                    PRIMARY KEY(study_id,revision),
                    FOREIGN KEY(study_id) REFERENCES studies(id));
            ''')

    def _validate(self, project_id, dataset_id, version, spec:dict):
        ds=self.storage.get_dataset(project_id,dataset_id)
        if ds['current_version']!=version:
            raise ConflictError('Версия набора изменилась; обновите список материалов')
        if not isinstance(spec,dict):
            raise TypeError('Настройки исследования должны быть объектом')
        result={}
        for name, limit, needed in [('name',120,True),('question',1500,True),('hypothesis',1500,False),('notes',5000,False)]:
            result[name]=_clean_text(spec.get(name,''),limit,needed)
        design=spec.get('design','exploratory')
        if design not in DESIGNS:
            raise ValueError('Недопустимый дизайн исследования')
        result['design']=design
        rm=ResearchManager(self.storage)
        groups={r['id']:r for r in rm.list_groups(project_id,dataset_id)}
        presets={r['id']:r for r in rm.list_presets(project_id,dataset_id)}
        reports={r['id']:r for r in rm.list_reports(project_id,dataset_id)}
        for key, source in [('group_ids',groups),('preset_ids',presets),('report_ids',reports)]:
            values=spec.get(key,[])
            if not isinstance(values,list) or len(values)>100 or len(values)!=len(set(values)):
                raise ValueError(f'Некорректные связи: {key}')
            for x in values:
                if not isinstance(x,str) or x not in source or source[x]['source_version']!=version:
                    raise ValueError(f'Связь {key} отсутствует или относится к другой версии данных')
            result[key]=values
        # Парные анализы — такие же проверяемые объекты проекта, как отчёты.
        # Схема ID должна оставаться той же, что при расчёте.
        longitudinal = {r['id']: r for r in LongitudinalManager(self.storage).list(project_id, dataset_id)}
        ids = spec.get('longitudinal_ids', [])
        if not isinstance(ids, list) or len(ids) > 100 or len(ids) != len(set(ids)):
            raise ValueError('Некорректные ссылки на парные анализы')
        for rid in ids:
            if not isinstance(rid, str) or rid not in longitudinal or longitudinal[rid]['stale']:
                raise ValueError('Парный анализ не найден или использует устаревшие данные/ключи')
        result['longitudinal_ids'] = ids
        repeated = {r['id']: r for r in RepeatedVisitsManager(self.storage).list(project_id, dataset_id)}
        repeated_ids = spec.get('repeated_ids', [])
        if not isinstance(repeated_ids, list) or len(repeated_ids) > 100 or len(repeated_ids) != len(set(repeated_ids)):
            raise ValueError('Некорректные ссылки на исследования 3+ визитов')
        for rid in repeated_ids:
            if not isinstance(rid, str) or rid not in repeated or repeated[rid]['stale']:
                raise ValueError('Анализ 3+ визитов не найден или устарел')
        result['repeated_ids'] = repeated_ids
        # Фиксируем ревизии групп: изменение состава в ТОЙ ЖЕ версии
        # таблицы тоже делает старую интерпретацию потенциально неверной.
        with self.storage._conn() as db:
            result['group_revisions'] = {}
            for gid in result['group_ids']:
                rev = db.execute('SELECT MAX(revision) FROM research_group_revisions '
                                 'WHERE dataset_id=? AND group_id=?', (_uuid(dataset_id),gid)).fetchone()[0]
                if rev is None:
                    raise ValueError('Нет истории изменений привязанной группы')
                result['group_revisions'][gid] = int(rev)
        return result

    def save(self,project_id:str,dataset_id:str,source_version:int,spec:dict,study_id:str|None=None) -> str:
        clean=self._validate(project_id,dataset_id,source_version,spec)
        payload=json.dumps(clean,ensure_ascii=False,allow_nan=False)
        ident=study_id or str(uuid4())
        now=_now()
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT current_version FROM datasets WHERE project_id=? AND id=?',
                           (_uuid(project_id),_uuid(dataset_id))).fetchone()
            if row is None or row[0]!=source_version:
                raise ConflictError('Исходная версия изменилась')
            old=db.execute('SELECT revision,source_version FROM studies WHERE id=? AND dataset_id=?',
                           (_uuid(ident),_uuid(dataset_id))).fetchone() if study_id else None
            if study_id and old is None:
                raise KeyError('Исследование не принадлежит этому набору данных')
            rev=old['revision']+1 if old else 1
            if old and old['source_version']!=source_version:
                raise ConflictError('Нельзя незаметно перепривязать исследование к новой версии; создайте новую карточку')
            if old:
                db.execute('UPDATE studies SET revision=?,spec_json=?,updated_at=? WHERE id=? AND dataset_id=?',
                           (rev,payload,now,ident,_uuid(dataset_id)))
            else:
                db.execute('INSERT INTO studies VALUES (?,?,?,?,?,?,?)',
                           (ident,_uuid(dataset_id),source_version,rev,payload,now,now))
            db.execute('INSERT INTO study_history VALUES (?,?,?,?)',(ident,rev,payload,now))
        return ident

    def list(self,project_id:str,dataset_id:str) -> list[dict]:
        ds=self.storage.get_dataset(project_id,dataset_id)
        with self.storage._conn() as db:
            rows=db.execute('SELECT * FROM studies WHERE dataset_id=? ORDER BY created_at DESC',
                            (_uuid(dataset_id),)).fetchall()
        result=[]
        with self.storage._conn() as db:
            for r in rows:
                spec=json.loads(r['spec_json'])
                changed=False
                for gid, revision in spec.get('group_revisions',{}).items():
                    current=db.execute('SELECT MAX(revision) FROM research_group_revisions '
                                       'WHERE dataset_id=? AND group_id=?', (_uuid(dataset_id),gid)).fetchone()[0]
                    exists=db.execute('SELECT 1 FROM research_groups WHERE dataset_id=? AND group_id=?',
                                      (_uuid(dataset_id),gid)).fetchone()
                    if current != revision or not exists:
                        changed=True
                for table, key in [('research_reports','report_ids'),('research_presets','preset_ids')]:
                    for rid in spec.get(key,[]):
                        if db.execute(f'SELECT 1 FROM {table} WHERE dataset_id=? AND id=?',
                                      (_uuid(dataset_id),rid)).fetchone() is None:
                            changed=True
                if spec.get('longitudinal_ids'):
                    valid_runs = {x['id']: x for x in LongitudinalManager(self.storage).list(project_id, dataset_id)}
                    if any(rid not in valid_runs or valid_runs[rid]['stale']
                           for rid in spec['longitudinal_ids']):
                        changed = True
                if spec.get('repeated_ids'):
                    current_runs = {r['id']: r for r in RepeatedVisitsManager(self.storage).list(project_id, dataset_id)}
                    if any(rid not in current_runs or current_runs[rid]['stale']
                           for rid in spec['repeated_ids']):
                        changed = True
                result.append({**dict(r),'spec':spec, 'dependencies_changed':changed,
                               'stale':r['source_version']!=ds['current_version'] or changed})
        return result

    def history(self,project_id:str,dataset_id:str,study_id:str) -> list[dict]:
        self.storage.get_dataset(project_id,dataset_id)
        with self.storage._conn() as db:
            rows=db.execute('SELECT h.* FROM study_history h JOIN studies s ON s.id=h.study_id '
                            'WHERE h.study_id=? AND s.dataset_id=? ORDER BY h.revision DESC',
                            (_uuid(study_id),_uuid(dataset_id))).fetchall()
        return [{**dict(r),'spec':json.loads(r['spec_json'])} for r in rows]
