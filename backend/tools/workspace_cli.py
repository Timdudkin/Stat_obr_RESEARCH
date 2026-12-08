"""Проверка, резервное копирование и безопасное восстановление Workspace.

Из каталога Stat_obr_Workspace:
    python tools/workspace_cli.py check --root projects --deep
    python tools/workspace_cli.py backup --root projects --output ../workspace_backup.zip
    python tools/workspace_cli.py restore --archive ../workspace_backup.zip --dest ../restored_projects
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.project_storage import ProjectStorage
from core.workspace_backup import WorkspaceArchive
from core.workspace_health import WorkspaceDoctor


def main(argv=None) -> int:
    # JSON and human-readable diagnostics are always UTF-8, including pipes.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='backslashreplace')
    parser = argparse.ArgumentParser(description='Stat_obr: проверка и резервное копирование проектов')
    actions = parser.add_subparsers(dest='command', required=True)
    check = actions.add_parser('check', help='Неразрушающая диагностика')
    check.add_argument('--root', type=Path, default=Path('projects'))
    check.add_argument('--deep', action='store_true', help='Также десериализовать каждую таблицу')
    check.add_argument('--json', action='store_true', help='Выводить JSON для автоматизации')
    backup = actions.add_parser('backup', help='Архив всех проектов; не зашифрован')
    backup.add_argument('--root', type=Path, default=Path('projects'))
    backup.add_argument('--output', type=Path, required=True)
    restore = actions.add_parser('restore', help='Восстановить только в новый каталог')
    restore.add_argument('--archive', type=Path, required=True)
    restore.add_argument('--dest', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'restore':
            result = WorkspaceArchive.restore(args.archive, args.dest)
        else:
            if not (args.root / 'workspace.sqlite3').is_file():
                raise FileNotFoundError('База Workspace не найдена; проверьте --root')
            storage = ProjectStorage(args.root)
            if args.command == 'check':
                result = WorkspaceDoctor(storage).check(deep=args.deep)
            else:
                result = WorkspaceArchive(storage).create(args.output)
        if args.command == 'check' and not args.json:
            print('Диагностика:', 'OK' if result['ok'] else 'ОШИБКИ')
            print('Сводка:', result['stats'])
            for issue in result['issues']:
                print(f"  [{issue['severity']}] {issue['code']}: {issue['detail']}")
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if args.command != 'check' or result['ok'] else 1
    except Exception as exc:
        print(f'Ошибка: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
