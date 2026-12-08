"""Отчёт с графиком после таблицы должен открываться без сети и содержать JS."""
import subprocess
import sys
from pathlib import Path


def test_report_html_contains_embedded_plotly_even_if_first_item_is_table():
    # charts_tab содержит декоратор Streamlit; в CI без браузера используем заглушку.
    code = '''
import sys, types, re
stub = types.ModuleType('streamlit')
stub.cache_data = lambda **kw: (lambda func: func)
sys.modules['streamlit'] = stub
from modules.charts_tab import _report_html
import pandas as pd
import plotly.graph_objects as go
items = [
 {'title': '<контроль>', 'fig': None, 'table': pd.DataFrame({'A':[1]}), 'posthoc':None, 'text':'Тест', 'subset':None, '_source_version':1},
 {'title': 'График', 'fig': go.Figure(data=[go.Scatter(x=[1,2],y=[3,4])]), 'table':None, 'posthoc':None, 'text':'Описание', 'subset':None, '_source_version':2}
]
h = _report_html(items)
assert 'plotly.js v' in h
assert not re.findall(r'<script[^>]+src=', h)
assert '&lt;контроль&gt;' in h
assert '<b>Версия данных:</b> 2' in h
'''
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1],
                          capture_output=True, text=True, timeout=35)
    assert done.returncode == 0, done.stdout + done.stderr
