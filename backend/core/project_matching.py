"""Контролируемое объединение двух уже сохранённых наборов данных.

Точки принятия решения — только явные одобренные пользователем пары.
Входные таблицы не меняются, объединённый результат — самостоятельный датасет.
"""
from __future__ import annotations

import json
from numbers import Number
from uuid import uuid4

import pandas as pd

from core.project_storage import ConflictError, ProjectStorage, _now, _uuid
from core.match_review import MatchReviewStore
from modules.table_matching import KINDS, MODES, find_candidates, merge_confirmed, validate_pairs

MAX_PAIR_COUNT = 10000


def validate_fields(left: pd.DataFrame, right: pd.DataFrame, fields: list[dict]) -> list[dict]:
    if not isinstance(fields, list) or not 1 <= len(fields) <= 5:
        raise ValueError("Нужно от одного до пяти полей сопоставления")
    clean, occupied_left, occupied_right = [], set(), set()
    for field in fields:
        if not isinstance(field, dict) or field.get('kind') not in KINDS:
            raise ValueError("Неизвестный тип поля сопоставления")
        l, r = field.get('left'), field.get('right')
        if not isinstance(l, str) or not isinstance(r, str) or l not in left or r not in right:
            raise ValueError("Поля сопоставления отсутствуют в таблицах")
        if l in occupied_left or r in occupied_right:
            raise ValueError("Один столбец нельзя использовать дважды в разных ключевых полях")
        strict = field.get('strict', False)
        if not isinstance(strict, bool):
            raise ValueError("Параметр обязательного совпадения должен быть логическим")
        if strict and field['kind'] not in ('exact', 'date'):
            raise ValueError("Обязательное совпадение работает только для даты/точного значения")
        occupied_left.add(l); occupied_right.add(r)
        clean.append({'left':l,'right':r,'kind':field['kind'],'strict':strict,'weight':1})
    return clean


class ProjectMatching:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage
        self.reviews = MatchReviewStore(storage)
        with storage._conn() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS matching_runs (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL,
                    left_dataset_id TEXT NOT NULL, left_version INTEGER NOT NULL,
                    right_dataset_id TEXT NOT NULL, right_version INTEGER NOT NULL,
                    result_dataset_id TEXT NOT NULL UNIQUE,
                    parameters_json TEXT NOT NULL, pairs_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id),
                    FOREIGN KEY(result_dataset_id) REFERENCES datasets(id));
                CREATE INDEX IF NOT EXISTS ix_matching_runs_project
                    ON matching_runs(project_id, created_at);
            ''')
            # Миграция v0.4 без изменения старых объединений.
            existing = {r['name'] for r in db.execute('PRAGMA table_info(matching_runs)')}
            if 'review_id' not in existing:
                db.execute('ALTER TABLE matching_runs ADD COLUMN review_id TEXT')
            if 'conflicts_json' not in existing:
                db.execute("ALTER TABLE matching_runs ADD COLUMN conflicts_json TEXT NOT NULL DEFAULT '[]'")

    def _load(self, project_id, left_id, right_id, left_version, right_version):
        if left_id == right_id:
            raise ValueError("Выберите две разные таблицы проекта")
        l_meta = self.storage.get_dataset(project_id, left_id)
        r_meta = self.storage.get_dataset(project_id, right_id)
        if l_meta['current_version'] != left_version or r_meta['current_version'] != right_version:
            raise ConflictError("Один из исходных наборов изменился; проверьте версии и кандидатов заново")
        return (self.storage.load_dataset(project_id, left_id, left_version),
                self.storage.load_dataset(project_id, right_id, right_version))

    def candidates(self, project_id: str, left_id: str, right_id: str, left_version: int,
                   right_version: int, fields: list[dict], cutoff: float = 75,
                   top_n: int = 5) -> pd.DataFrame:
        left, right = self._load(project_id, left_id, right_id, left_version, right_version)
        clean = validate_fields(left, right, fields)
        if not (0 <= cutoff <= 100) or not (1 <= top_n <= 20):
            raise ValueError("Недопустимый порог сходства или число кандидатов")
        return find_candidates(left, right, clean, cutoff=cutoff, top_n=top_n)

    def save_review(self, project_id: str, left_id: str, right_id: str,
                    left_version: int, right_version: int, fields: list[dict],
                    decisions: list[dict], mode: str = 'columns',
                    cutoff: float = 75, top_n: int = 5, review_id: str | None = None) -> str:
        if mode not in MODES:
            raise ValueError('Неизвестный режим объединения')
        left,right = self._load(project_id,left_id,right_id,left_version,right_version)
        clean = validate_fields(left,right,fields)
        candidates = self.candidates(project_id,left_id,right_id,left_version,right_version,
                                     clean,cutoff,top_n)
        decisions = self.reviews.validate_decisions(decisions,candidates,len(left),len(right))
        config = self.reviews.config(left_id,right_id,left_version,right_version,
                                     clean,mode,cutoff,top_n)
        return self.reviews.save(project_id,config,decisions,review_id)

    def _resolved_columns(self, result: pd.DataFrame, left: pd.DataFrame, right: pd.DataFrame,
                          pairs: list[tuple[int,int]], mode: str, resolution: dict,
                          compare_map: dict | None = None) -> tuple[pd.DataFrame,list[dict]]:
        if not isinstance(resolution,dict) or any(v not in {'keep_both','prefer_left','prefer_right','fill_missing'} for v in resolution.values()):
            raise ValueError('Неизвестное правило разрешения конфликтов')
        shared = set(left.columns)&set(right.columns)
        if compare_map is None:
            compare_map = {}
        if not isinstance(compare_map,dict) or any(
                l not in left.columns or r not in right.columns or
                not isinstance(l,str) or not isinstance(r,str)
                for l,r in compare_map.items()):
            raise ValueError('Сопоставляемые столбцы должны существовать в исходных таблицах')
        if len(set(compare_map.values())) != len(compare_map):
            raise ValueError('Один правый столбец нельзя сопоставить сразу двум левым')
        compared = {col:compare_map.get(col,col) for col in shared}
        compared.update(compare_map)
        if not isinstance(resolution,dict) or set(resolution)-set(compared):
            raise ValueError('Правила разрешения доступны только для сопоставленных столбцов')
        if mode == 'rows':
            if resolution or compare_map:
                raise ValueError('Правила разрешения конфликтов доступны при объединении столбцов')
            return result,[]
        # Повторяем алгоритм назначения суффиксов из merge_confirmed:
        # иначе при уже существующих именах __таблица2 возможна потеря данных.
        used=set(left.columns)
        right_names={}
        for name in right.columns:
            target=name if name not in used else f'{name}__таблица2'
            while target in used:
                target += '_2'
            right_names[name]=target
            used.add(target)
        conflicts=[]
        for col, right_col in sorted(compared.items()):
            rcol=right_names[right_col]
            policy=resolution.get(col,'keep_both')
            # В конце результата могут находиться строки без левого партнёра (full).
            a=result[col]
            b=result[rcol]
            for i,j in pairs:
                x,y=a.iloc[i-1],b.iloc[i-1]
                if pd.notna(x) and pd.notna(y) and not (
                        x == y if isinstance(x, Number) and isinstance(y, Number)
                        and not isinstance(x, (bool,)) and not isinstance(y, (bool,))
                        else str(x) == str(y)):
                    conflicts.append({'left':i,'right':j,'column':str(col), 'right_column':str(right_col),
                                      'left_value':str(x)[:250], 'right_value':str(y)[:250],
                                      'policy':policy})
            if policy != 'keep_both':
                target=f'{col}__итог'
                while target in result.columns:
                    target += '_2'
                if policy == 'prefer_left':
                    result[target]=a.copy()
                elif policy == 'prefer_right':
                    result[target]=b.copy()
                else:
                    result[target]=a.combine_first(b)
        return result,conflicts

    def preview(self, project_id: str, left_id: str, right_id: str,
                left_version: int, right_version: int, fields: list[dict],
                pairs: list[tuple[int,int]], mode: str = 'columns',
                resolution: dict | None = None, compare_map: dict | None = None) -> dict:
        """Неразрушающий предпросмотр точно тех же правил, что применяет commit.

        В отличие от commit, не проверяет порог кандидатов: пары должны быть
        проверены и сохранены отдельно до создания итоговой таблицы.
        """
        left,right=self._load(project_id,left_id,right_id,left_version,right_version)
        clean=validate_fields(left,right,fields)
        chosen=validate_pairs(pairs,len(left),len(right))
        if len(chosen)>MAX_PAIR_COUNT:
            raise ValueError('Превышено число разрешённых пар')
        result=merge_confirmed(left,right,chosen,mode,clean)
        result,conflicts=self._resolved_columns(result,left,right,chosen,mode,
                                               resolution or {},compare_map)
        return {'rows':len(result),'cols':len(result.columns),
                'left_unmatched':len(left)-len(chosen),
                'right_unmatched':len(right)-len(chosen),
                'conflict_count':len(conflicts),
                'conflicts':conflicts, 'sample':result.head(30).copy(),
                'columns':list(result.columns)}

    def commit(self, project_id: str, left_id: str, right_id: str,
               left_version: int, right_version: int, fields: list[dict],
               pairs: list[tuple[int, int]], mode: str = 'columns',
               cutoff: float = 75, top_n: int = 5,
               review_id: str | None = None,
               resolution: dict | None = None,
               compare_map: dict | None = None) -> dict:
        """Сопоставление 1:1; решения и конфликты доступны для последующего аудита."""
        if mode not in MODES:
            raise ValueError('Неизвестный режим объединения')
        left,right = self._load(project_id,left_id,right_id,left_version,right_version)
        clean_fields = validate_fields(left,right,fields)
        if len(pairs)>MAX_PAIR_COUNT:
            raise ValueError('Слишком много пар для одного объединения')
        chosen = validate_pairs(pairs,len(left),len(right))
        if len(chosen)!=len(pairs):
            raise ValueError('В паре повторяются номера строк')
        valid=self.candidates(project_id,left_id,right_id,left_version,right_version,
                              clean_fields,cutoff,top_n)
        allowed=set(zip(valid['Строка 1'].astype(int),valid['Строка 2'].astype(int)))
        if not set(chosen)<=allowed:
            raise ValueError('Найдены пары вне списка актуальных кандидатов; выполните поиск заново')
        if review_id:
            review=self.reviews.get(project_id,review_id)
            config=self.reviews.config(left_id,right_id,left_version,right_version,
                                        clean_fields,mode,cutoff,top_n)
            if review['config']!=config:
                raise ValueError('Сохранённые решения относятся к другим настройкам')
            approved={(d['left'],d['right']) for d in review['decisions'] if d['decision']=='approved'}
            if set(chosen)!=approved:
                raise ValueError('Перед объединением сохраните актуальные подтверждения')
        else:
            # Обратная совместимость с v0.4 API; UI v0.5 всегда требует review.
            review=None
        result=merge_confirmed(left,right,chosen,mode,clean_fields)
        result,conflicts=self._resolved_columns(result,left,right,chosen,mode,
                                               resolution or {}, compare_map)
        if result.columns.has_duplicates:
            raise ValueError('Объединение создало повторяющиеся названия столбцов')
        self._load(project_id,left_id,right_id,left_version,right_version)
        derived_name=f'merged_{uuid4().hex[:12]}.csv'
        raw=result.to_csv(index=False).encode('utf-8-sig')
        parameters={'schema_version':2,'fields':clean_fields,'mode':mode,
                    'cutoff':float(cutoff),'top_n':int(top_n),
                    'left_rows':len(left),'right_rows':len(right),
                    'result_rows':len(result),'resolution':resolution or {},
                    'compare_map':compare_map or {},
                    'conflict_count':len(conflicts),'conflicts_truncated':len(conflicts)>5000}
        encoded_pairs=json.dumps(chosen,separators=(',',':'))
        if len(encoded_pairs.encode('utf-8'))>300_000:
            raise ValueError('Журнал подтверждений слишком большой')
        # Предоставляется краткий аудит конфликтов; все полные исходные значения
        # остаются в двух отдельных столбцах производной таблицы.
        conflict_log=json.dumps(conflicts[:5000],ensure_ascii=False)
        run_id=str(uuid4())
        # Связанный журнал и новый набор данных фиксируются в ОДНОЙ транзакции.
        # Если журнал не записался, import откатывается и удаляет оба файла.
        def finalize(db, new_dataset_id):
            db.execute('INSERT INTO matching_runs '
                       '(id,project_id,left_dataset_id,left_version,right_dataset_id,right_version,'
                       'result_dataset_id,parameters_json,pairs_json,created_at,review_id,conflicts_json) '
                       'VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                       (run_id,_uuid(project_id),_uuid(left_id),left_version,
                        _uuid(right_id),right_version,new_dataset_id,
                        json.dumps(parameters,ensure_ascii=False),encoded_pairs,_now(),
                        review_id,conflict_log))
        new=self.storage.add_dataset(project_id,derived_name,raw,result,finalize=finalize)
        return {'id':run_id,'result_dataset':new,'count':len(chosen),
                'result_rows':len(result),'conflicts':len(conflicts)}

    def list_runs(self, project_id: str) -> list[dict]:
        self.storage.get_project(project_id)
        with self.storage._conn() as db:
            rows = db.execute('SELECT * FROM matching_runs WHERE project_id=? ORDER BY created_at DESC',
                              (_uuid(project_id),)).fetchall()
        return [{**dict(x), 'parameters':json.loads(x['parameters_json']),
                 'pairs':json.loads(x['pairs_json']),
                 'conflicts':json.loads(x['conflicts_json'])} for x in rows]
