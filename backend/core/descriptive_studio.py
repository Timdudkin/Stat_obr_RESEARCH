"""Descriptive Statistics Studio 2.7 — domain-agnostic, read-only statistics.

All user-controlled column names are checked against the actual DataFrame.
No arbitrary expression execution. Raw observations are not emitted in results.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
import json
import math
import re

import numpy as np
import pandas as pd
from scipy import stats

from core.project_storage import ProjectStorage, ConflictError
from core.analysis_safety import identifier_hints

MAX_SELECTED = 300
MAX_GROUPS = 16
MAX_GROUP_COLUMNS = 3
MAX_GROUP_COMBINATIONS = 24
MAX_CATEGORIES = 80
METRIC_KEYS = ('n','missing','mean','median','mode','sd','variance','min','max',
               'range','q1','q3','iqr','cv','skewness','kurtosis','se','ci95_low','ci95_high')


def _finite(v):
    try:
        a = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return a if math.isfinite(a) else None


def _is_missing(s: pd.Series) -> pd.Series:
    """NaN, empty/whitespace and ±Inf in numeric data are missing for analysis."""
    mask = s.isna()
    if pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s):
        mask = mask | s.astype('string').str.strip().eq('').fillna(False)
    if pd.api.types.is_numeric_dtype(s):
        mask = mask | ~np.isfinite(pd.to_numeric(s, errors='coerce').astype(float))
    return mask.fillna(True)


def _types(frame: pd.DataFrame, dictionary: dict | None = None) -> list[dict]:
    hints = identifier_hints(frame)
    fields = (dictionary or {}).get('fields', {})
    items = []
    for c in frame.columns:
        name = str(c)
        s = frame[c]
        nonmissing = s[~_is_missing(s)]
        role = fields.get(name, {}).get('role')
        # Confirmed 'identifier' metadata takes priority over numeric dtype.
        # Standard field-name heuristics also catch numeric student/station IDs even if
        # CSV readers have already stripped leading zeros. User can opt in manually.
        identifier_name = bool(re.fullmatch(r'(id|uuid|student|student_id|subject|subject_id|participant|participant_id|patient|patient_id|station|station_id|respondent|respondent_id|record_id|order_id|sample_id|customer_id|.*_id)', name, flags=re.I))
        is_id = role == 'identifier' or name in hints or identifier_name
        unique = int(nonmissing.nunique(dropna=True))
        if is_id:
            kind = 'identifier'
        elif pd.api.types.is_bool_dtype(s) or role in ('factor', 'text'):
            kind = 'categorical'
        elif pd.api.types.is_numeric_dtype(s):
            # 0/1 codes are commonly categories; users can override explicitly.
            kind = 'categorical' if unique == 2 and set(pd.to_numeric(nonmissing, errors='coerce').dropna().unique()).issubset({0,1}) else 'numeric'
        elif len(nonmissing) and pd.to_numeric(nonmissing, errors='coerce').notna().all() and not any(
                len(str(x))>1 and str(x).startswith('0') and str(x).isdigit() for x in nonmissing.head(30)):
            kind = 'numeric'
        else:
            kind = 'categorical'
        items.append({'name':name, 'kind':kind, 'dtype':str(s.dtype), 'n':len(s),
                      'missing':int(_is_missing(s).sum()), 'unique':unique,
                      'role':role or '', 'label':fields.get(name,{}).get('label') or name,
                      'unit':fields.get(name,{}).get('unit') or '',
                      'warning':('Похоже на идентификатор; по умолчанию исключён из описательной статистики.' if is_id else
                                 'Немного разных числовых значений: проверьте шкалу переменной.' if pd.api.types.is_numeric_dtype(s) and unique<=8 else ''),
                      'selected':not is_id})
    return items


def _numeric(s:pd.Series, *, bins:int|str='auto', run_normality:bool=True, detailed:bool=True) -> dict:
    missing_mask = _is_missing(s)
    numbers = pd.to_numeric(s, errors='coerce').astype(float)
    numbers = numbers.replace([np.inf,-np.inf], np.nan)
    raw_valid = (~missing_mask).sum()
    arr = numbers.dropna().to_numpy(dtype=float)
    n = len(arr)
    lost = int(raw_valid-n)
    result = {'kind':'numeric','n':n, 'missing':int(len(s)-n),'total':len(s),
              'invalid_numeric':lost, 'metrics':{}, 'normality':None,
              'distribution':[], 'qq':[], 'box':None, 'density':[], 'warnings':[]}
    if lost:
        result['warnings'].append(f'{lost} непустых значений не преобразованы в числа и исключены из расчёта.')
    if n == 0:
        result['warnings'].append('Нет корректных числовых значений.')
        return result
    mean = float(np.mean(arr)); med = float(np.median(arr))
    q1,q3 = [float(x) for x in np.percentile(arr,[25,75])]
    sd = float(np.std(arr, ddof=1)) if n>=2 else None
    variance = float(np.var(arr,ddof=1)) if n>=2 else None
    unique, counts = np.unique(arr, return_counts=True)
    top = int(counts.max()); modes = unique[counts==top].tolist()
    mode = float(modes[0]) if top>1 and len(modes)==1 else None
    se = sd / math.sqrt(n) if sd is not None else None
    half = float(stats.t.ppf(.975, n-1) * se) if n>=2 and se is not None else None
    cv = sd/abs(mean)*100 if sd is not None and not math.isclose(mean,0,abs_tol=1e-12) else None
    const = len(unique)==1
    skew = _finite(stats.skew(arr,bias=False)) if n>=3 and not const else None
    kurt = _finite(stats.kurtosis(arr,fisher=True,bias=False)) if n>=4 and not const else None
    metrics={'n':n,'missing':int(len(s)-n),'mean':mean,'median':med,'mode':mode,
             'sd':sd,'variance':variance,'min':float(np.min(arr)),'max':float(np.max(arr)),
             'range':float(np.ptp(arr)),'q1':q1,'q3':q3,'iqr':q3-q1,'cv':cv,
             'skewness':skew,'kurtosis':kurt,'se':se,
             'ci95_low':mean-half if half is not None else None,
             'ci95_high':mean+half if half is not None else None}
    result['metrics']=metrics
    if mode is None and top>1:
        result['warnings'].append('Несколько одинаково частых мод: единственная мода не определяется.')
    if const:
        result['warnings'].append('Константный показатель: форма распределения не оценивается.')
    if cv is None or mean < 0:
        result['warnings'].append('Коэффициент вариации интерпретируйте только для подходящей шкалы отношений с осмысленным нулём.')
    else:
        result['warnings'].append('CV допустим лишь для подходящей шкалы отношений; проверьте смысл абсолютного нуля.')
    if n<8:
        result['warnings'].append('Малая выборка: выводы о форме распределения требуют осторожности.')
    if n<30:
        result['warnings'].append('ДИ среднего основан на t-распределении; при малой асимметричной выборке он может быть ненадёжен.')
    if run_normality:
        if n<3 or const:
            result['normality']={'method':None,'statistic':None,'p_value':None,
                                  'conclusion':'Недостаточно данных или отсутствует вариация.'}
        else:
            try:
                if n<=5000:
                    test=stats.shapiro(arr); method='Шапиро — Уилка'
                else:
                    test=stats.normaltest(arr); method='Д’Агостино — Пирсона'
                    result['warnings'].append('При большом n формальные тесты чувствительны к небольшим отклонениям.')
                p=_finite(test.pvalue)
                result['normality']={'method':method,'statistic':_finite(test.statistic), 'p_value':p,
                                     'n':n,'conclusion':('Выявлено статистически значимое отклонение от нормальности (p < 0,05).' if p is not None and p<.05 else
                                                       'Нет оснований отвергать нормальность (p ≥ 0,05); это не доказывает нормальность.')}
            except (ValueError,FloatingPointError) as exc:
                result['normality']={'method':None,'statistic':None,'p_value':None,'conclusion':str(exc)}
    # Even grouped summaries retain robust box statistics without any individual values.
    if n:
        # Tukey box: whiskers are the most extreme observed values within 1.5 IQR;
        # outlier values themselves are deliberately not returned to the browser.
        iq = q3-q1
        lo_fence, hi_fence = q1-1.5*iq, q3+1.5*iq
        inside = arr[(arr >= lo_fence) & (arr <= hi_fence)]
        result['box'] = {'q1':q1,'median':med,'q3':q3,
                         'whisker_low':float(np.min(inside)) if len(inside) else float(np.min(arr)),
                         'whisker_high':float(np.max(inside)) if len(inside) else float(np.max(arr)),
                         'outlier_count':int(n-len(inside)), 'n':n,
                         'min':float(np.min(arr)),'max':float(np.max(arr))}
        if detailed and n >= 3 and not const and sd is not None and sd > 0:
            try:
                # Limit KDE work deterministically while publishing density, not source rows.
                # Reflects a visual approximation only, never used for inference.
                samples=np.sort(arr)
                if len(samples)>3000:
                    samples=samples[np.linspace(0,len(samples)-1,3000,dtype=int)]
                kde=stats.gaussian_kde(samples)
                margin=max((float(np.max(arr))-float(np.min(arr)))*0.08,sd*.05)
                grid=np.linspace(float(np.min(arr))-margin,float(np.max(arr))+margin,51)
                values=kde(grid)
                result['density']=[{'value':float(x),'density':float(y)} for x,y in zip(grid,values) if math.isfinite(y)]
                if n>3000:result['warnings'].append('Violin: плотность оценена по детерминированной подвыборке до 3000 точек.')
            except (np.linalg.LinAlgError, ValueError):
                result['warnings'].append('Оценка плотности для violin недоступна: слишком мало различающихся значений.')
    if not detailed:
        return result
    if isinstance(bins,int):
        count=bins
    elif bins=='auto':
        count=int(np.clip(np.histogram_bin_edges(arr,bins='auto').size-1,1,40)) if not const else 1
    else:
        raise ValueError('Некорректный режим интервалов')
    if not 1<=count<=40:
        raise ValueError('Число интервалов должно быть от 1 до 40')
    if const:
        edges=np.array([arr[0]-.5, arr[0]+.5]); freqs=np.array([n])
    else:
        freqs,edges=np.histogram(arr,bins=count)
    cum=0
    for i,num in enumerate(freqs):
        cum+=int(num)
        result['distribution'].append({'left':float(edges[i]),'right':float(edges[i+1]),
                                       'n':int(num),'percent':float(num/n*100),'cumulative_n':cum,
                                       'cumulative_percent':float(cum/n*100)})
    if n>=3 and not const:
        probs=np.linspace(.02,.98,33)
        observed=np.quantile(arr,probs)
        theoretical=stats.norm.ppf(probs)
        result['qq']=[{'theoretical':float(x),'observed':float(y)} for x,y in zip(theoretical,observed)]
    return result


def _category(s:pd.Series, order:list|None=None) -> dict:
    mask=_is_missing(s)
    valid=s[~mask].astype(str)
    n=len(valid); total=len(s)
    vc=valid.value_counts(dropna=False)
    if order:
        # user-supplied rank order, unknown categories follow their input order
        ordered=[str(x) for x in order if str(x) in vc]
        ordered+= [str(x) for x in vc.index if str(x) not in ordered]
    else:
        ordered=[str(x) for x in vc.index]
    cum=0; rows=[]
    # Keep the output bounded without silently losing frequency mass. The
    # final bucket summarizes omitted categories, so total reported n and
    # percentages still agree with the actual number of valid observations.
    collapsed=len(vc)>MAX_CATEGORIES
    shown=ordered[:MAX_CATEGORIES-1] if collapsed else ordered
    for item in shown:
        k=int(vc.loc[item]);cum+=k
        rows.append({'category':item,'n':k,'percent':k/total*100 if total else None,
                     'valid_percent':k/n*100 if n else None,'cumulative_n':cum if order else None,
                     'cumulative_percent':cum/n*100 if n and order else None})
    if collapsed:
        rest=len(vc)-len(shown)
        k=int(n-cum);cum+=k
        rows.append({'category':f'Остальные ({rest} категорий)', 'n':k,
                     'percent':k/total*100 if total else None,
                     'valid_percent':k/n*100 if n else None,
                     'cumulative_n':cum if order else None,
                     'cumulative_percent':cum/n*100 if n and order else None,
                     'aggregated':True})
    maximum=int(vc.max()) if len(vc) else 0
    mode=[str(x) for x in vc.index if int(vc.loc[x])==maximum] if maximum else []
    warns=[]
    if collapsed:
        warns.append(f'Всего {len(vc)} категорий: отдельно показаны первые {len(shown)}, остальные {rest} объединены в строку «Остальные». Для всех отдельных категорий нужен экспорт исходных данных.')
    return {'kind':'categorical','n':n,'total':total,'missing':total-n,'categories_count':len(vc),
            'mode':mode[:8], 'frequencies':rows,'warnings':warns,
            'ordered':bool(order)}


def _description(item:dict) -> str:
    col=item['column'];result=item['result'];n=result['n'];miss=result['missing']
    if result['kind']=='numeric':
        m=result['metrics']
        if not n:return f'«{col}»: корректных числовых наблюдений нет; пропусков или недопустимых значений — {miss}.'
        parts=[f'«{col}»: n = {n} (пропусков {miss})',f'среднее {m["mean"]:.3g}',
               f'медиана {m["median"]:.3g}',f'Q1–Q3 {m["q1"]:.3g}–{m["q3"]:.3g}',
               f'диапазон {m["min"]:.3g}–{m["max"]:.3g}']
        if m['sd'] is not None: parts.append(f'SD {m["sd"]:.3g}')
        if result['normality'] and result['normality'].get('method'):
            norm=result['normality'];parts.append((f'{norm["method"]}: p = {norm["p_value"]:.3g} (это не доказательство нормальности)') if norm['p_value'] is not None else f'{norm["method"]}: статистика недоступна')
        return '; '.join(parts)+'.'
    mode = result['mode'][0] if result['mode'] else None
    top = next((row for row in result['frequencies'] if row['category']==mode and not row.get('aggregated')), None)
    if mode is not None and top is None:
        return f'«{col}»: валидных наблюдений {n}, пропусков {miss}; наиболее частая категория «{mode}».'
    mode_label='одна из наиболее частых категорий' if len(result.get('mode',[]))>1 else 'наиболее частая категория'
    return (f'«{col}»: валидных наблюдений {n}, пропусков {miss}; '+
            (f'{mode_label} «{top["category"]}» — {top["n"]} ({top["valid_percent"]:.1f}% среди валидных).' if top else 'заполненных категорий нет.'))


def describe_frame(frame:pd.DataFrame, spec:dict, dictionary:dict|None=None, *, source_version:int|None=None) ->dict:
    if not isinstance(spec,dict): raise ValueError('Некорректные параметры описательного анализа')
    if frame.empty: raise ValueError('Исходная таблица пуста')
    all_columns=[str(c) for c in frame.columns]
    if len(all_columns)!=len(set(all_columns)):
        raise ValueError('Найдены повторяющиеся имена столбцов; переименуйте поля')
    profile=_types(frame,dictionary)
    default=[x['name'] for x in profile if x['selected']]
    selected=spec.get('columns',None)
    if selected is None:selected=default
    if not isinstance(selected,list) or not selected or len(selected)>MAX_SELECTED or len(selected)!=len(set(selected)):
        raise ValueError('Выберите от 1 до 300 различных показателей')
    if any(not isinstance(c,str) or c not in all_columns for c in selected):
        raise ValueError('В выборе присутствует несуществующий столбец')
    overrides=spec.get('types',{})
    if not isinstance(overrides,dict) or any(k not in all_columns or v not in ('numeric','categorical') for k,v in overrides.items()):
        raise ValueError('Типы показателей должны быть numeric/categorical для существующих полей')
    group_by=spec.get('group_by') or None
    if group_by is None:
        group_columns=[]
    elif isinstance(group_by,str):
        group_columns=[group_by]
    elif isinstance(group_by,list):
        group_columns=group_by
    else:
        raise ValueError('Группировка должна быть названием или списком признаков')
    if len(group_columns)>MAX_GROUP_COLUMNS or len(group_columns)!=len(set(group_columns)) or any(
            not isinstance(c,str) or c not in all_columns for c in group_columns):
        raise ValueError('Для группировки выберите до 3 различных существующих признаков')
    bins=spec.get('bins','auto')
    if not (bins=='auto' or type(bins)==int and 1<=bins<=40):
        raise ValueError('Укажите автоинтервалы или число интервалов 1–40')
    normals=spec.get('normality',True)
    if not isinstance(normals,bool):raise ValueError('Некорректный выбор проверки нормальности')
    choices={x['name']:x for x in profile}
    ranks=spec.get('orders',{})
    if not isinstance(ranks,dict) or any(k not in all_columns or not isinstance(v,list) or len(v)>MAX_CATEGORIES for k,v in ranks.items()):
        raise ValueError('Некорректный порядок категорий')
    for levels in ranks.values():
        if any(not isinstance(level, (str, int, float)) for level in levels) or len(set(map(str, levels))) != len(levels):
            raise ValueError('В порядке категорий каждый уровень должен встречаться один раз.')
    def calculate(c, series, *, detailed=True):
        kind=overrides.get(c,choices[c]['kind'])
        if kind=='identifier':kind='categorical' # explicitly included identifiers never become numbers
        obj=_numeric(series,bins=bins,run_normality=normals if detailed else False, detailed=detailed) if kind=='numeric' else _category(series,ranks.get(c))
        item={'column':c,'label':choices[c]['label'],'unit':choices[c]['unit'], 'kind':kind, 'result':obj}
        item['interpretation']=_description(item)
        return item
    variables=[calculate(c,frame[c]) for c in selected]
    grouped=[]; warnings=[]
    if group_columns:
        # Never auto-explode the Cartesian product of many categories; guard actual
        # combinations and single-factor cardinalities before doing any work.
        valid = pd.Series(True,index=frame.index)
        for c in group_columns:
            valid &= ~_is_missing(frame[c])
            levels=int(frame.loc[valid,c].nunique(dropna=True))
            if levels>MAX_GROUPS:
                raise ValueError(f'Слишком много групп ({levels}); максимум {MAX_GROUPS} значений у одного признака.')
        distinct=int(frame.loc[valid,group_columns].drop_duplicates().shape[0])
        if distinct>MAX_GROUP_COMBINATIONS:
            raise ValueError(f'Слишком много сочетаний групп ({distinct}); максимум {MAX_GROUP_COMBINATIONS}.')
        if distinct<1:raise ValueError('Нет заполненных значений для группировки')
        for value,subset in frame.loc[valid].groupby(group_columns,sort=False,dropna=True,observed=True):
            levels=value if isinstance(value,tuple) else (value,)
            group_label=' · '.join(f'{c}: {v}' for c,v in zip(group_columns,levels)) if len(group_columns)>1 else str(levels[0])
            subset_metrics=[]
            for c in selected:
                x=calculate(c,subset[c],detailed=False)
                obj=x['result']; mini={'column':c,'kind':x['kind'],'n':obj['n'],'missing':obj['missing']}
                if x['kind']=='numeric':
                    mini['metrics']=obj['metrics'];mini['box']=obj['box']
                else:mini['frequencies']=obj['frequencies']
                subset_metrics.append(mini)
            grouped.append({'group':group_label,'levels':{c:str(v) for c,v in zip(group_columns,levels)},
                            'rows':len(subset),'variables':subset_metrics})
        if (~valid).any():
            warnings.append(f'{int((~valid).sum())} строк с пропуском хотя бы одного группирующего признака не включены в группы; в общей сводке они сохранены.')
    if any(choices[c]['kind']=='identifier' for c in selected):
        warnings.append('В выборе есть идентификаторы: частоты могут раскрывать уникальные значения; их нельзя интерпретировать как количественные характеристики.')
    return {'rows':len(frame),'dataset_version':source_version,'selected':selected,'group_by':group_by,'group_columns':group_columns,
            'profile':profile, 'variables':variables,'groups':grouped,'warnings':warnings,
            'notice':'Описательная статистика не проверяет различия между группами и не устанавливает причинно-следственные связи.'}


class DescriptiveStudio:
    def __init__(self,storage:ProjectStorage):
        self.storage=storage
        with storage._conn() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS descriptive_presets (
                id TEXT PRIMARY KEY, project_id TEXT NOT NULL, dataset_id TEXT NOT NULL,
                name TEXT NOT NULL, spec_json TEXT NOT NULL, created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id), FOREIGN KEY(dataset_id) REFERENCES datasets(id))''')

    def metadata(self,pid:str,did:str,dictionary:dict|None=None)->dict:
        ds=self.storage.get_dataset(pid,did)
        frame=self.storage.load_dataset(pid,did)
        return {'dataset_id':did,'version':ds['current_version'],'rows':len(frame),
                'columns':_types(frame,dictionary)}

    def preview(self,pid:str,did:str,spec:dict,dictionary:dict|None=None)->dict:
        ds=self.storage.get_dataset(pid,did)
        if spec.get('expected_version')!=ds['current_version']:
            raise ConflictError('Таблица обновлена: повторно загрузите список показателей')
        return describe_frame(self.storage.load_dataset(pid,did,ds['current_version']),spec,dictionary,source_version=ds['current_version'])

    def presets(self,pid:str,did:str)->list[dict]:
        self.storage.get_dataset(pid,did)
        with self.storage._conn() as db:
            rows=db.execute('SELECT * FROM descriptive_presets WHERE dataset_id=? AND project_id=? ORDER BY created_at DESC',(did,pid)).fetchall()
        return [{'id':r['id'],'name':r['name'],'spec':json.loads(r['spec_json']),'created_at':r['created_at']} for r in rows]

    def save_preset(self,pid:str,did:str,body:dict,dictionary:dict|None=None)->dict:
        name=body.get('name','')
        if not isinstance(name,str) or not 1<=len(name.strip())<=100:raise ValueError('Укажите название набора показателей (до 100 символов)')
        spec=body.get('spec')
        if not isinstance(spec,dict):raise ValueError('Некорректные настройки анализа')
        # Validate selection, source version and every override before persistence.
        self.preview(pid,did,spec,dictionary)
        clean={k:spec[k] for k in ('columns','types','group_by','bins','normality','orders') if k in spec}
        ident=str(uuid4());stamp=datetime.now(timezone.utc).isoformat()
        with self.storage._conn() as db:
            db.execute('INSERT INTO descriptive_presets(id,project_id,dataset_id,name,spec_json,created_at) VALUES(?,?,?,?,?,?)',
                       (ident,pid,did,name.strip(),json.dumps(clean,ensure_ascii=False),stamp))
        return {'id':ident,'name':name.strip(),'spec':clean,'created_at':stamp}

    def delete_preset(self,pid:str,did:str,ident:str):
        self.storage.get_dataset(pid,did)
        with self.storage._conn() as db:
            cur=db.execute('DELETE FROM descriptive_presets WHERE id=? AND project_id=? AND dataset_id=?',(ident,pid,did))
            if not cur.rowcount:raise KeyError('Набор показателей не найден')
