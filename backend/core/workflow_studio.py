"""Workflow Studio 2.4: scoped, version-pinned, deterministic, non-eval DAGs.

Execution is in memory. Runs store small numerical summaries and provenance, not
row-level data. Exporting one transformed node is an explicit, audited action.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import re
from uuid import UUID, uuid4

import numpy as np
import pandas as pd

from core.project_storage import ProjectStorage, ConflictError
from core.missing_cleanup import cleanup_preview, without_positions
from core.safe_formulas import derived_preview
from core.statistical_design import compute_result
from core.analysis_safety import identifier_hints
from core.workflow_comparison import compare_branches
from scipy import stats
from core.spearman import spearman_test, describe_p
from core.exact_values import records as exact_records

KIND_ARITY = {'source': 0, 'select': 1, 'filter': 1, 'drop_missing': 1,
              'derive': 1, 'merge': 2, 'describe': 1, 'welch': 1,
              'paired': 1, 'correlation': 1, 'chart': 1}
TRANSFORMS = {'source', 'select', 'filter', 'drop_missing', 'derive', 'merge'}
ANALYSES = {'describe', 'welch', 'paired', 'correlation', 'chart'}
ID_PATTERN = re.compile(r'^[A-Za-z][A-Za-z0-9_-]{0,39}$')
MAX_NODES = 24
MAX_ROWS = 200_000
MAX_CELLS = 8_000_000


def _stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _digest(obj):
    return sha256(_json(obj).encode('utf-8')).hexdigest()


def _limited(frame: pd.DataFrame):
    if len(frame) > MAX_ROWS or frame.size > MAX_CELLS:
        raise ValueError('В цепочке превышен лимит: 200 000 строк или 8 млн ячеек')
    if frame.columns.has_duplicates:
        raise ValueError('Столбцы результата должны иметь уникальные имена')
    return frame


def _json_number(value):
    f = float(value)
    return f if math.isfinite(f) else None


def _preview(frame: pd.DataFrame, limit=8):
    # JSON data is returned ONLY to the requesting local browser, never persisted in wf_runs.
    return exact_records(frame.head(limit))


def _numeric_column(df, column, *, exclude_identifiers=True):
    if not isinstance(column, str) or column not in df.columns:
        raise ValueError('Выбранный числовой показатель отсутствует')
    if exclude_identifiers and column in identifier_hints(df):
        raise ValueError(f'«{column}» похож на идентификатор, не используйте его как количественный показатель')
    raw = df[column]
    series = pd.to_numeric(raw, errors='coerce').replace([np.inf, -np.inf], np.nan)
    invalid = raw.notna() & series.isna() & raw.astype('string').str.strip().ne('').fillna(False)
    if invalid.any():
        raise ValueError(f'«{column}» содержит нечисловые значения; явно исправьте или исключите их')
    return series


def _correlation(frame, cfg):
    xcol, ycol = cfg.get('x'), cfg.get('y')
    if xcol == ycol:
        raise ValueError('Для корреляции выберите два разных показателя')
    x, y = _numeric_column(frame, xcol), _numeric_column(frame, ycol)
    subject = cfg.get('subject', '')
    if subject:
        if subject not in frame.columns:
            raise ValueError('Ключ наблюдения отсутствует')
        ids = frame[subject].astype('string').str.strip()
        if ids.isna().any() or ids.eq('').any() or ids.duplicated().any():
            raise ValueError('Корреляция требует независимых наблюдений; повторяющиеся или пустые ID обнаружены')
    method = cfg.get('method', 'pearson')
    if method not in ('pearson', 'spearman'):
        raise ValueError('Метод корреляции должен быть Pearson или Spearman')
    complete = pd.DataFrame({'x': x, 'y': y}).dropna()
    n = len(complete)
    if n < 4:
        raise ValueError('Для корреляции требуется не менее четырёх полных пар значений')
    if complete['x'].nunique() < 2 or complete['y'].nunique() < 2:
        raise ValueError('Корреляция не определена для постоянного показателя')
    meta = {}
    if method == 'spearman':
        coefficient, p, meta = spearman_test(complete['x'], complete['y'])
    else:
        coefficient, p = stats.pearsonr(complete['x'], complete['y'])
    if not math.isfinite(float(coefficient)) or not math.isfinite(float(p)):
        raise ValueError('Корреляция не определена для этих данных')
    result = {'method':method, 'x':xcol, 'y':ycol, 'n':n,
              'missing_pairs':len(frame)-n, 'coefficient':float(coefficient),
              'p_value':float(p), 'unit_of_analysis':'строка наблюдения'}
    if method == 'pearson' and n > 3:
        # Asymptotic Fisher z interval, not valid for arbitrary dependent sampling.
        if abs(coefficient) == 1:
            result['ci_95_approx'] = [float(coefficient), float(coefficient)]
        else:
            z = np.arctanh(coefficient)
            margin = stats.norm.ppf(0.975) / math.sqrt(n - 3)
            result['ci_95_approx'] = [float(np.tanh(z-margin)), float(np.tanh(z+margin))]
    result.update(meta)
    warnings=[describe_p(meta)] if meta else []
    if not subject: warnings.append('ID не задан: независимость наблюдений не проверена')
    if n < 10: warnings.append('Малая выборка: оценка корреляции может быть неустойчивой')
    if len(frame) > n: warnings.append('Корреляция рассчитана по полным парам значений (complete cases)')
    result['warnings']=warnings
    return result


def _chart(frame, cfg):
    kind = cfg.get('chart_type', 'histogram')
    col = cfg.get('column')
    x = _numeric_column(frame, col)
    if kind == 'histogram':
        bins=cfg.get('bins', 10)
        if type(bins) is not int or not 3 <= bins <= 24:
            raise ValueError('Количество интервалов гистограммы: от 3 до 24')
        valid=x.dropna()
        if len(valid)<3:
            raise ValueError('Для гистограммы требуется не менее трёх числовых значений')
        edges = np.histogram_bin_edges(valid.to_numpy(), bins=bins)
        counts, edges = np.histogram(valid.to_numpy(), bins=edges)
        items=[{'label':f'{a:.3g} – {b:.3g}', 'value':int(n)} for n,a,b in zip(counts,edges[:-1],edges[1:])]
        return {'chart_type':kind,'column':col,'n':len(valid),'missing':len(frame)-len(valid),
                'items':items,'title':f'Распределение: {col}'}
    if kind == 'group_mean':
        group=cfg.get('group')
        if not isinstance(group,str) or group not in frame.columns or group==col:
            raise ValueError('Выберите отдельную категориальную переменную для группировки')
        grouped = pd.DataFrame({'group':frame[group].astype('string').str.strip(),'value':x})
        grouped=grouped.dropna()
        grouped=grouped[grouped['group']!='']
        if grouped['group'].nunique()>12:
            raise ValueError('Для графика средних допускается не более 12 категорий')
        entries=[]
        for name, sub in grouped.groupby('group',sort=True):
            if len(sub)<3:
                raise ValueError('Для диаграммы по группам нужно минимум три записи на каждую категорию')
            entries.append({'label':str(name)[:60], 'value':float(sub['value'].mean()),'n':len(sub),
                            'sd':_json_number(sub['value'].std(ddof=1))})
        if not entries:
            raise ValueError('Нет подходящих групп для визуализации')
        return {'chart_type':kind,'column':col,'group':group,'items':entries,
                'missing':len(frame)-len(grouped),'title':f'Средние значения «{col}» по «{group}»'}
    raise ValueError('Поддержаны гистограмма и средние по группам')


def _contract(frame):
    # Small structural summary, no individual values and no personally identifying content.
    return {'rows':len(frame),'columns':[{'name':str(c),'type':('numeric' if pd.api.types.is_numeric_dtype(frame[c]) else 'categorical'),
                  'missing':int(frame[c].isna().sum())} for c in list(frame.columns)[:80]]}


def _list_columns(df, names, *, allow_empty=False):
    if not isinstance(names, list) or (not names and not allow_empty) or len(names) > 80:
        raise ValueError('Выберите допустимый список столбцов (максимум 80)')
    if any(not isinstance(c, str) or c not in df.columns for c in names) or len(names) != len(set(names)):
        raise ValueError('Столбец не найден или повторяется')
    return names


def _filter(df, settings):
    col = settings.get('column')
    if not isinstance(col, str) or col not in df.columns:
        raise ValueError('Для фильтра укажите существующий столбец')
    op = settings.get('operator')
    if op not in ('eq','ne','gt','ge','lt','le','contains','missing','present'):
        raise ValueError('Неизвестный оператор фильтра')
    series = df[col]
    if op in ('missing','present'):
        missing = series.isna()
        if pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series):
            missing = missing | series.astype('string').str.strip().eq('').fillna(False)
        mask = missing if op == 'missing' else ~missing
    elif op == 'contains':
        value = settings.get('value')
        if not isinstance(value, str) or not value or len(value)>160:
            raise ValueError('Для текстового поиска задайте строку до 160 символов')
        mask = series.astype('string').str.contains(value, case=False, regex=False, na=False)
    elif op in ('gt','ge','lt','le'):
        try:
            value = float(settings.get('value'))
            if not math.isfinite(value): raise ValueError()
        except (ValueError, TypeError):
            raise ValueError('Для числового фильтра нужно конечное число') from None
        numeric = pd.to_numeric(series, errors='coerce')
        fn = {'gt': numeric.gt, 'ge': numeric.ge, 'lt': numeric.lt, 'le': numeric.le}[op]
        mask = fn(value).fillna(False)
    else:
        value = settings.get('value')
        if not isinstance(value, (str,int,float,bool)) or len(str(value))>160:
            raise ValueError('Недопустимое значение сравнения')
        # Equality needs to respect the actual dtype. A float column containing
        # 1.0 must match a typed filter value '1', and an integer column with 1
        # must match '1.0'. Text/ID columns, including '001', remain exact text:
        # never coerce identifiers, so '001' and '1' stay distinct.
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            try:
                number = float(str(value).replace(',', '.'))
            except (TypeError, ValueError, OverflowError):
                number = float('nan')
            if math.isfinite(number):
                mask = series.eq(number).fillna(False)
            else:
                mask = pd.Series(False, index=series.index)
        else:
            mask = series.astype('string').eq(str(value)).fillna(False)
        if op == 'ne': mask = ~mask & series.notna()
    return df.loc[mask].reset_index(drop=True).copy()


def _normalize(spec):
    if not isinstance(spec,dict) or set(spec)-{'name','description','nodes'}:
        raise ValueError('Описание workflow содержит неизвестные поля')
    name = spec.get('name','')
    if not isinstance(name,str) or not (1 <= len(name.strip()) <= 120):
        raise ValueError('Название workflow должно содержать 1–120 символов')
    description = spec.get('description','')
    if not isinstance(description,str) or len(description)>500:
        raise ValueError('Описание workflow слишком длинное')
    nodes = spec.get('nodes')
    if not isinstance(nodes,list) or not (1 <= len(nodes) <= MAX_NODES):
        raise ValueError(f'Нужно от 1 до {MAX_NODES} узлов')
    index = {}
    result=[]
    for node in nodes:
        if not isinstance(node,dict) or set(node)-{'id','kind','inputs','config','x','y','label'}:
            raise ValueError('Недопустимое описание узла')
        ident = node.get('id')
        kind = node.get('kind')
        if not isinstance(ident,str) or not ID_PATTERN.fullmatch(ident) or ident in index:
            raise ValueError('Идентификаторы узлов должны быть уникальными и безопасными')
        if not isinstance(kind,str) or kind not in KIND_ARITY:
            raise ValueError('Неподдерживаемый тип узла')
        inputs = node.get('inputs',[])
        if not isinstance(inputs,list) or len(inputs)!=KIND_ARITY[kind] or any(not isinstance(x,str) for x in inputs) or len(set(inputs))!=len(inputs) or ident in inputs:
            raise ValueError(f'Узел {ident}: неправильное количество входов или самоссылка')
        config = node.get('config',{})
        if not isinstance(config,dict) or len(_json(config))>2000:
            raise ValueError('Параметры узла слишком велики')
        label = node.get('label',kind)
        if not isinstance(label,str) or len(label)>100:
            raise ValueError('Недопустимая подпись узла')
        x,y = node.get('x',0),node.get('y',0)
        if any(type(v) not in (int,float) or not math.isfinite(v) or v<0 or v>3000 for v in (x,y)):
            raise ValueError('Координаты узла должны быть ограниченными')
        cleaned = {'id':ident,'kind':kind,'inputs':inputs,'config':config,'label':label,'x':round(x,1),'y':round(y,1)}
        index[ident] = cleaned
        result.append(cleaned)
    if not any(n['kind']=='source' for n in result):
        raise ValueError('Графу требуется хотя бы один источник данных')
    for n in result:
        if any(i not in index for i in n['inputs']):
            raise ValueError(f'Узел {n["id"]}: вход не найден')
    # Analysis nodes are terminals: passing them onward would accidentally reuse their
    # untouched upstream DataFrame and disguise a statistical result as a transform.
    for n in result:
        if any(index[i]["kind"] in ANALYSES for i in n["inputs"]):
            raise ValueError("Статистический или графический узел — конечный. Подключайте следующие операции к исходной таблице")
    # Topological sort with stable persisted node order, no recursive traversal.
    pending = {n['id']: set(n['inputs']) for n in result}
    order=[]
    while pending:
        ready=[ident for ident, deps in pending.items() if not deps]
        if not ready:
            raise ValueError('В графе обнаружен цикл; замкнутые цепочки запрещены')
        for ident in ready:
            order.append(index[ident]);del pending[ident]
            for deps in pending.values():deps.discard(ident)
    return {'name':name.strip(),'description':description.strip(),'nodes':result},order


class WorkflowStudio:
    def __init__(self, storage: ProjectStorage):
        self.storage=storage
        with storage._conn() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS wf_workflows (
              id TEXT PRIMARY KEY, project_id TEXT NOT NULL, revision INTEGER NOT NULL,
              spec_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
              FOREIGN KEY(project_id) REFERENCES projects(id));
            CREATE TABLE IF NOT EXISTS wf_history (
              workflow_id TEXT NOT NULL, revision INTEGER NOT NULL, spec_json TEXT NOT NULL,
              saved_at TEXT NOT NULL,PRIMARY KEY(workflow_id,revision),
              FOREIGN KEY(workflow_id) REFERENCES wf_workflows(id));
            CREATE TABLE IF NOT EXISTS wf_runs (
              id TEXT PRIMARY KEY,workflow_id TEXT NOT NULL, revision INTEGER NOT NULL,
              spec_hash TEXT NOT NULL, sources_json TEXT NOT NULL, results_json TEXT NOT NULL, result_sha256 TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL, FOREIGN KEY(workflow_id) REFERENCES wf_workflows(id));
            CREATE TABLE IF NOT EXISTS wf_published (
              run_id TEXT NOT NULL,node_id TEXT NOT NULL,dataset_id TEXT NOT NULL,
              created_at TEXT NOT NULL,PRIMARY KEY(run_id,node_id),
              FOREIGN KEY(run_id) REFERENCES wf_runs(id),
              FOREIGN KEY(dataset_id) REFERENCES datasets(id));
            CREATE TABLE IF NOT EXISTS wf_research_links (
              workflow_id TEXT PRIMARY KEY, program_id TEXT NOT NULL, hypothesis_id TEXT,
              workflow_revision INTEGER NOT NULL, updated_at TEXT NOT NULL,
              FOREIGN KEY(workflow_id) REFERENCES wf_workflows(id),
              FOREIGN KEY(program_id) REFERENCES rc_programs(id));
            CREATE INDEX IF NOT EXISTS ix_wf_project ON wf_workflows(project_id);
            CREATE INDEX IF NOT EXISTS ix_wf_runs ON wf_runs(workflow_id);
            ''')
            columns = {row['name'] for row in db.execute('PRAGMA table_info(wf_runs)')}
            if 'result_sha256' not in columns:
                db.execute("ALTER TABLE wf_runs ADD COLUMN result_sha256 TEXT NOT NULL DEFAULT ''")
                # Old experimental rows are quarantined by diagnostic checks until verified.

    def _source_versions(self,pid,order):
        manifests=[]
        for node in order:
            if node['kind']!='source':continue
            cfg=node['config']
            did=cfg.get('dataset_id'); version=cfg.get('version')
            if not isinstance(did,str) or type(version) is not int or version<1:
                raise ValueError('Источник: требуется ID набора и закреплённая версия')
            ds=self.storage.get_dataset(pid,did)
            versions=self.storage.list_versions(pid,did)
            entry=next((v for v in versions if v['number']==version),None)
            if entry is None:
                raise ValueError('Закреплённая версия источника не найдена')
            manifests.append({'node_id':node['id'],'dataset_id':did,'version':version,
                              'sha256':entry['sha256'],'current_version':ds['current_version'],
                              'stale': ds['current_version']!=version})
        return manifests

    def _execute(self,pid,spec,*,allow_stale=False):
        normalized,order=_normalize(spec)
        sources=self._source_versions(pid,order)
        if any(item['stale'] for item in sources) and not allow_stale:
            raise ConflictError('Исходная таблица обновилась. Пересмотрите закреплённые версии источников')
        frames={}; summaries=[]; previews={}
        for node in order:
            ident, kind, cfg=node['id'],node['kind'],node['config']
            inputs=[frames[key] for key in node['inputs']]
            record={'node_id':ident,'kind':kind,'label':node['label']}
            if kind=='source':
                frame=self.storage.load_dataset(pid,cfg['dataset_id'],cfg['version'])
            elif kind=='select':
                frame=inputs[0][_list_columns(inputs[0],cfg.get('columns'))].copy()
            elif kind=='filter':
                frame=_filter(inputs[0],cfg)
            elif kind=='drop_missing':
                pre=cleanup_preview(inputs[0],cfg,dataset_id='workflow:'+ident,version=1)
                frame=without_positions(inputs[0],pre['_positions'])
                record['removed']=pre['removed']
            elif kind=='derive':
                base=inputs[0]
                p=derived_preview(base,formula=cfg.get('formula'),target=cfg.get('target'),dataset_id='workflow:'+ident,version=1)
                frame=base.copy()
                frame[cfg['target']]=p['_values'].to_numpy()
                record['missing_derived']=p['missing_result']
            elif kind=='merge':
                left,right=inputs
                a,b=cfg.get('left_key'),cfg.get('right_key')
                how=cfg.get('how','inner')
                if how not in ('inner','left') or a not in left.columns or b not in right.columns:
                    raise ValueError('Объединение: неверные ключи или тип соединения')
                if left[a].isna().any() or right[b].isna().any() or left[a].duplicated().any() or right[b].duplicated().any():
                    raise ValueError('Объединение допускает только уникальные непустые ключи с обеих сторон (1:1)')
                frame=left.merge(right,how=how,left_on=a,right_on=b,
                                 suffixes=('_left','_right'),validate='one_to_one',sort=False)
                record['unmatched_left']=len(left)-len(frame) if how=='inner' else int(frame[b].isna().sum()) if a!=b else None
            elif kind=='describe':
                frame=inputs[0]
                names=_list_columns(frame,cfg.get('columns'))
                if len(names)>20:raise ValueError('Описательная статистика: не более 20 показателей')
                desc=[]
                for col in names:
                    raw=frame[col]
                    x=pd.to_numeric(raw,errors='coerce').replace([np.inf,-np.inf],np.nan)
                    if (raw.notna() & x.isna() & raw.astype('string').str.strip().ne('').fillna(False)).any():
                        raise ValueError(f'Для описательной статистики «{col}» содержит текстовые значения')
                    valid=x.dropna()
                    desc.append({'column':col,'n':len(valid),'missing':len(frame)-len(valid),
                                 'mean':_json_number(valid.mean()) if len(valid) else None,
                                 'sd':_json_number(valid.std(ddof=1)) if len(valid)>1 else None,
                                 'median':_json_number(valid.median()) if len(valid) else None})
                record['statistics']=desc
            elif kind in ('welch','paired'):
                frame=inputs[0]
                spec={'title':node['label'] or 'Сравнение двух групп',
                      'dataset_id':sources[0]['dataset_id'],'dataset_version':sources[0]['version'],
                      'design':'paired' if kind=='paired' else 'independent',
                      'outcome':cfg.get('outcome'),'condition':cfg.get('condition'),
                      'level_a':str(cfg.get('level_a','')),'level_b':str(cfg.get('level_b','')),
                      'subject':cfg.get('subject',''),'alpha':cfg.get('alpha',0.05)}
                record['statistics']=compute_result(frame,spec)
            elif kind=='correlation':
                frame=inputs[0]
                record['statistics']=_correlation(frame,cfg)
            elif kind=='chart':
                frame=inputs[0]
                record['chart']=_chart(frame,cfg)
            else:raise ValueError('Неизвестная операция')
            _limited(frame)
            frames[ident]=frame
            record.update({'rows':len(frame),'columns':len(frame.columns), 'contract':_contract(frame)})
            summaries.append(record)
            if kind in TRANSFORMS:
                previews[ident]={'columns':list(frame.columns)[:80],'rows':_preview(frame)}
        return normalized,sources,summaries,previews,frames

    def preview(self,pid,spec):
        self.storage.get_project(pid)
        normalized,sources,results,previews,_=self._execute(pid,spec)
        return {'spec':normalized,'sources':sources,'nodes':results,'previews':previews,
                'spec_hash':_digest(normalized),'comparisons':compare_branches(normalized, results),'persisted':False}

    def list(self,pid):
        self.storage.get_project(pid)
        with self.storage._conn() as db:
            rows=db.execute('SELECT * FROM wf_workflows WHERE project_id=? ORDER BY updated_at DESC',(pid,)).fetchall()
        return [self._present(pid,r) for r in rows]

    def _present(self,pid,row):
        spec=json.loads(row['spec_json']); _,order=_normalize(spec)
        sources=self._source_versions(pid,order)
        return {'id':row['id'],'project_id':pid,'revision':row['revision'],'spec':spec,
                'research_link':self.research_link(pid,row['id']),
                'sources':sources,'stale':any(s['stale'] for s in sources),
                'created_at':row['created_at'],'updated_at':row['updated_at']}

    def research_link(self,pid,wid):
        with self.storage._conn() as db:
            link=db.execute('SELECT * FROM wf_research_links WHERE workflow_id=?',(wid,)).fetchone()
            if not link:return None
            wf=db.execute('SELECT revision FROM wf_workflows WHERE id=? AND project_id=?',(wid,pid)).fetchone()
            if wf is None:return None
            return {'program_id':link['program_id'],'hypothesis_id':link['hypothesis_id'],
                    'workflow_revision':link['workflow_revision'],
                    'stale':link['workflow_revision']!=wf['revision'],
                    'updated_at':link['updated_at']}

    def attach(self,pid,wid,program_id,hypothesis_id=None):
        from core.project_storage import _uuid
        wf=self.get(pid,wid)
        program_id=str(_uuid(program_id))
        hypothesis_id=str(_uuid(hypothesis_id)) if hypothesis_id else None
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            found=db.execute('SELECT 1 FROM rc_programs WHERE id=? AND project_id=?',(program_id,pid)).fetchone()
            if not found:raise KeyError('Исследовательская программа не принадлежит этому проекту')
            if hypothesis_id and not db.execute('SELECT 1 FROM rc_hypotheses WHERE id=? AND program_id=?',(hypothesis_id,program_id)).fetchone():
                raise KeyError('Гипотеза не принадлежит выбранной исследовательской программе')
            db.execute('INSERT INTO wf_research_links VALUES(?,?,?,?,?) ON CONFLICT(workflow_id) DO UPDATE SET program_id=excluded.program_id,hypothesis_id=excluded.hypothesis_id,workflow_revision=excluded.workflow_revision,updated_at=excluded.updated_at',
                       (wid,program_id,hypothesis_id,wf['revision'],_stamp()))
        return self.research_link(pid,wid)

    def get(self,pid,wid):
        self.storage.get_project(pid)
        try: UUID(wid)
        except (ValueError,AttributeError,TypeError):raise ValueError('Некорректный ID workflow') from None
        with self.storage._conn() as db:
            row=db.execute('SELECT * FROM wf_workflows WHERE id=? AND project_id=?',(wid,pid)).fetchone()
        if row is None:raise KeyError('Workflow не найден в проекте')
        return self._present(pid,row)

    def save(self,pid,spec,*,workflow_id=None,expected_revision=None):
        self.storage.get_project(pid)
        normalized,order=_normalize(spec)
        self._source_versions(pid,order)
        stamp=_stamp()
        if workflow_id is None:
            wid=str(uuid4())
            with self.storage._conn() as db:
                db.execute('BEGIN IMMEDIATE')
                db.execute('INSERT INTO wf_workflows VALUES(?,?,?,?,?,?)',(wid,pid,1,_json(normalized),stamp,stamp))
                db.execute('INSERT INTO wf_history VALUES(?,?,?,?)',(wid,1,_json(normalized),stamp))
        else:
            self.get(pid,workflow_id)
            if type(expected_revision) is not int:
                raise ValueError('Укажите ожидаемую ревизию для обновления workflow')
            wid=workflow_id
            with self.storage._conn() as db:
                db.execute('BEGIN IMMEDIATE')
                row=db.execute('SELECT revision FROM wf_workflows WHERE id=? AND project_id=?',(wid,pid)).fetchone()
                if row is None:raise KeyError('Workflow не найден')
                if row['revision']!=expected_revision:raise ConflictError('Workflow изменён в другом окне')
                rev=row['revision']+1
                db.execute('UPDATE wf_workflows SET revision=?, spec_json=?, updated_at=? WHERE id=?',
                           (rev,_json(normalized),stamp,wid))
                db.execute('INSERT INTO wf_history VALUES(?,?,?,?)',(wid,rev,_json(normalized),stamp))
        return self.get(pid,wid)

    def history(self,pid,wid):
        self.get(pid,wid)
        with self.storage._conn() as db:
            rows=db.execute('SELECT * FROM wf_history WHERE workflow_id=? ORDER BY revision DESC',(wid,)).fetchall()
        return [{'revision':r['revision'],'saved_at':r['saved_at'],'spec':json.loads(r['spec_json'])} for r in rows]

    def run(self,pid,wid,*,expected_revision):
        workflow=self.get(pid,wid)
        if type(expected_revision) is not int or expected_revision!=workflow['revision']:
            raise ConflictError('Ревизия workflow изменилась: обновите схему')
        spec,sources,results,previews,_=self._execute(pid,workflow['spec'])
        rid=str(uuid4());stamp=_stamp();h=_digest(spec)
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            current=db.execute('SELECT revision, spec_json FROM wf_workflows WHERE id=? AND project_id=?',(wid,pid)).fetchone()
            if current is None or current['revision']!=expected_revision or _digest(json.loads(current['spec_json']))!=h:
                raise ConflictError('Workflow изменён во время расчёта')
            for s in sources:
                state=db.execute('SELECT current_version FROM datasets WHERE id=? AND project_id=?',(s['dataset_id'],pid)).fetchone()
                if state is None or state['current_version']!=s['version']:
                    raise ConflictError('Таблица изменилась во время расчёта')
            db.execute('INSERT INTO wf_runs VALUES(?,?,?,?,?,?,?,?)',
                       (rid,wid,expected_revision,h,_json(sources),_json(results),_digest(results),stamp))
        return {'id':rid,'workflow_id':wid,'revision':expected_revision,'spec_hash':h,
                'sources':sources,'nodes':results,'previews':previews,'comparisons':compare_branches(spec, results),'created_at':stamp,'persisted':True}

    def runs(self,pid,wid):
        wf=self.get(pid,wid)
        with self.storage._conn() as db:
            rows=db.execute('SELECT * FROM wf_runs WHERE workflow_id=? ORDER BY created_at DESC,id DESC',(wid,)).fetchall()
            historical={r['revision']:json.loads(r['spec_json']) for r in db.execute(
                'SELECT revision,spec_json FROM wf_history WHERE workflow_id=?',(wid,)).fetchall()}
        out=[]
        for r in rows:
            sources=json.loads(r['sources_json'])
            current=[]
            for s in sources:
                try:current.append(self.storage.get_dataset(pid,s['dataset_id'])['current_version']==s['version'])
                except (KeyError, ValueError):current.append(False)
            results=json.loads(r['results_json'])
            integrity_ok=r['result_sha256']==_digest(results)
            spec=historical.get(r['revision'])
            # Historical comparisons are rebuilt only if the exact saved
            # revision matches the run's pinned specification checksum.
            comparison=(compare_branches(spec,results)
                        if integrity_ok and spec is not None and _digest(spec)==r['spec_hash']
                        else None)
            out.append({'id':r['id'],'workflow_id':wid,'revision':r['revision'],
                        'created_at':r['created_at'],'spec_hash':r['spec_hash'],
                        'stale':r['revision']!=wf['revision'] or not all(current),
                        'sources':sources,'nodes':results,'comparisons':comparison,
                        'integrity_ok':integrity_ok})
        return out

    def publish(self,pid,wid,run_id,node_id,name):
        wf=self.get(pid,wid)
        if not isinstance(name,str) or not (1<=len(name.strip())<=100):
            raise ValueError('Укажите название результирующей таблицы')
        try:UUID(run_id)
        except (TypeError, ValueError):raise ValueError('Некорректный запуск') from None
        with self.storage._conn() as db:
            r=db.execute('SELECT * FROM wf_runs WHERE id=? AND workflow_id=?',(run_id,wid)).fetchone()
            existing=db.execute('SELECT dataset_id FROM wf_published WHERE run_id=? AND node_id=?',(run_id,node_id)).fetchone()
        if r is None:raise KeyError('Запуск workflow не найден')
        if existing:raise ConflictError('Этот узел запуска уже опубликован; повторное создание запрещено')
        if r['revision']!=wf['revision'] or r['spec_hash']!=_digest(wf['spec']):
            raise ConflictError('Изменённый workflow нужно запустить заново')
        node=next((n for n in wf['spec']['nodes'] if n['id']==node_id),None)
        if node is None or node['kind'] not in TRANSFORMS:
            raise ValueError('Можно публиковать только узел с таблицей, не статистический результат')
        _,sources,_,_,frames=self._execute(pid,wf['spec'])
        df=frames[node_id]
        if not len(df):raise ValueError('Нельзя публиковать пустую результирующую таблицу')
        # Save results to a new immutable dataset and provenance metadata in SAME SQL transaction.
        raw=df.to_csv(index=False).encode('utf-8-sig')
        def finalize(db,dataset_id):
            current=db.execute('SELECT revision FROM wf_workflows WHERE id=? AND project_id=?',(wid,pid)).fetchone()
            if current is None or current['revision']!=r['revision']:
                raise ConflictError('Workflow изменился во время публикации')
            for s in sources:
                state=db.execute('SELECT current_version FROM datasets WHERE id=? AND project_id=?',(s['dataset_id'],pid)).fetchone()
                if state is None or state['current_version']!=s['version']:
                    raise ConflictError('Источник изменился во время публикации')
            db.execute('INSERT INTO wf_published VALUES(?,?,?,?)',(run_id,node_id,dataset_id,_stamp()))
        return self.storage.add_dataset(pid,name.strip().removesuffix('.csv')+'.csv',raw,df,finalize=finalize)
