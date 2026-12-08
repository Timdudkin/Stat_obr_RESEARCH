"""Сохранение решений по кандидатурам: незавершённые и отклонённые пары.

Верификация по текущему поиску выполняется при записи И повторно при commit.
Хранится только номер строки в КОНКРЕТНОЙ версии датасета, не идентичность человека.
"""
from __future__ import annotations

import json
from uuid import uuid4

from core.project_storage import ConflictError, ProjectStorage, _now, _uuid
from modules.table_matching import validate_pairs

MAX_DECISIONS = 10000


class MatchReviewStore:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage
        with storage._conn() as db:
            db.executescript('''
              CREATE TABLE IF NOT EXISTS matching_reviews (
                id TEXT PRIMARY KEY, project_id TEXT NOT NULL,
                left_dataset_id TEXT NOT NULL, left_version INTEGER NOT NULL,
                right_dataset_id TEXT NOT NULL, right_version INTEGER NOT NULL,
                config_json TEXT NOT NULL, decisions_json TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                supersedes_review_id TEXT,
                FOREIGN KEY(project_id) REFERENCES projects(id));
              CREATE INDEX IF NOT EXISTS ix_matching_reviews_project
                ON matching_reviews(project_id, updated_at);
            ''')

    @staticmethod
    def config(left_id, right_id, lv, rv, fields, mode, cutoff, top_n):
        return {'left_dataset_id':_uuid(left_id), 'right_dataset_id':_uuid(right_id),
                'left_version':int(lv),'right_version':int(rv),
                'fields':fields,'mode':mode,'cutoff':float(cutoff),'top_n':int(top_n)}

    @staticmethod
    def validate_decisions(decisions, candidates, left_len, right_len):
        if not isinstance(decisions,list) or len(decisions)>MAX_DECISIONS:
            raise ValueError('Недопустимый размер списка решений')
        allowed = set(zip(candidates['Строка 1'].astype(int),candidates['Строка 2'].astype(int)))
        cleaned, seen, accepted = [], set(), []
        for item in decisions:
            if not isinstance(item,dict) or item.get('decision') not in {'approved','rejected'}:
                raise ValueError('Решение должно быть approved или rejected')
            i, j = item.get('left'), item.get('right')
            if isinstance(i,bool) or isinstance(j,bool) or not isinstance(i,int) or not isinstance(j,int):
                raise ValueError('Номера строк должны быть целыми числами')
            pair = (i,j)
            if pair in seen or pair not in allowed:
                raise ValueError('Дублирующееся решение или пара отсутствует среди актуальных кандидатов')
            seen.add(pair)
            cleaned.append({'left':i,'right':j,'decision':item['decision']})
            if item['decision']=='approved':
                accepted.append(pair)
        validate_pairs(accepted,left_len,right_len)
        return cleaned

    def save(self, project_id, config, decisions, review_id=None):
        self.storage.get_dataset(project_id,config['left_dataset_id'])
        self.storage.get_dataset(project_id,config['right_dataset_id'])
        rid = str(uuid4())
        prior_id = _uuid(review_id) if review_id else None
        now = _now()
        # Сохранённое решение неизменно. Если пользователь пересмотрел оценки,
        # создаём новую ревизию с отсылкой на прежнюю — старые runs останутся
        # привязаны к своей первоначальной истории подтверждений.
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            for key, version in [('left_dataset_id','left_version'),('right_dataset_id','right_version')]:
                ds=db.execute('SELECT current_version FROM datasets WHERE id=? AND project_id=?',
                              (config[key],_uuid(project_id))).fetchone()
                if not ds or ds['current_version'] != config[version]:
                    raise ConflictError('Версия источника изменилась; пересмотрите решения')
            if prior_id:
                old=db.execute('SELECT * FROM matching_reviews WHERE id=?', (prior_id,)).fetchone()
                if not old or old['project_id'] != _uuid(project_id) or json.loads(old['config_json']) != config:
                    raise ValueError('Нельзя перенести старую проверку на другую таблицу или настройки')
            db.execute('INSERT INTO matching_reviews '
                       '(id,project_id,left_dataset_id,left_version,right_dataset_id,right_version,'
                       'config_json,decisions_json,created_at,updated_at,supersedes_review_id) '
                       'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       (rid,_uuid(project_id), config['left_dataset_id'],config['left_version'],
                        config['right_dataset_id'],config['right_version'],
                        json.dumps(config,ensure_ascii=False),json.dumps(decisions),now,now,prior_id))
        return rid

    def get(self, project_id, review_id):
        self.storage.get_project(project_id)
        with self.storage._conn() as db:
            row=db.execute('SELECT * FROM matching_reviews WHERE id=? AND project_id=?',
                           (_uuid(review_id),_uuid(project_id))).fetchone()
        if row is None:
            raise KeyError('Решения для данного проекта не найдены')
        return {**dict(row), 'config':json.loads(row['config_json']),
                'decisions':json.loads(row['decisions_json'])}

    def list(self, project_id):
        self.storage.get_project(project_id)
        with self.storage._conn() as db:
            rows=db.execute('SELECT id FROM matching_reviews WHERE project_id=? ORDER BY updated_at DESC',
                            (_uuid(project_id),)).fetchall()
        return [self.get(project_id,row['id']) for row in rows]
