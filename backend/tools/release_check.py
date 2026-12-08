"""Самопроверка поставки без изменения пользовательских проектов.

Запуск: python -m tools.release_check
Проверяет зависимости, тесты pytest и офлайн-сквозной сценарий в tempdir.
Отсутствие/наличие Streamlit НЕ считается браузерной проверкой.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import platform
import subprocess
import sys


PACKAGES = ('streamlit', 'pandas', 'numpy', 'scipy', 'plotly',
            'rapidfuzz', 'openpyxl', 'pyarrow', 'pytest')


def main() -> int:
    package_status = {p: importlib.util.find_spec(p) is not None for p in PACKAGES}
    print('Stat_obr Workspace 1.0-rc2 — диагностика установки')
    print('Python:', sys.version.split()[0], 'OS:', platform.platform())
    print('Зависимости:', json.dumps(package_status, ensure_ascii=False))
    print('Проекты пользователя НЕ изменяются. Тесты используют временные папки.')
    root = Path(__file__).resolve().parents[1]
    failures = []
    for name, args in [('автоматические тесты', [sys.executable, '-m', 'pytest', '-q']),
                       ('сквозной сценарий', [sys.executable, '-m', 'tools.smoke_full_project'])]:
        print('\nПроверка:', name, flush=True)
        if name == 'автоматические тесты' and not package_status['pytest']:
            print('НЕ ВЫПОЛНЕНО: установите requirements-dev.txt')
            failures.append(name)
            continue
        r = subprocess.run(args, cwd=root, check=False)
        if r.returncode:
            failures.append(name)
    print('\nStreamlit AppTest выполняется в pytest только при установленном Streamlit.')
    print('AppTest — это тест движка интерфейса, НЕ проверка реального браузера.')
    if not package_status['streamlit']:
        print('Streamlit отсутствует. Запустите run_windows.bat или установите requirements.txt.')
    if failures:
        print('Проверки с ошибками:', ', '.join(failures))
        return 1
    print('Проверки Python и сквозной сценарий прошли. Интерфейс проверьте вручную.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
