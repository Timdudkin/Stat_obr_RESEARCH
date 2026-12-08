"""Analysis on a pinned table version, with source positions preserved through filtering."""
import numpy as np
import pandas as pd
from scipy import stats
from core.descriptive_studio import _is_missing, _category
from core.workflow_studio import _correlation


def search_mask(frame, search='', column=''):
    if column and column not in frame:
        raise ValueError('Столбец для поиска отсутствует')
    if not search.strip():
        return pd.Series(True, index=frame.index)
    mask = pd.Series(False, index=frame.index)
    for name in ([column] if column else frame.columns):
        mask |= frame[name].astype('string').str.contains(search.strip(), case=False, regex=False, na=False)
    return mask


def analyse(frame, body, detail=False):
    cols, mode = body.get('columns'), body.get('mode')
    search = body.get('search','')
    if not isinstance(search,str) or len(search)>180:
        raise ValueError('Слишком длинный запрос поиска')
    if not isinstance(cols,list) or not 1<=len(cols)<=2 or any(not isinstance(c,str) or c not in frame for c in cols) or len(set(cols))!=len(cols):
        raise ValueError('Выберите один или два разных столбца.')
    numeric = body.get('numeric', [])
    if not isinstance(numeric,list) or any(c not in cols or not pd.api.types.is_numeric_dtype(frame[c]) for c in numeric):
        raise ValueError('Для числового анализа выберите количественные показатели.')
    data = frame.loc[search_mask(frame,search),cols].copy()
    reasons = pd.Series('',index=data.index)
    for c in cols:
        miss = _is_missing(data[c])
        reasons.loc[miss] += (' · '+c)
    valid = reasons.eq('')
    good = data.loc[valid]
    metric, groups, bars, points, notes = {}, [], [], [], []
    paired = mode=='paired' and len(cols)==len(numeric)==2
    if detail:
        subset=body.get('subset','all')
        if subset=='excluded': view=data.loc[~valid]
        elif subset=='used': view=good
        elif subset=='category':
            cat=next((c for c in cols if c not in numeric),None)
            if cat is None: raise ValueError('Выберите категорию.')
            view=good.loc[good[cat].astype(str)==body.get('level')]
        elif subset=='all': view=data
        else: raise ValueError('Некорректный выбор строк.')
        page=body.get('page',1)
        if type(page)!=int or page<1: raise ValueError('Некорректная страница.')
        chunk=view.iloc[(page-1)*30:page*30]
        return {'total':len(view),'rows':[{'position':int(i),'cells':row.to_dict(),
                'reason':'Нет значения'+reasons[i] if reasons[i] else '',
                'delta':float(row[cols[1]])-float(row[cols[0]]) if paired and valid[i] else None}
                for i,row in chunk.iterrows()]}
    if len(cols)==1 and mode=='summary':
        if numeric and len(good):
            v=good[cols[0]].astype(float)
            metric={'Среднее':v.mean(),'Медиана':v.median(),'Минимум':v.min(),'Максимум':v.max()}
            counts,edges=np.histogram(v,bins=min(10,max(1,int(np.sqrt(len(v))))))
            bars=[{'label':f'{a:.4g}…{b:.4g}','n':int(n)} for a,b,n in zip(edges,edges[1:],counts)]
        elif not numeric:
            groups=[{'label':x['category'],'n':x['n'],'percent':x['valid_percent'],'aggregate':x.get('aggregated',False)}
                    for x in _category(data[cols[0]])['frequencies']]
    elif paired:
        if body.get('confirmed') is not True: raise ValueError('Подтвердите соответствие измерений в строке.')
        delta=good[cols[1]].astype(float)-good[cols[0]].astype(float)
        if len(delta):metric={'Среднее изменение':delta.mean(),'Медиана изменения':delta.median()}
        if len(delta)>=3 and delta.nunique()>1:
            test=stats.ttest_1samp(delta,0)
            ci=test.confidence_interval()
            metric.update({'95% ДИ от':ci.low,'95% ДИ до':ci.high,'p':test.pvalue})
        else: notes.append('Для парного t-теста нужны минимум три полные пары и разброс разностей.')
    elif mode=='correlation' and len(cols)==len(numeric)==2:
        result=_correlation(data,{'x':cols[0],'y':cols[1],'method':'pearson'})
        metric={'Корреляция Пирсона':result['coefficient'],'p':result['p_value']}
        notes=result['warnings']
        points=good.iloc[np.linspace(0,len(good)-1,min(len(good),500),dtype=int)].astype(float).values.tolist()
    elif mode=='groups' and len(cols)==2 and len(numeric)==1:
        cat=next(c for c in cols if c not in numeric)
        if good[cat].nunique()>300:
            raise ValueError('Найдено более 300 групп. Уточните поиск или выберите столбец с категориями.')
        for label,part in good.groupby(cat,sort=False,observed=True):
            groups.append({'label':str(label),'n':len(part),'mean':part[numeric[0]].mean()})
        notes.append('Сравнение средних по группам. В каждой группе учтены строки с заполненным показателем.')
    else:raise ValueError('Этот расчёт недоступен для выбранных столбцов.')
    return {'columns':cols,'mode':mode,'total':len(frame),'scope':len(data),'used':len(good),
            'excluded':int((~valid).sum()),'search':search,'metrics':metric,'groups':groups,
            'bars':bars,'points':points,'notes':notes,
            'exclusion_reasons':{'Нет значения'+k:int(n) for k,n in reasons[~valid].value_counts().items()}}
