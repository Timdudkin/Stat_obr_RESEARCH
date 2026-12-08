"""Statistical Design Engine 2.2: explicit observational unit and estimand.

This is a deliberately *bounded* first engine. It implements a two-level
independent Welch comparison and a subject-aligned paired t comparison. It
never uses a normality p-value to select a favorable method, never silently
averages repeated subjects, and stores no individual patient rows in results.
"""
from __future__ import annotations

import hashlib
import json
import math
from uuid import uuid4

import numpy as np
import pandas as pd
from scipy import stats

from core.project_storage import ProjectStorage, ConflictError, _now, _uuid
from core.analysis_safety import identifier_hints
from core.research_core import ResearchCore

METHODS = {'independent': 'welch_t', 'paired': 'paired_t'}


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def normalize_spec(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError('План анализа должен быть объектом')
    allowed = {'dataset_id', 'dataset_version', 'design', 'outcome', 'condition',
               'subject', 'level_a', 'level_b', 'alpha', 'hypothesis_id', 'title', 'rationale'}
    if set(spec) - allowed:
        raise ValueError('Неизвестные поля плана: ' + ', '.join(sorted(set(spec) - allowed)))
    design = spec.get('design', 'independent')
    if design not in METHODS:
        raise ValueError('В первой версии поддержаны independent и paired')
    def txt(key, maxlen=250, required=False):
        v = spec.get(key, '')
        if not isinstance(v, str) or len(v) > maxlen or (required and not v.strip()):
            raise ValueError(f'Некорректное поле «{key}»')
        return v.strip()
    out = {k:txt(k,required=True) for k in ('outcome','condition','level_a','level_b')}
    out.update({'dataset_id':str(_uuid(txt('dataset_id',required=True))),
                'design':design, 'subject':txt('subject'),
                'title':txt('title',180,True), 'rationale':txt('rationale',1200)})
    hyp = spec.get('hypothesis_id')
    out['hypothesis_id'] = str(_uuid(hyp)) if hyp else None
    version = spec.get('dataset_version')
    if type(version) is not int or version < 1:
        raise ValueError('Укажите целую версию исходной таблицы')
    out['dataset_version'] = version
    alpha = spec.get('alpha', 0.05)
    if isinstance(alpha, bool) or not isinstance(alpha,(int,float)) or not 0 < alpha < 0.2 or not math.isfinite(alpha):
        raise ValueError('Уровень α должен быть числом между 0 и 0,2')
    out['alpha'] = float(alpha)
    if out['level_a'] == out['level_b']:
        raise ValueError('Выберите два разных уровня условия')
    if len({out['outcome'],out['condition']} | ({out['subject']} if out['subject'] else set())) != (3 if out['subject'] else 2):
        raise ValueError('Роли показателя, условия и пациента не должны пересекаться')
    if design=='paired' and not out['subject']:
        raise ValueError('Для парного дизайна требуется столбец идентификатора пациента')
    return out


def _number(v):
    return None if not math.isfinite(float(v)) else float(v)


def evaluate_design(df: pd.DataFrame, spec: dict) -> tuple[dict, tuple[np.ndarray,np.ndarray] | None]:
    """Return report and aligned sample arrays; never disclose row-level IDs."""
    s=normalize_spec(spec)
    cols=[s['outcome'],s['condition']]+([s['subject']] if s['subject'] else [])
    missing=[name for name in cols if name not in df.columns]
    if missing:
        raise ValueError('Нет столбцов: '+', '.join(missing))
    if s['outcome'] in identifier_hints(df):
        raise ValueError('В качестве исхода выбран вероятный идентификатор. Выберите измеряемый показатель')
    groups=df[s['condition']].astype('string').str.strip()
    numeric=pd.to_numeric(df[s['outcome']],errors='coerce').replace([np.inf,-np.inf],np.nan)
    a,b=s['level_a'],s['level_b']
    available=set(groups.dropna().unique().tolist())
    if a not in available or b not in available:
        raise ValueError('Выбранные уровни отсутствуют в таблице')
    mask=groups.isin([a,b])
    invalid=mask & numeric.isna()
    excluded=int(invalid.sum())
    valid=mask & ~numeric.isna()
    considered=int(mask.sum())
    warnings=[]
    if len(available)>2:
        warnings.append('В таблице есть другие уровни: анализ ограничен двумя явно выбранными условиями')
    if excluded:
        warnings.append(f'Исключены записи с отсутствующим/нечисловым исходом: {excluded}; проверьте механизм пропусков')
    rows=df.loc[valid]
    c=groups.loc[valid]
    val=numeric.loc[valid]
    report={'status':'ready','design':s['design'],'method':METHODS[s['design']],
            'estimand':f'Среднее({b}) − Среднее({a})',
            'n_total':len(df),'n_target':considered,'n_invalid_outcome':excluded,
            'n_excluded_other_conditions':int((~mask).sum()),
            'level_a':a,'level_b':b, 'warnings':warnings, 'problems':[],
            'n_a':int((c==a).sum()), 'n_b':int((c==b).sum())}
    if s['design']=='paired':
        ids=rows[s['subject']].astype('string').str.strip()
        # Unknown IDs must never be combined or treated as legitimate subjects.
        bad_id=ids.isna() | (ids=='')
        if bad_id.any():
            report['problems'].append(f'У {int(bad_id.sum())} измерений отсутствует ключ пациента')
        ids_all=df.loc[mask,s['subject']].astype('string').str.strip()
        missing_id=ids_all.isna()|(ids_all=='')
        if missing_id.any():
            report['problems'].append('Есть записи с пустым ID пациента; требуется исправить до анализа')
        pairs=pd.DataFrame({'id':ids[~bad_id], 'level':c[~bad_id], 'value':val[~bad_id]})
        if pairs.duplicated(['id','level']).any():
            report['problems'].append('Повторные измерения пациента в одном условии: задайте правило обработки, автоматического усреднения нет')
        # Raw data duplicates involving missing outcome also matter; do not hide in exclusions.
        raw_ids=df.loc[mask & ~missing_id,s['subject']].astype('string').str.strip()
        raw_groups=groups.loc[mask & ~missing_id]
        if pd.DataFrame({'id':raw_ids,'level':raw_groups}).duplicated(['id','level']).any() and not any('Повторные измерения' in x for x in report['problems']):
            report['problems'].append('Одинаковые пациент и условие встречаются более одного раза')
        if report['problems']:
            report['status']='blocked'
            return report,None
        wide=pairs.pivot(index='id',columns='level',values='value')
        eligible=wide.reindex(columns=[a,b]).dropna()
        report['n_pairs']=len(eligible)
        report['n_unpaired_subjects']=len(wide)-len(eligible)
        if report['n_unpaired_subjects']:
            warnings.append(f"Для парного теста нужны оба условия: неполных пациентов {report['n_unpaired_subjects']}")
        x,y=eligible[a].to_numpy(float),eligible[b].to_numpy(float)
        if len(x)<3:
            report['problems'].append('Для парного t-критерия требуется минимум три полные пары')
    else:
        if s['subject']:
            all_ids=rows[s['subject']].astype('string').str.strip()
            if all_ids.isna().any() or (all_ids=='').any():
                report['problems'].append('Отсутствует ID наблюдения: нельзя проверить независимость выборок')
            if all_ids.duplicated().any():
                report['problems'].append('Один пациент присутствует несколько раз: независимый тест недопустим')
        else:
            warnings.append('Ключ пациента не указан: независимость наблюдений не может быть подтверждена автоматически')
        x=val[c==a].to_numpy(float)
        y=val[c==b].to_numpy(float)
        if min(len(x),len(y))<3:
            report['problems'].append('Для сравнения требуется не менее трёх наблюдений в каждой группе')
    if not report['problems']:
        if s['design']=='paired':
            if np.all((y-x) == (y-x)[0]):
                report['problems'].append('Разности пар не изменяются; t-статистика не определена')
        else:
            if np.all(x == x[0]) and np.all(y == y[0]):
                report['problems'].append('Внутригрупповая вариация равна нулю; t-статистика не определена')
    if report['problems']:
        report['status']='blocked'
        return report,None
    if s['design']=='independent' and max(len(x),len(y))/min(len(x),len(y))>2:
        warnings.append('Размеры групп существенно различаются; используйте оценки и доверительные интервалы')
    if s['design']=='independent' and min(len(x),len(y)) < 10:
        warnings.append('Малые группы: проверьте распределение, выбросы и устойчивость доверительного интервала')
    if s['design']=='paired' and len(x)<10:
        warnings.append('Мало полных пар: проверьте распределение разностей и влиятельные значения')
    return report,(x,y)


def compute_result(df:pd.DataFrame,spec:dict)->dict:
    s=normalize_spec(spec)
    assessment,values=evaluate_design(df,s)
    if assessment['status']!='ready' or values is None:
        raise ValueError('Дизайн заблокирован: '+'; '.join(assessment['problems']))
    x,y=values
    diff=float(np.mean(y)-np.mean(x))
    if s['design']=='paired':
        d=y-x
        test=stats.ttest_rel(y,x)
        se=float(stats.sem(d)); degrees=float(len(d)-1)
        effect=float(np.mean(d)/np.std(d,ddof=1))
        effect_name='Cohen dz (парные разности)'
    else:
        test=stats.ttest_ind(y,x,equal_var=False)
        vx=float(np.var(x,ddof=1));vy=float(np.var(y,ddof=1))
        ax=vx/len(x);by=vy/len(y)
        se=math.sqrt(ax+by)
        degrees=(ax+by)**2/((ax*ax)/(len(x)-1)+(by*by)/(len(y)-1))
        pooled=math.sqrt(((len(x)-1)*vx+(len(y)-1)*vy)/(len(x)+len(y)-2))
        effect=float((diff/pooled)*(1-3/(4*(len(x)+len(y))-9))) if pooled else None
        effect_name='Hedges g (приближённая поправка на малую выборку)'
    margin=float(stats.t.ppf(1-s['alpha']/2,degrees)*se)
    result={'method':METHODS[s['design']], 'difference_b_minus_a':diff,
            'ci_low':diff-margin,'ci_high':diff+margin,
            'confidence_level':1-s['alpha'], 'test_statistic':float(test.statistic),
            'p_value':float(test.pvalue),'degrees_of_freedom':degrees,
            'effect_size':effect,'effect_size_name':effect_name,
            'mean_a':float(np.mean(x)),'mean_b':float(np.mean(y)),
            'std_a':float(np.std(x,ddof=1)),'std_b':float(np.std(y,ddof=1)),
            'n_a':len(x),'n_b':len(y),'n_pairs':len(x) if s['design']=='paired' else None,
            'assumptions_not_proven':['Независимость пациентов по дизайну',
                'Адекватность распределения исхода/разностей и применимость t-интервала',
                'Отсутствие неконтролируемого смешения причинных эффектов'],
            'interpretation_guard':'Это ассоциация/различие средних, не доказательство причинности или эквивалентности.'}
    if not all(math.isfinite(v) for k,v in result.items() if isinstance(v,float)):
        raise ValueError('Получен численно некорректный результат')
    return {'assessment':assessment,'result':result}


class StatisticalDesignEngine:
    def __init__(self, storage:ProjectStorage):
        self.storage=storage
        ResearchCore(storage)
        with storage._conn() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS sd_plans(
                id TEXT PRIMARY KEY,project_id TEXT NOT NULL,program_id TEXT NOT NULL,
                dataset_id TEXT NOT NULL, revision INTEGER NOT NULL,spec_json TEXT NOT NULL,
                created_at TEXT NOT NULL,updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id),
                FOREIGN KEY(program_id) REFERENCES rc_programs(id),
                FOREIGN KEY(dataset_id) REFERENCES datasets(id)
            );
            CREATE INDEX IF NOT EXISTS ix_sd_plans_scope ON sd_plans(project_id,program_id);
            CREATE TABLE IF NOT EXISTS sd_plan_history(
                plan_id TEXT NOT NULL,revision INTEGER NOT NULL,spec_json TEXT NOT NULL,saved_at TEXT NOT NULL,
                PRIMARY KEY(plan_id,revision),FOREIGN KEY(plan_id) REFERENCES sd_plans(id)
            );
            CREATE TABLE IF NOT EXISTS sd_runs(
                id TEXT PRIMARY KEY,plan_id TEXT NOT NULL,plan_revision INTEGER NOT NULL,
                dataset_version INTEGER NOT NULL,spec_hash TEXT NOT NULL,result_json TEXT NOT NULL,
                result_sha256 TEXT NOT NULL, created_at TEXT NOT NULL,FOREIGN KEY(plan_id) REFERENCES sd_plans(id)
            );
            ''')

    def _scope(self,db, pid, rid):
        row=db.execute('SELECT id FROM rc_programs WHERE project_id=? AND id=?',(_uuid(pid),_uuid(rid))).fetchone()
        if row is None:
            raise KeyError('Исследование не принадлежит проекту')

    def _plan(self, db, pid, rid, plan_id):
        self._scope(db,pid,rid)
        row=db.execute('SELECT * FROM sd_plans WHERE id=? AND project_id=? AND program_id=?',
                       (_uuid(plan_id),_uuid(pid),_uuid(rid))).fetchone()
        if not row:
            raise KeyError('Статистический план не найден')
        return row

    def _validate_refs(self,db,pid,rid,s):
        ds=self.storage.get_dataset(pid,s['dataset_id'])
        if s['dataset_version']>ds['current_version']:
            raise ValueError('Указанная версия источника ещё не существует')
        if s['hypothesis_id']:
            h=db.execute('SELECT id FROM rc_hypotheses WHERE id=? AND program_id=?',
                         (s['hypothesis_id'],_uuid(rid))).fetchone()
            if not h:raise ValueError('Гипотеза не принадлежит исследованию')
        return ds

    @staticmethod
    def _parse(row):
        d=dict(row);d['spec']=json.loads(d.pop('spec_json'));return d

    def list(self,pid,rid):
        with self.storage._conn() as db:
            self._scope(db,pid,rid)
            rows=db.execute('SELECT * FROM sd_plans WHERE project_id=? AND program_id=? ORDER BY created_at,id',
                            (_uuid(pid),_uuid(rid))).fetchall()
        return [self._with_state(pid,self._parse(r)) for r in rows]

    def _with_state(self,pid,plan):
        current=self.storage.get_dataset(pid,plan['dataset_id'])['current_version']
        return {**plan,'stale':current!=plan['spec']['dataset_version'],'current_dataset_version':current}

    def get(self,pid,rid,plan_id):
        with self.storage._conn() as db:row=self._plan(db,pid,rid,plan_id)
        return self._with_state(pid,self._parse(row))

    def preview(self,pid,rid,spec):
        s=normalize_spec(spec)
        with self.storage._conn() as db:
            self._scope(db,pid,rid)
            ds=self._validate_refs(db,pid,rid,s)
        if s['dataset_version'] != ds['current_version']:
            raise ConflictError('Историческая версия не является текущей; сначала обновите план')
        frame=self.storage.load_dataset(pid,s['dataset_id'],s['dataset_version'])
        assessment,_=evaluate_design(frame,s)
        return {'spec':s,'assessment':assessment,'dataset_version':s['dataset_version']}

    def create(self,pid,rid,spec):
        preview=self.preview(pid,rid,spec)
        if preview['assessment']['status'] != 'ready':
            raise ValueError('Нельзя сохранить заблокированный план: '+'; '.join(preview['assessment']['problems']))
        s=preview['spec'];id=str(uuid4());now=_now()
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            self._scope(db,pid,rid)
            ds=self._validate_refs(db,pid,rid,s)
            if ds['current_version']!=s['dataset_version']:
                raise ConflictError('Исходная таблица обновилась до сохранения плана')
            db.execute('INSERT INTO sd_plans VALUES (?,?,?,?,?,?,?,?)',
                       (id,_uuid(pid),_uuid(rid),s['dataset_id'],1,_encode(s),now,now))
            db.execute('INSERT INTO sd_plan_history VALUES (?,?,?,?)',(id,1,_encode(s),now))
        return self.get(pid,rid,id)

    def update(self,pid,rid,plan_id,expected_revision,spec):
        s=normalize_spec(spec)
        assessment=self.preview(pid,rid,s)
        if assessment['assessment']['status'] != 'ready':
            raise ValueError('Нельзя сохранить заблокированный план: '+'; '.join(assessment['assessment']['problems']))
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            row=self._plan(db,pid,rid,plan_id)
            if type(expected_revision) is not int or row['revision']!=expected_revision:
                raise ConflictError('План изменён. Обновите его перед сохранением')
            if row['dataset_id']!=s['dataset_id']:
                raise ValueError('Для другого набора данных создайте новый план')
            self._validate_refs(db,pid,rid,s)
            now=_now();next_revision=expected_revision+1
            db.execute('UPDATE sd_plans SET revision=?,spec_json=?,updated_at=? WHERE id=?',
                       (next_revision,_encode(s),now,row['id']))
            db.execute('INSERT INTO sd_plan_history VALUES (?,?,?,?)',
                       (row['id'],next_revision,_encode(s),now))
        return self.get(pid,rid,plan_id)

    def run(self,pid,rid,plan_id,expected_revision):
        with self.storage._conn() as db:
            row=self._plan(db,pid,rid,plan_id)
            if type(expected_revision) is not int or row['revision']!=expected_revision:
                raise ConflictError('План изменён до запуска анализа')
            s=json.loads(row['spec_json'])
        ds=self.storage.get_dataset(pid,s['dataset_id'])
        if ds['current_version']!=s['dataset_version']:
            raise ConflictError('Данные изменились; сначала пересмотрите и обновите план')
        computation=compute_result(self.storage.load_dataset(pid,s['dataset_id'],s['dataset_version']),s)
        now=_now();run_id=str(uuid4())
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            current=self._plan(db,pid,rid,plan_id)
            ds=self._validate_refs(db,pid,rid,s)
            if current['revision']!=expected_revision or ds['current_version']!=s['dataset_version']:
                raise ConflictError('План или источник изменились во время расчёта')
            payload=_encode(computation)
            db.execute('INSERT INTO sd_runs VALUES (?,?,?,?,?,?,?,?)',
                       (run_id,current['id'],current['revision'],s['dataset_version'],
                        hashlib.sha256(current['spec_json'].encode()).hexdigest(),payload,
                        hashlib.sha256(payload.encode('utf-8')).hexdigest(),now))
        return self.get_run(pid,rid,plan_id,run_id)

    def runs(self,pid,rid,plan_id):
        plan=self.get(pid,rid,plan_id)
        with self.storage._conn() as db:
            rows=db.execute('SELECT * FROM sd_runs WHERE plan_id=? ORDER BY created_at DESC,id',(_uuid(plan_id),)).fetchall()
        return [self._run_status(plan,dict(r)) for r in rows]

    @staticmethod
    def _run_status(plan,row):
        d=dict(row);d['result']=json.loads(d.pop('result_json'))
        d['stale']=plan['stale'] or row['plan_revision']!=plan['revision']
        return d

    def get_run(self,pid,rid,plan_id,run_id):
        plan=self.get(pid,rid,plan_id)
        with self.storage._conn() as db:
            row=db.execute('SELECT * FROM sd_runs WHERE id=? AND plan_id=?',(_uuid(run_id),_uuid(plan_id))).fetchone()
        if not row:raise KeyError('Расчёт не найден в плане')
        return self._run_status(plan,dict(row))
