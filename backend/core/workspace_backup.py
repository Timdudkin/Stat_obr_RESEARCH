"""Переносимые резервные копии ВСЕГО Workspace (включая секреты ID).

Копия SQLite создаётся через sqlite3.backup(), а ссылки на неизменяемые
источники и снимки собираются ИЗ ЭТОЙ КОПИИ, не из изменяющейся живой БД.
Восстановление — только в НОВУЮ папку, никогда поверх текущих данных.
Архив НЕ зашифрован: обращаться как с чувствительными данными.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import sqlite3
import shutil
import tempfile
import zipfile
from uuid import UUID

from .project_storage import ProjectStorage
from .workspace_health import file_digest, safe_path, WorkspaceDoctor

FORMAT_VERSION = 1
MAX_RESTORE_BYTES = 8 * 1024 ** 3
MAX_FILES = 100_000


def _entry_name(value: str) -> str:
    """Разрешаем только явные пути Workspace, никаких переходов/архивных symlink."""
    if not isinstance(value, str) or '\x00' in value or not value:
        raise ValueError('Неверное имя файла в резервной копии')
    # Базы ранее созданных Windows-проектов могли хранить пути с \\.
    # В ZIP и манифесте всегда используются только POSIX-разделители.
    value = value.replace('\\', '/')
    p = PurePosixPath(value)
    if p.is_absolute() or '..' in p.parts or '.' in p.parts or str(p) != value:
        raise ValueError('Путь резервной копии небезопасен')
    if value == 'workspace.sqlite3':
        return value
    parts = p.parts
    try:
        if len(parts) < 2 or str(UUID(parts[0])) != parts[0]:
            raise ValueError
    except (ValueError, IndexError):
        raise ValueError('Неизвестная структура резервной копии') from None
    if len(parts) == 2 and parts[1] in {'.identity_key', 'rules.json'}:
        return value
    if len(parts) == 3 and parts[1] == 'sources' and parts[2] not in {'.', '..'}:
        return value
    if len(parts) == 4 and parts[1] == 'datasets' and parts[2] not in {'.', '..'} and parts[3].startswith('v'):
        return value
    raise ValueError('Файл находится вне разрешённой структуры Workspace')


def _files_from_database(db_file: Path) -> dict[str, str]:
    """Состав неизменяемых файлов + ожидаемые SHA-256 из снимка SQLite."""
    conn = sqlite3.connect(db_file)
    try:
        quick = conn.execute('PRAGMA quick_check').fetchone()[0]
        if quick != 'ok' or conn.execute('PRAGMA foreign_key_check').fetchone():
            raise IOError('В базе данных обнаружено нарушение целостности')
        mapping = {}
        for path, digest in conn.execute('SELECT source_path, source_sha256 FROM datasets'):
            name = _entry_name(path)
            if name in mapping and mapping[name] != digest:
                raise IOError('Несогласованные контрольные суммы одного файла')
            mapping[name] = digest
        for path, digest in conn.execute('SELECT path, sha256 FROM versions'):
            name = _entry_name(path)
            if name in mapping and mapping[name] != digest:
                raise IOError('Несогласованные контрольные суммы одного файла')
            mapping[name] = digest
        key_projects = set()
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'identity_schemas' in tables:
            key_projects = {r[0] for r in conn.execute(
                'SELECT DISTINCT d.project_id FROM identity_schemas s '
                'JOIN datasets d ON d.id=s.dataset_id')}
        projects = [row[0] for row in conn.execute('SELECT id FROM projects')]
        return mapping, projects, key_projects
    finally:
        conn.close()


class WorkspaceArchive:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage

    def create(self, destination: str | Path) -> dict:
        """Создать проверенную ZIP-копию. Существующую копию не перезаписываем."""
        status = WorkspaceDoctor(self.storage).check(deep=False, scan_orphans=False)
        if not status['ok']:
            problems = ', '.join(i['code'] for i in status['issues'] if i['severity'] == 'error')
            raise IOError('Перед резервным копированием необходимо устранить нарушения: ' + problems)
        target = Path(destination).resolve()
        if target.is_relative_to(self.storage.root):
            raise ValueError('Копию необходимо сохранять ВНЕ папки проектов')
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError('Архив с этим именем уже существует')
        with tempfile.TemporaryDirectory(prefix='stobr_dbbackup_') as temp:
            db_copy = Path(temp) / 'workspace.sqlite3'
            src = sqlite3.connect(self.storage.db_path, timeout=30)
            dst = sqlite3.connect(db_copy)
            try:
                src.backup(dst)
                dst.commit()
            finally:
                dst.close()
                src.close()
            references, project_ids, key_projects = _files_from_database(db_copy)
            entries: dict[str, Path] = {'workspace.sqlite3': db_copy}
            for name, digest in references.items():
                file = safe_path(self.storage.root, name)
                if not file.is_file() or file_digest(file) != digest:
                    raise IOError(f'Повреждён или отсутствует файл из SQLite: {name}')
                entries[name] = file
            for pid in project_ids:
                for sidecar in ('rules.json', '.identity_key'):
                    name = _entry_name(f'{pid}/{sidecar}')
                    file = safe_path(self.storage.root, name)
                    if file.is_file():
                        if sidecar == '.identity_key' and file.stat().st_size != 32:
                            raise IOError('Некорректный секрет проекта: ' + pid)
                        entries[name] = file
                    elif sidecar == '.identity_key' and pid in key_projects:
                        raise IOError('Секрет проекта отсутствует: ' + pid)
            if len(entries) > MAX_FILES:
                raise ValueError('Слишком много файлов в рабочем пространстве')
            fd, temporary = tempfile.mkstemp(prefix='.stobr_archive_', suffix='.zip', dir=target.parent)
            os.close(fd)
            try:
                manifest_files = {}
                with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_DEFLATED,
                                     compresslevel=6, allowZip64=True) as zf:
                    for name, path in sorted(entries.items()):
                        _entry_name(name)
                        # Construct the ZIP member directly from its canonical POSIX
                        # name; ZipInfo.from_file normalizes paths on Windows.
                        info = zipfile.ZipInfo(name)
                        info.compress_type = zipfile.ZIP_DEFLATED
                        info.external_attr = 0o100600 << 16
                        info.file_size = path.stat().st_size
                        with path.open('rb') as source, zf.open(info, 'w', force_zip64=True) as writer:
                            shutil.copyfileobj(source, writer, length=1024 * 1024)
                        with zf.open(info) as stream:
                            digest = sha256()
                            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                                digest.update(chunk)
                        calculated = digest.hexdigest()
                        if name in references and calculated != references[name]:
                            raise IOError(f'Файл изменился во время резервного копирования: {name}')
                        if name == 'workspace.sqlite3' and calculated != file_digest(db_copy):
                            raise IOError('Снимок SQLite изменён во время копирования')
                        manifest_files[name] = {'sha256': calculated, 'bytes': zf.getinfo(name).file_size}
                    manifest = {'format': 'stat_obr_workspace_backup',
                                'version': FORMAT_VERSION,
                                'created_utc': datetime.now(timezone.utc).isoformat(),
                                'projects': len(project_ids),
                                'files': manifest_files,
                                'warning': 'UNENCRYPTED: contains all projects, source data and identity secrets'}
                    zf.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
                if target.exists():
                    raise FileExistsError('Архив с этим именем уже существует')
                os.replace(temporary, target)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
        return {'path': str(target), 'files': len(entries), 'projects': len(project_ids),
                'bytes': target.stat().st_size, 'encrypted': False}

    @staticmethod
    def restore(archive_path: str | Path, destination: str | Path, *,
                max_bytes: int = MAX_RESTORE_BYTES) -> dict:
        """Проверить архив, восстановить только в ещё НЕ существующую папку.

        Данные сначала извлекаются во временную папку на том же диске,
        полностью проверяются по SHA и связям, затем директория переименовывается.
        """
        target = Path(destination).resolve()
        if target.exists():
            raise FileExistsError('Для восстановления укажите новую, ещё не существующую папку')
        target.parent.mkdir(parents=True, exist_ok=True)
        archive = Path(archive_path).resolve()
        if not archive.is_file():
            raise FileNotFoundError(archive)
        with zipfile.ZipFile(archive, 'r') as zf:
            infos = zf.infolist()
            names = [i.filename for i in infos]
            if len(names) != len(set(names)) or 'manifest.json' not in names:
                raise ValueError('Архив содержит повторяющиеся имена или не имеет манифеста')
            if len(infos) > MAX_FILES + 1 or sum(i.file_size for i in infos) > max_bytes:
                raise ValueError('Превышены ограничения размера или количества файлов')
            for info in infos:
                if info.is_dir() or (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError('Архив содержит ссылки или некорректные записи')
                if info.filename != 'manifest.json':
                    # ZIP использует только канонические прямые слэши: разные
                    # имена не должны извлекаться в один и тот же файл.
                    if info.orig_filename != info.filename or info.filename != _entry_name(info.filename):
                        raise ValueError('Неканонический путь файла внутри ZIP')
            if zf.getinfo('manifest.json').file_size > 4 * 1024 * 1024:
                raise ValueError('Слишком большой манифест')
            manifest = json.loads(zf.read('manifest.json'))
            if (manifest.get('format') != 'stat_obr_workspace_backup' or
                manifest.get('version') != FORMAT_VERSION or
                not isinstance(manifest.get('files'), dict)):
                raise ValueError('Неподдерживаемый формат резервной копии')
            contents = manifest['files']
            if set(names) - {'manifest.json'} != set(contents) or 'workspace.sqlite3' not in contents:
                raise ValueError('Состав архива отличается от манифеста')
            with tempfile.TemporaryDirectory(prefix='.restore_stobr_', dir=target.parent) as temp:
                base = Path(temp)
                for info in infos:
                    if info.filename == 'manifest.json':
                        continue
                    name = info.filename
                    metadata = contents[name]
                    if (not isinstance(metadata, dict) or
                        not isinstance(metadata.get('sha256'), str) or
                        info.file_size != metadata.get('bytes')):
                        raise ValueError('Несогласованный размер или хеш в манифесте: ' + name)
                    target_file = safe_path(base, name)
                    target_file.parent.mkdir(parents=True, exist_ok=True)
                    digest = sha256()
                    with zf.open(info) as reader, target_file.open('xb') as writer:
                        for chunk in iter(lambda: reader.read(1024 * 1024), b''):
                            digest.update(chunk)
                            writer.write(chunk)
                    if digest.hexdigest() != metadata['sha256']:
                        raise IOError('Контрольная сумма архива не совпадает: ' + name)
                    # Файлы базы и исследований могут содержать персональные данные.
                    os.chmod(target_file, 0o600)
                # Пустые проекты не имеют файлов в ZIP, но их каталоги нужны.
                conn = sqlite3.connect(base / 'workspace.sqlite3')
                try:
                    for (pid,) in conn.execute('SELECT id FROM projects'):
                        safe_path(base, _entry_name(f'{pid}/rules.json')).parent.mkdir(parents=True, exist_ok=True)
                finally:
                    conn.close()
                store = ProjectStorage(base)
                report = WorkspaceDoctor(store).check(deep=False)
                if not report['ok']:
                    errors = [i['code'] for i in report['issues'] if i['severity'] == 'error']
                    raise IOError('Резервная копия содержит ошибки: ' + ', '.join(errors[:5]))
                # Данные не меняются; подмена существующей папки исключена.
                if target.exists():
                    raise FileExistsError('Целевая папка появилась во время восстановления')
                # TemporaryDirectory удалит пустой путь, так как он переименован.
                os.replace(base, target)
        return {'path': str(target), 'verified': True, 'projects': report['stats']['projects'],
                'datasets': report['stats']['datasets']}
