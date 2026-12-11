"""Strict CSV shape and explicit import conventions."""
import csv
import math
import re
from decimal import Decimal
from core.exact_values import JS_MAX_INTEGER
from io import StringIO
import pandas as pd


def read_csv_preserve_leading_zeros(raw: bytes, encoding: str, separator='auto', decimal='auto',
                                    text_columns=(), missing=()) -> pd.DataFrame:
    text = raw.decode(encoding)
    if not text.strip():
        raise ValueError('Файл пуст. Выберите таблицу с заголовком и строками данных.')
    if separator == 'auto':
        # Only consider structural punctuation outside a quoted header cell.
        header = next(line for line in text.splitlines() if line.strip())
        candidates = [d for d in ',;\t|' if d in header]
        try:
            separator = csv.Sniffer().sniff(header, delimiters=''.join(candidates)).delimiter if candidates else ','
        except csv.Error:
            separator = candidates[0] if candidates else ','
    if separator not in (',', ';', '\t', '|') or decimal not in ('auto', '.', ','):
        raise ValueError('Проверьте разделитель и десятичный знак.')
    names = None
    rows = []
    try:
        reader = csv.reader(StringIO(text, newline=''), delimiter=separator, strict=True)
        for record in reader:
            if not record:
                continue
            if names is None:
                names = record
                if len(set(names)) != len(names) or any(not h.strip() for h in names):
                    raise ValueError('Укажите непустые и различные заголовки столбцов.')
                if len(names) > 300:
                    raise ValueError('Допускается до 300 столбцов.')
            elif len(record) != len(names):
                raise ValueError(f'Строка {reader.line_num}: значений {len(record)}, заголовков {len(names)}. Проверьте разделитель или исправьте строку.')
            else:
                rows.append(record)
                if len(rows) > 200_000:
                    raise ValueError('Допускается до 200 тысяч строк.')
    except csv.Error as exc:
        raise ValueError(f'Проверьте кавычки CSV около строки {reader.line_num}.') from exc
    frame = pd.DataFrame(rows, columns=names)
    for col in frame:
        series = frame[col].astype('string')
        series = series.mask(series.isin(['', *missing]))
        valid = series.dropna().str.strip()
        if col in text_columns or valid.str.match(r'^[+-]?0\d').any() or valid.empty:
            frame[col] = series
            continue
        use_comma = decimal == ',' or (decimal == 'auto' and valid.str.contains(',', regex=False).any()
                                       and not valid.str.contains('.', regex=False).any())
        normalized = series.str.replace(',', '.', regex=False) if use_comma else series
        # Integral tokens must never pass through float, even with missing cells.
        integral = normalized.dropna().str.strip().str.fullmatch(r'[+-]?\d+')
        if integral.any() and any(len(v.lstrip('+-')) > 16 or abs(int(v)) > JS_MAX_INTEGER for v in normalized.dropna().str.strip()[integral]):
            frame[col] = series
            continue
        if integral.all():
            vals = [None if pd.isna(v) else int(v) for v in normalized]
            frame[col] = pd.array(vals, dtype='Int64') if any(v is None for v in vals) else pd.Series(vals, dtype='int64', index=series.index)
            continue
        try:
            tokens = normalized.dropna().str.strip()
            if not all(re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', v) for v in tokens):
                raise ValueError('not a decimal token')
            vals = [float('nan') if pd.isna(v) else float(v) for v in normalized]
            for raw, val in zip(normalized, vals):
                if not pd.isna(raw) and (val == 0 or abs(val) > JS_MAX_INTEGER):
                    d = Decimal(raw.strip())
                    if (val == 0 and d != 0) or (abs(val) > JS_MAX_INTEGER and d.is_finite() and d == d.to_integral_value()):
                        raise ValueError('unsafe numeric token')
            if not all(pd.isna(raw) or math.isfinite(val) for raw, val in zip(normalized, vals)):
                raise ValueError('non-finite')
            frame[col] = pd.Series(vals, index=series.index, dtype='float64')
        except (ValueError, ArithmeticError):
            frame[col] = series
    return frame
