"""Неразрушающая диагностика всего Workspace, без Streamlit и изменения данных.

Проверяется SQLite, ссылки между объектами, версии, наличие файлов и SHA-256.
При deep=True дополнительно читаются версии DataFrame и сверяются размеры.
Диагностика НИЧЕГО не чинит и не создаёт недостающие ключи.
"""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import sqlite3

from .project_storage import ProjectStorage


def file_digest(path: Path) -> str:
    digest = sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def safe_path(root: Path, relative: str) -> Path:
    """Путь из SQLite не может покинуть рабочую директорию (включая symlink)."""
    path = Path(relative.replace('\\', '/'))
    if path.is_absolute() or '..' in path.parts or not relative:
        raise ValueError('Небезопасный путь внутри хранилища')
    target = (root / path).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError('Путь ведёт за пределы рабочего пространства')
    return target


class WorkspaceDoctor:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage

    def check(self, *, deep: bool = False, scan_orphans: bool = True) -> dict:
        issues: list[dict] = []
        stats = {'projects': 0, 'datasets': 0, 'versions': 0, 'verified_files': 0,
                 'orphan_files': 0, 'deep_checked_versions': 0}
        root = self.storage.root
        expected: set[Path] = {self.storage.db_path.resolve()}

        def issue(code, severity, detail):
            issues.append({'code': code, 'severity': severity, 'detail': str(detail)})

        def check_file(relative, checksum, tag):
            try:
                target = safe_path(root, relative)
            except ValueError:
                issue('unsafe_path', 'error', tag)
                return None
            expected.add(target)
            if not target.is_file():
                issue('missing_file', 'error', tag)
                return None
            try:
                if file_digest(target) != checksum:
                    issue('checksum_mismatch', 'error', tag)
                    return None
            except OSError as exc:
                issue('unreadable_file', 'error', f'{tag}: {type(exc).__name__}')
                return None
            stats['verified_files'] += 1
            return target

        try:
            # Только чтение; диагностика не запускает и не изменяет миграции.
            db = sqlite3.connect(f'file:{self.storage.db_path.as_posix()}?mode=ro', uri=True)
            db.row_factory = sqlite3.Row
            with db:
                quick = [r[0] for r in db.execute('PRAGMA quick_check').fetchall()]
                if quick != ['ok']:
                    issue('sqlite_integrity', 'error', ', '.join(quick[:5]))
                fk = db.execute('PRAGMA foreign_key_check').fetchall()
                if fk:
                    issue('foreign_keys', 'error', f'Нарушений внешних ключей: {len(fk)}')
                projects = db.execute('SELECT id FROM projects').fetchall()
                datasets = db.execute('SELECT id, project_id, source_path, source_sha256, current_version FROM datasets').fetchall()
                versions = db.execute('SELECT dataset_id, number, path, sha256, rows, cols, format FROM versions ORDER BY dataset_id, number').fetchall()
                stats.update(projects=len(projects), datasets=len(datasets), versions=len(versions))

                by_dataset = defaultdict(list)
                for version in versions:
                    by_dataset[version['dataset_id']].append(version)
                project_ids = {p['id'] for p in projects}
                for p in projects:
                    folder = safe_path(root, p['id'])
                    if not folder.is_dir():
                        issue('missing_project_directory', 'error', p['id'])
                    for sidecar in ('rules.json', '.identity_key'):
                        target = folder / sidecar
                        if target.is_file():
                            expected.add(target.resolve())
                            if sidecar == '.identity_key' and target.stat().st_size != 32:
                                issue('invalid_identity_secret', 'error', p['id'])
                            if sidecar == 'rules.json':
                                try:
                                    json.loads(target.read_text(encoding='utf-8'))
                                except (ValueError, OSError, UnicodeError):
                                    issue('invalid_rules', 'error', p['id'])

                ds_to_proj = {}
                for ds in datasets:
                    did, pid = ds['id'], ds['project_id']
                    ds_to_proj[did] = pid
                    if pid not in project_ids:
                        issue('missing_project_ref', 'error', did)
                    # Запрет ссылаться на корректно захешированный файл ДРУГОГО
                    # проекта или датасета: хеш сам по себе не доказывает владельца.
                    source = PurePosixPath(ds['source_path'].replace('\\', '/'))
                    if (len(source.parts) != 3 or source.parts[:2] != (pid, 'sources')
                            or source.stem != did or source.suffix not in
                            {'.csv', '.xlsx', '.xls', '.json'}):
                        issue('misplaced_source', 'error', did)
                    check_file(ds['source_path'], ds['source_sha256'], f'Источник датасета {did}')
                    assigned = by_dataset.get(did, [])
                    if not assigned:
                        issue('no_versions', 'error', did)
                        continue
                    nums = [v['number'] for v in assigned]
                    if nums != list(range(1, max(nums) + 1)):
                        issue('version_gap', 'error', did)
                    if ds['current_version'] != max(nums):
                        issue('current_version_mismatch', 'error', did)

                for v in versions:
                    did, version = v['dataset_id'], v['number']
                    label = f'Снимок {did}, версия {version}'
                    if did not in ds_to_proj:
                        issue('orphan_version_metadata', 'error', label)
                    pid = ds_to_proj.get(did)
                    fmt = v['format']
                    expected_filename = (f'v{version:06d}.parquet' if fmt == 'parquet'
                                         else f'v{version:06d}.json' if fmt in ('json-table', 'json-table-v2')
                                         else None)
                    path_parts = PurePosixPath(v['path'].replace('\\', '/')).parts
                    if (expected_filename is None or pid is None
                            or path_parts != (pid, 'datasets', did, expected_filename)):
                        issue('misplaced_snapshot', 'error', label)
                    target = check_file(v['path'], v['sha256'], label)
                    if target is not None and deep and did in ds_to_proj:
                        try:
                            frame = self.storage.load_dataset(ds_to_proj[did], did, version)
                            if frame.shape != (v['rows'], v['cols']):
                                issue('shape_mismatch', 'error', label)
                            stats['deep_checked_versions'] += 1
                        except Exception as exc:
                            issue('unreadable_snapshot', 'error', f'{label}: {type(exc).__name__}: {exc}')

                tables = {r['name'] for r in db.execute('SELECT name FROM sqlite_master WHERE type="table"')}
                # Дополнительная проверка ссылок на ИСТОРИЧЕСКИЕ версии.
                # FOREIGN KEY(dataset_id) недостаточен: ошибочный номер версии
                # SQLite не запрещает, хотя повторить расчёт уже невозможно.
                versioned = {
                    'identity_schemas': ('dataset_id', 'source_version'),
                    'research_groups': ('dataset_id', 'source_version'),
                    'research_group_revisions': ('dataset_id', 'source_version'),
                    'research_reports': ('dataset_id', 'source_version'),
                    'research_presets': ('dataset_id', 'source_version'),
                    'studies': ('dataset_id', 'source_version'),
                    'longitudinal_runs': ('dataset_id', 'source_version'),
                    'repeated_visits_runs': ('dataset_id', 'source_version'),
                    'rc_evidence': ('dataset_id', 'source_version'),
                }
                for table, (did_col, ver_col) in versioned.items():
                    if table not in tables:
                        continue
                    count = db.execute(
                        f'SELECT COUNT(*) FROM {table} m LEFT JOIN versions v '
                        f'ON v.dataset_id=m.{did_col} AND v.number=m.{ver_col} '
                        'WHERE v.dataset_id IS NULL').fetchone()[0]
                    if count:
                        issue('invalid_research_version', 'error', f'{table}: {count}')

                # Research Core 2.1. SQLite foreign keys ensure existence but
                # cannot guarantee evidence and hypotheses belong to SAME study.
                if {'rc_programs','rc_evidence','rc_hypotheses'} <= tables:
                    count = db.execute(
                        'SELECT COUNT(*) FROM rc_evidence e JOIN rc_programs p ON p.id=e.program_id '
                        'JOIN datasets d ON d.id=e.dataset_id '
                        'LEFT JOIN rc_hypotheses h ON h.id=e.hypothesis_id '
                        'WHERE d.project_id<>p.project_id OR '
                        '(e.hypothesis_id IS NOT NULL AND (h.id IS NULL OR h.program_id<>p.id))'
                    ).fetchone()[0]
                    if count:
                        issue('invalid_research_scope', 'error', f'Ссылок: {count}')
                    count = db.execute(
                        'SELECT COUNT(*) FROM rc_programs p LEFT JOIN rc_protocol_history h '
                        'ON h.program_id=p.id AND h.revision=p.revision '
                        'WHERE h.program_id IS NULL'
                    ).fetchone()[0]
                    if count:
                        issue('missing_protocol_revision', 'error', f'Протоколов: {count}')
                    count = db.execute(
                        'SELECT COUNT(*) FROM rc_hypotheses p LEFT JOIN rc_hypothesis_history h '
                        'ON h.hypothesis_id=p.id AND h.revision=p.revision '
                        'WHERE h.hypothesis_id IS NULL'
                    ).fetchone()[0]
                    if count:
                        issue('missing_hypothesis_revision', 'error', f'Гипотез: {count}')
                if 'rc_manifests' in tables:
                    for manifest in db.execute('SELECT id,graph_hash,manifest_json FROM rc_manifests'):
                        try:
                            content = json.loads(manifest['manifest_json'])
                            if (content.get('format') != 1 or content.get('graph_hash') != manifest['graph_hash']
                                    or not isinstance(content.get('hypotheses'), list)
                                    or not isinstance(content.get('evidence'), list)):
                                issue('invalid_research_manifest', 'error', manifest['id'])
                        except (ValueError,TypeError,AttributeError):
                            issue('invalid_research_manifest', 'error', manifest['id'])

                # Statistical Design Engine 2.2: semantic ownership, immutable
                # revision snapshots and provenance of executed calculations.
                if {'sd_plans','sd_plan_history','sd_runs'} <= tables:
                    for plan in db.execute('SELECT * FROM sd_plans'):
                        pid=plan['id']
                        program=db.execute('SELECT project_id FROM rc_programs WHERE id=?',
                                           (plan['program_id'],)).fetchone()
                        owner=db.execute('SELECT project_id FROM datasets WHERE id=?',
                                         (plan['dataset_id'],)).fetchone()
                        if not program or not owner or program['project_id']!=plan['project_id'] or owner['project_id']!=plan['project_id']:
                            issue('invalid_statistical_scope','error',pid)
                        try:
                            spec=json.loads(plan['spec_json'])
                            if (spec['dataset_id']!=plan['dataset_id'] or not isinstance(spec['dataset_version'],int)):
                                issue('invalid_statistical_spec','error',pid)
                            if spec.get('hypothesis_id'):
                                h=db.execute('SELECT program_id FROM rc_hypotheses WHERE id=?',
                                             (spec['hypothesis_id'],)).fetchone()
                                if not h or h['program_id']!=plan['program_id']:
                                    issue('invalid_statistical_hypothesis','error',pid)
                            snapshot=db.execute('SELECT 1 FROM versions WHERE dataset_id=? AND number=?',
                                                (plan['dataset_id'],spec['dataset_version'])).fetchone()
                            if not snapshot:
                                issue('invalid_statistical_source_version','error',pid)
                        except (ValueError,TypeError,KeyError,AttributeError):
                            issue('invalid_statistical_spec','error',pid)
                        historic=db.execute('SELECT spec_json FROM sd_plan_history WHERE plan_id=? AND revision=?',
                                            (pid,plan['revision'])).fetchone()
                        if not historic or historic['spec_json']!=plan['spec_json']:
                            issue('invalid_statistical_revision','error',pid)
                    for run in db.execute('SELECT * FROM sd_runs'):
                        plan=db.execute('SELECT dataset_id FROM sd_plans WHERE id=?',(run['plan_id'],)).fetchone()
                        history=db.execute('SELECT spec_json FROM sd_plan_history WHERE plan_id=? AND revision=?',
                                           (run['plan_id'],run['plan_revision'])).fetchone()
                        if not plan or not history:
                            issue('invalid_statistical_run_revision','error',run['id'])
                            continue
                        try:
                            spec=json.loads(history['spec_json'])
                            if (sha256(history['spec_json'].encode('utf-8')).hexdigest()!=run['spec_hash']
                                    or spec['dataset_version']!=run['dataset_version']
                                    or spec['dataset_id']!=plan['dataset_id']):
                                issue('invalid_statistical_run_source','error',run['id'])
                            if not db.execute('SELECT 1 FROM versions WHERE dataset_id=? AND number=?',
                                              (plan['dataset_id'],run['dataset_version'])).fetchone():
                                issue('invalid_statistical_run_version','error',run['id'])
                            if sha256(run['result_json'].encode('utf-8')).hexdigest()!=run['result_sha256']:
                                issue('invalid_statistical_result_checksum','error',run['id'])
                            value=json.loads(run['result_json'])
                            if not isinstance(value.get('result'),dict) or not isinstance(value.get('assessment'),dict):
                                issue('invalid_statistical_result','error',run['id'])
                        except (ValueError,TypeError,KeyError,AttributeError):
                            issue('invalid_statistical_result','error',run['id'])

                if 'cell_edit_events' in tables:
                    for field in ('source_version', 'target_version'):
                        count = db.execute(
                            'SELECT COUNT(*) FROM cell_edit_events e LEFT JOIN versions v '
                            f'ON v.dataset_id=e.dataset_id AND v.number=e.{field} '
                            'WHERE v.dataset_id IS NULL').fetchone()[0]
                        if count:
                            issue('invalid_edit_version', 'error', f'{field}: {count}')

                for table in ('matching_runs', 'matching_reviews'):
                    if table not in tables:
                        continue
                    for side in ('left', 'right'):
                        count = db.execute(
                            f'SELECT COUNT(*) FROM {table} m '
                            'LEFT JOIN datasets d ON '
                            f'd.id=m.{side}_dataset_id AND d.project_id=m.project_id '
                            'LEFT JOIN versions v ON '
                            f'v.dataset_id=d.id AND v.number=m.{side}_version '
                            'WHERE v.dataset_id IS NULL').fetchone()[0]
                        if count:
                            issue('invalid_matching_source', 'error', f'{table}.{side}: {count}')
                    if table == 'matching_runs':
                        count = db.execute(
                            'SELECT COUNT(*) FROM matching_runs m '
                            'LEFT JOIN datasets d ON '
                            'd.id=m.result_dataset_id AND d.project_id=m.project_id '
                            'WHERE d.id IS NULL').fetchone()[0]
                        if count:
                            issue('invalid_matching_result', 'error', str(count))

                if 'study_history' in tables:
                    count = db.execute(
                        'SELECT COUNT(*) FROM study_history h LEFT JOIN studies s '
                        'ON s.id=h.study_id WHERE s.id IS NULL').fetchone()[0]
                    if count:
                        issue('orphan_study_history', 'error', str(count))
                    count = db.execute(
                        'SELECT COUNT(*) FROM studies s LEFT JOIN study_history h '
                        'ON h.study_id=s.id AND h.revision=s.revision '
                        'WHERE h.study_id IS NULL').fetchone()[0]
                    if count:
                        issue('missing_study_revision', 'error', str(count))

                if 'row_lineage' in tables:
                    # Lineage ленивый: отсутствие строк для версии допустимо.
                    # Но ЧАСТИЧНЫЙ набор идентификаторов — повреждение проекта.
                    count = db.execute(
                        'SELECT COUNT(*) FROM ('
                        ' SELECT r.dataset_id,r.version FROM row_lineage r '
                        ' JOIN versions v ON v.dataset_id=r.dataset_id AND v.number=r.version '
                        ' GROUP BY r.dataset_id,r.version,v.rows '
                        ' HAVING COUNT(*) != v.rows OR MIN(r.row_position) != 0 '
                        ' OR MAX(r.row_position) != v.rows-1)').fetchone()[0]
                    if count:
                        issue('incomplete_row_lineage', 'error', str(count))

                # Data Intelligence 2.3: semantic annotations and their immutable revisions.
                if 'data_dictionaries' in tables:
                    dictionary_rows = db.execute('SELECT * FROM data_dictionaries').fetchall()
                    for record in dictionary_rows:
                        did = record['dataset_id']
                        ds_versions = by_dataset.get(did, [])
                        if did not in ds_to_proj or not ds_versions:
                            issue('invalid_dictionary_dataset', 'error', did)
                        elif not 1 <= record['source_version'] <= max(r['number'] for r in ds_versions):
                            issue('invalid_dictionary_source_version', 'error', did)
                        if record['revision'] < 1:
                            issue('invalid_dictionary_revision', 'error', did)
                        try:
                            fields = json.loads(record['fields_json'])
                            if not isinstance(fields, dict) or any(not isinstance(v, dict) for v in fields.values()):
                                issue('invalid_dictionary_json', 'error', did)
                        except (ValueError, TypeError):
                            issue('invalid_dictionary_json', 'error', did)
                    if 'data_dictionary_revisions' not in tables and dictionary_rows:
                        issue('missing_dictionary_history', 'error', 'Не найдена история паспортов переменных')
                    if 'data_dictionary_revisions' in tables:
                        history_rows = db.execute('SELECT * FROM data_dictionary_revisions ORDER BY dataset_id, revision').fetchall()
                        grouped = defaultdict(list)
                        for record in history_rows:
                            grouped[record['dataset_id']].append(record)
                            try:
                                val = json.loads(record['fields_json'])
                                if not isinstance(val, dict):
                                    issue('invalid_dictionary_history_json', 'error', record['dataset_id'])
                            except (ValueError, TypeError):
                                issue('invalid_dictionary_history_json', 'error', record['dataset_id'])
                        for record in dictionary_rows:
                            history = grouped.get(record['dataset_id'], [])
                            revisions = [r['revision'] for r in history]
                            if (revisions != list(range(1, record['revision']+1)) or not history
                                    or history[-1]['fields_json'] != record['fields_json']
                                    or history[-1]['source_version'] != record['source_version']):
                                issue('broken_dictionary_history', 'error', record['dataset_id'])
                        for did in grouped:
                            if did not in ds_to_proj:
                                issue('invalid_dictionary_history_dataset', 'error', did)

                # Workflow Studio 2.4: no execution, no modifications, verify DAG
                # schema, immutable revisions, pinned source SHA and result digests.
                if {'wf_workflows', 'wf_history', 'wf_runs'} <= tables:
                    from core.workflow_studio import _normalize, _digest
                    workflows = db.execute('SELECT * FROM wf_workflows').fetchall()
                    runs = db.execute('SELECT * FROM wf_runs').fetchall()
                    stats['workflows'] = len(workflows)
                    stats['workflow_runs'] = len(runs)
                    lookup = {r['id']: r for r in workflows}
                    for wf in workflows:
                        wid = wf['id']
                        history = db.execute('SELECT * FROM wf_history WHERE workflow_id=? ORDER BY revision', (wid,)).fetchall()
                        revisions = [r['revision'] for r in history]
                        if revisions != list(range(1, wf['revision']+1)) or not history or history[-1]['spec_json'] != wf['spec_json']:
                            issue('broken_workflow_history', 'error', wid)
                        try:
                            spec, order = _normalize(json.loads(wf['spec_json']))
                            for n in order:
                                if n['kind'] != 'source':
                                    continue
                                ds = n['config']['dataset_id']
                                version = n['config']['version']
                                if (ds_to_proj.get(ds) != wf['project_id']
                                    or not db.execute('SELECT 1 FROM versions WHERE dataset_id=? AND number=?',(ds,version)).fetchone()):
                                    issue('invalid_workflow_source','error',wid+':'+n['id'])
                        except (ValueError, TypeError, KeyError, OverflowError) as exc:
                            issue('invalid_workflow_spec','error',wid+':'+type(exc).__name__)
                    for run in runs:
                        wid = run['workflow_id']
                        wf = lookup.get(wid)
                        history = db.execute('SELECT spec_json FROM wf_history WHERE workflow_id=? AND revision=?',
                                             (wid, run['revision'])).fetchone()
                        if not wf or not history:
                            issue('invalid_workflow_run_revision','error',run['id'])
                            continue
                        try:
                            expected_spec_hash = _digest(json.loads(history['spec_json']))
                            if run['spec_hash'] != expected_spec_hash:
                                issue('invalid_workflow_run_spec_hash','error',run['id'])
                            summary = json.loads(run['results_json'])
                            if run['result_sha256'] != _digest(summary) or not isinstance(summary,list):
                                issue('invalid_workflow_result_checksum','error',run['id'])
                            source_spec, _ = _normalize(json.loads(history['spec_json']))
                            spec_by_id = {n['id']:n for n in source_spec['nodes'] if n['kind']=='source'}
                            sources = json.loads(run['sources_json'])
                            if not isinstance(sources,list) or len(sources)!=len(spec_by_id):
                                issue('invalid_workflow_run_sources','error',run['id'])
                                continue
                            for src in sources:
                                node = spec_by_id.get(src.get('node_id'))
                                d = src.get('dataset_id');v = src.get('version')
                                record = db.execute('SELECT sha256 FROM versions WHERE dataset_id=? AND number=?',(d,v)).fetchone()
                                if (not node or ds_to_proj.get(d)!=wf['project_id'] or not record
                                    or node['config']['dataset_id']!=d or node['config']['version']!=v
                                    or src.get('sha256')!=record['sha256']):
                                    issue('invalid_workflow_run_source','error',run['id'])
                        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
                            issue('invalid_workflow_run_json','error',run['id'])
                    if 'wf_research_links' in tables:
                        for link in db.execute('SELECT * FROM wf_research_links'):
                            workflow=lookup.get(link['workflow_id'])
                            program=db.execute('SELECT project_id FROM rc_programs WHERE id=?',(link['program_id'],)).fetchone()
                            hypothesis=(db.execute('SELECT program_id FROM rc_hypotheses WHERE id=?',(link['hypothesis_id'],)).fetchone()
                                        if link['hypothesis_id'] else None)
                            if (not workflow or not program or program['project_id'] != workflow['project_id']
                                    or (link['hypothesis_id'] and (not hypothesis or hypothesis['program_id']!=link['program_id']))
                                    or link['workflow_revision']>workflow['revision']):
                                issue('invalid_workflow_research_scope','error',link['workflow_id'])
                    if 'wf_published' in tables:
                        for output in db.execute('SELECT * FROM wf_published'):
                            run = db.execute('SELECT workflow_id,revision FROM wf_runs WHERE id=?',(output['run_id'],)).fetchone()
                            ds = db.execute('SELECT project_id FROM datasets WHERE id=?',(output['dataset_id'],)).fetchone()
                            if not run or not ds or run['workflow_id'] not in lookup or lookup[run['workflow_id']]['project_id']!=ds['project_id']:
                                issue('invalid_workflow_published_scope','error',output['run_id'])

                if 'identity_schemas' in tables:
                    with_keys = db.execute('SELECT DISTINCT d.project_id FROM identity_schemas s '
                                           'JOIN datasets d ON d.id=s.dataset_id').fetchall()
                    for r in with_keys:
                        secret = safe_path(root, f"{r['project_id']}/.identity_key")
                        if not secret.is_file() or secret.stat().st_size != 32:
                            issue('missing_identity_secret', 'error', r['project_id'])
                if 'row_lineage' in tables:
                    invalid = db.execute('SELECT COUNT(*) FROM row_lineage r '
                                         'LEFT JOIN versions v ON v.dataset_id=r.dataset_id AND v.number=r.version '
                                         'WHERE v.dataset_id IS NULL').fetchone()[0]
                    if invalid:
                        issue('invalid_lineage_version', 'error', f'Записей: {invalid}')
            db.close()
        except (sqlite3.DatabaseError, OSError, ValueError) as exc:
            issue('database_unreadable', 'error', f'{type(exc).__name__}: {exc}')
        if scan_orphans:
            for project in root.iterdir():
                if not project.is_dir():
                    continue
                for section in ('sources', 'datasets'):
                    path = project / section
                    if not path.is_dir():
                        continue
                    for item in path.rglob('*'):
                        if item.is_file() and item.resolve() not in expected:
                            stats['orphan_files'] += 1
                            issue('orphan_file', 'warning', str(item.relative_to(root)))
        return {'ok': not any(x['severity'] == 'error' for x in issues),
                'stats': stats, 'issues': issues,
                'deep': deep}
