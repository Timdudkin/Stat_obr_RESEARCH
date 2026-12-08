"""Restricted numeric expression evaluator, no eval/exec or arbitrary Python.

Grammar: literals; col("exact column name"); +, -, *, /, ** integer 0..4;
parentheses; unary +/-; abs(x), sqrt(x), log(x). NaN is propagated.
"""
from __future__ import annotations

import ast
import json
from hashlib import sha256

import numpy as np
import pandas as pd


_BINARY = {ast.Add: lambda a,b:a+b, ast.Sub: lambda a,b:a-b,
           ast.Mult: lambda a,b:a*b, ast.Div:lambda a,b:a/b,
           ast.Pow:lambda a,b:a**b}


def derived_preview(df: pd.DataFrame, *, formula: str, target: str, dataset_id: str, version: int):
    if not isinstance(formula, str) or len(formula)>350 or not formula.strip():
        raise ValueError('Формула должна содержать от 1 до 350 символов')
    if not isinstance(target,str) or not target.strip() or len(target)>120 or target != target.strip() or target.startswith('__stobr_') or target in {'_row_id','_row_position'}:
        raise ValueError('Укажите допустимое название нового столбца')
    if target in df.columns:
        raise ValueError('Столбец с таким названием уже существует')
    if len(df.columns) >= 500:
        raise ValueError('Достигнут предел числа столбцов')
    try:
        tree=ast.parse(formula, mode='eval')
    except SyntaxError as e:
        raise ValueError('Ошибка синтаксиса формулы') from e
    if sum(1 for _ in ast.walk(tree)) > 65:
        raise ValueError('Слишком сложная формула')
    referenced=[]
    n=len(df)
    def read_column(name):
        if name not in df.columns:
            raise ValueError(f'Столбец «{name}» отсутствует')
        if name not in referenced:
            referenced.append(name)
        source=df[name]
        nums=pd.to_numeric(source,errors='coerce')
        # Do not quietly convert arbitrary text to missing measurements.
        bad=source.notna() & nums.isna() & source.astype('string').str.strip().ne('').fillna(False)
        if bool(bad.any()):
            raise ValueError(f'В столбце «{name}» есть текстовые значения, не являющиеся числами')
        return nums.astype(float).reset_index(drop=True)
    def evaluate(node, depth=0):
        if depth>15:
            raise ValueError('Слишком много вложенных операций')
        if isinstance(node, ast.Expression):
            return evaluate(node.body,depth+1)
        if isinstance(node, ast.Constant) and type(node.value) in (int,float):
            if not np.isfinite(node.value) or abs(node.value)>1e8:
                raise ValueError('Слишком большая или неконечная константа')
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and type(node.op) in (ast.USub,ast.UAdd):
            item=evaluate(node.operand,depth+1)
            return -item if isinstance(node.op,ast.USub) else item
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            if isinstance(node.op,ast.Pow):
                if not isinstance(node.right,ast.Constant) or type(node.right.value) is not int or not 0<=node.right.value<=4:
                    raise ValueError('Степень должна быть целым числом от 0 до 4')
            left=evaluate(node.left,depth+1)
            right=evaluate(node.right,depth+1)
            with np.errstate(divide='ignore',invalid='ignore',over='ignore'):
                return _BINARY[type(node.op)](left,right)
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and not node.keywords:
            fn=node.func.id
            if fn=='col' and len(node.args)==1 and isinstance(node.args[0],ast.Constant) and type(node.args[0].value) is str:
                return read_column(node.args[0].value)
            if fn in ('abs','sqrt','log') and len(node.args)==1:
                val=evaluate(node.args[0],depth+1)
                with np.errstate(divide='ignore',invalid='ignore',over='ignore'):
                    return {'abs':np.abs,'sqrt':np.sqrt,'log':np.log}[fn](val)
        raise ValueError('Недопустимая операция. Используйте col("имя"), +, -, *, /, **, abs, sqrt, log')
    result=evaluate(tree)
    if not referenced:
        raise ValueError('Формула должна ссылаться хотя бы на один столбец через col("имя")')
    if isinstance(result,pd.Series):
        numeric=result.reset_index(drop=True)
    elif np.isscalar(result):
        numeric=pd.Series([result]*n, dtype=float)
    else:
        raise ValueError('Результат формулы должен быть числовым')
    numeric=pd.to_numeric(numeric,errors='coerce')
    numeric=numeric.mask(~np.isfinite(numeric.to_numpy(dtype=float)))
    missing=int(numeric.isna().sum())
    token=sha256(json.dumps({'dataset_id':dataset_id,'version':int(version),'formula':formula,
                             'target':target,'references':referenced},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return {'target':target,'formula':formula,'version':int(version),'referenced':referenced,
            'missing_result':missing,'valid_result':n-missing,'total':n,'token':token,
            'sample':[{'row':i+1,'value':(float(x) if pd.notna(x) else None)} for i,x in enumerate(numeric.head(12))],
            '_values':numeric}
