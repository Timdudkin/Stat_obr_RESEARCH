"""Stat_obr Next API: локальный сервер, использующий неизменённое ядро Workspace RC4.
Не открывайте порт наружу: аутентификация для многопользовательского режима не реализована.
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, Body, File, HTTPException, Query, UploadFile, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.background import BackgroundTask
from starlette.responses import JSONResponse

from core.project_storage import ProjectStorage, ConflictError
from core.project_manager import ProjectManager
from core.dataset_manager import DatasetManager
from core.operation_manager import OperationManager
from core.cell_editor import ControlledCellEditor
from core.row_lineage import RowLineage
from core.identity_manager import IdentityManager, audit_identifiers
from core.project_matching import ProjectMatching
from core.research_manager import ResearchManager
from core.study_manager import StudyManager
from core.research_core import ResearchCore
from core.statistical_design import StatisticalDesignEngine
from core.longitudinal_manager import LongitudinalManager
from core.repeated_visits_manager import RepeatedVisitsManager
from core.longitudinal import available_visits
from core.analysis_plans import run_analysis_plan
from core.workspace_backup import WorkspaceArchive
from core.workspace_health import WorkspaceDoctor
from core.csv_reader import read_csv_preserve_leading_zeros
from core.data_quality import replacement_preview, limits_preview
from core.quality_assistance import friendly_types, suggest_values, imputation_preview
from core.missing_cleanup import cleanup_preview, without_positions
from core.data_intelligence import DataDictionary
from core.workflow_studio import WorkflowStudio
from core.table_analysis import search_mask, analyse
from core.descriptive_studio import DescriptiveStudio
from core.descriptive_reports import encoded_report
from core.safe_formulas import derived_preview
from core.analysis_safety import identifier_hints, check_analysis_identifiers
from modules.duplicate_matching import group_duplicates, fuzzy_duplicates, removal_positions
from modules.group_builder import group_mask
from modules.pathology_analysis import audit_encodings, compare_levels

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
DATA_ROOT = Path(os.environ.get('STOBR_DATA_DIR', str(ROOT / 'projects'))).resolve()
STATIC_ROOT = ROOT / 'frontend' / 'dist'
MAX_FILE = 30 * 1024 * 1024
# Local mode retains the same managers. Cloud mode binds a complete workspace
# to each request; no mutable process-global data path or user identity.
from contextvars import ContextVar
from types import SimpleNamespace

CLOUD_MODE = os.environ.get('STOBR_CLOUD_MODE') == '1'
workspace_context = ContextVar('statobr_workspace', default=None)


def create_workspace(root):
    storage = ProjectStorage(root)
    projects = ProjectManager(storage)
    datasets = DatasetManager(storage)
    operations = OperationManager(storage)
    editor = ControlledCellEditor(storage)
    lineage = RowLineage(storage)
    identity = IdentityManager(storage)
    matching = ProjectMatching(storage)
    research = ResearchManager(storage)
    studies = StudyManager(storage)
    research_core = ResearchCore(storage)
    statistical_design = StatisticalDesignEngine(storage)
    paired = LongitudinalManager(storage)
    repeated = RepeatedVisitsManager(storage)
    dictionary = DataDictionary(storage)
    workflow_studio = WorkflowStudio(storage)
    descriptive_studio = DescriptiveStudio(storage)
    return SimpleNamespace(storage=storage, projects=projects, datasets=datasets, operations=operations, editor=editor, lineage=lineage, identity=identity, matching=matching, research=research, studies=studies, research_core=research_core, statistical_design=statistical_design, paired=paired, repeated=repeated, dictionary=dictionary, workflow_studio=workflow_studio, descriptive_studio=descriptive_studio)


class _WorkspaceProxy:
    def __init__(self, name):
        self.name = name

    def __getattr__(self, name):
        current = workspace_context.get()
        if current is None:
            raise RuntimeError("Cloud workspace context is missing")
        return getattr(getattr(current, self.name), name)


if CLOUD_MODE:
    storage = _WorkspaceProxy('storage')
    projects = _WorkspaceProxy('projects')
    datasets = _WorkspaceProxy('datasets')
    operations = _WorkspaceProxy('operations')
    editor = _WorkspaceProxy('editor')
    lineage = _WorkspaceProxy('lineage')
    identity = _WorkspaceProxy('identity')
    matching = _WorkspaceProxy('matching')
    research = _WorkspaceProxy('research')
    studies = _WorkspaceProxy('studies')
    research_core = _WorkspaceProxy('research_core')
    statistical_design = _WorkspaceProxy('statistical_design')
    paired = _WorkspaceProxy('paired')
    repeated = _WorkspaceProxy('repeated')
    dictionary = _WorkspaceProxy('dictionary')
    workflow_studio = _WorkspaceProxy('workflow_studio')
    descriptive_studio = _WorkspaceProxy('descriptive_studio')
else:
    from update_manager import ensure_slot_guard, assert_workspace_compatible
    ensure_slot_guard(ROOT)
    assert_workspace_compatible(ROOT,DATA_ROOT)
    _local_workspace = create_workspace(DATA_ROOT)
    storage = _local_workspace.storage
    projects = _local_workspace.projects
    datasets = _local_workspace.datasets
    operations = _local_workspace.operations
    editor = _local_workspace.editor
    lineage = _local_workspace.lineage
    identity = _local_workspace.identity
    matching = _local_workspace.matching
    research = _local_workspace.research
    studies = _local_workspace.studies
    research_core = _local_workspace.research_core
    statistical_design = _local_workspace.statistical_design
    paired = _local_workspace.paired
    repeated = _local_workspace.repeated
    dictionary = _local_workspace.dictionary
    workflow_studio = _local_workspace.workflow_studio
    descriptive_studio = _local_workspace.descriptive_studio

app = FastAPI(title='Stat_obr Next API', version=json.loads((ROOT / 'version.json').read_text(encoding='utf-8'))['version'], docs_url='/api/docs', redoc_url=None, openapi_url='/api/openapi.json')
app.add_middleware(TrustedHostMiddleware, allowed_hosts=(
    [os.environ['STOBR_CLOUD_HOST'].split(':',1)[0]] if CLOUD_MODE else ['127.0.0.1', 'localhost', 'testserver', '[::1]']))

@app.middleware('http')
async def local_origin_only(request: Request, call_next):
    # Локальный API без логина нельзя использовать с посторонних сайтов.
    # Origin может отсутствовать у Python/CLI-клиента; браузерные запросы
    # с чужого Origin блокируем до выполнения любых файловых операций.
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        origin = request.headers.get('origin')
        allowed = ({'https://' + os.environ['STOBR_CLOUD_HOST']} if CLOUD_MODE else
                   {'http://127.0.0.1:8765', 'http://localhost:8765'})
        if origin and origin not in allowed:
            return JSONResponse(status_code=403, content={'detail':'Запрос с постороннего веб-сайта заблокирован'})
        site = request.headers.get('sec-fetch-site', '')
        if site == 'cross-site':
            return JSONResponse(status_code=403, content={'detail':'Межсайтовый запрос заблокирован'})
    return await call_next(request)



@app.exception_handler(ConflictError)
def on_conflict(_, exc):
    return JSONResponse(status_code=409, content={'detail': str(exc)})


@app.exception_handler((ValueError))
def on_value(_, exc):
    return JSONResponse(status_code=400, content={'detail': str(exc)})


@app.exception_handler((KeyError))
def on_key(_, exc):
    return JSONResponse(status_code=404, content={'detail': str(exc).strip("'\"")})


@app.exception_handler((IOError))
def on_io(_, exc):
    return JSONResponse(status_code=422, content={'detail': str(exc)})


from core.exact_values import records as exact_records, scalar as exact_scalar, JS_MAX_INTEGER


def safe(obj: Any):
    if isinstance(obj, pd.DataFrame):
        return exact_records(obj)
    if isinstance(obj, pd.Series):
        return {str(k): exact_scalar(v, browser=True) for k, v in obj.items()}
    if isinstance(obj, (np.integer, np.floating, np.bool_)):
        return safe(obj.item())
    if obj is pd.NA or obj is pd.NaT:
        return None
    if isinstance(obj, int) and not isinstance(obj, bool) and abs(obj) > JS_MAX_INTEGER:
        return str(obj)
    if isinstance(obj, float):
        return obj if np.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [safe(v) for v in obj]
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    return obj


def parse_import(name, raw, separator='auto', decimal='auto', sheet='', text_columns=(), missing=(), preview=False):
    if not raw:
        raise ValueError('Файл пуст. Выберите таблицу с данными.')
    suffix = Path(name).suffix.lower()
    sheets = []
    if suffix == '.csv':
        for encoding in ('utf-8-sig', 'cp1251'):
            try:
                df = read_csv_preserve_leading_zeros(raw, encoding, separator, decimal, text_columns, missing)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError('Невозможно определить кодировку CSV.')
    elif suffix in {'.xls', '.xlsx'}:
        try:
            with pd.ExcelFile(io.BytesIO(raw)) as book:
                sheets = book.sheet_names
                df = book.parse(sheet or sheets[0], dtype=object, keep_default_na=False)
        except ImportError as exc:
            raise ValueError('Для чтения .xls установите xlrd или сохраните книгу как .xlsx.') from exc
        except Exception as exc:
            raise ValueError('Проверьте формат книги Excel и выбранный лист.') from exc
    elif suffix == '.json':
        # Decode row-oriented JSON without pandas' float inference on large IDs.
        parsed = json.loads(raw)
        if not isinstance(parsed, (list, dict)):
            raise ValueError('JSON должен содержать таблицу')
        df = pd.DataFrame(parsed, dtype=object)
    else:
        raise ValueError('Поддерживаются CSV, XLS, XLSX и JSON.')
    df.columns = df.columns.map(str)
    if suffix != '.csv':
        for col in df:
            series = pd.Series([None if isinstance(v,str) and v in ('', *missing) else v for v in df[col]], index=df.index, dtype=object)
            if col in text_columns or all(isinstance(v,str) for v in series.dropna()):
                df[col] = series.astype('string')
            elif any(isinstance(v, (int, np.integer)) and not isinstance(v, (bool, np.bool_)) and abs(v) > JS_MAX_INTEGER for v in series.dropna()):
                df[col] = series.astype('string')
            elif len(series.dropna()) and all(isinstance(v, (int, np.integer)) and not isinstance(v, (bool, np.bool_)) for v in series.dropna()):
                df[col] = series.astype('Int64' if series.isna().any() else 'int64')
            else:
                df[col] = series.infer_objects()
    if df.empty and not (preview and sheets):
        raise ValueError('Таблица пуста. Нужна хотя бы одна строка данных.')
    if len(df)>200_000 or len(df.columns)>300:
        raise ValueError('Допускается до 200 тыс. строк и 300 столбцов.')
    return df, sheets


def read_frame(name, raw):
    return parse_import(name, raw)[0]


async def import_input(file, separator, decimal, sheet, text_columns, missing, preview=False):
    name = Path(file.filename or '').name
    raw = await file.read(MAX_FILE + 1)
    if len(raw)>MAX_FILE:
        raise HTTPException(413, detail='Файл превышает лимит 30 МБ')
    def strings(value):
        items = json.loads(value)
        if not isinstance(items,list) or any(not isinstance(x,str) for x in items):
            raise ValueError('Некорректный список настроек импорта.')
        return items
    df, sheets = parse_import(name, raw, separator, decimal, sheet, strings(text_columns), strings(missing), preview)
    return name, raw, df, sheets


@app.post('/api/import/preview')
async def preview_import(file: UploadFile = File(...), separator: str='auto', decimal: str='auto',
                         sheet: str='', text_columns: str='[]', missing: str='[]'):
    _, _, df, sheets = await import_input(file, separator, decimal, sheet, text_columns, missing, preview=True)
    return {'columns':list(df.columns), 'dtypes':{k:str(v) for k,v in df.dtypes.items()},
            'rows':safe(df.head(8)), 'total':len(df), 'sheets':sheets,
            'missing':{k:int(v) for k,v in df.isna().sum().items()}}


def active(pid: str, did: str) -> tuple[dict, pd.DataFrame]:
    item = storage.get_dataset(pid, did)
    return item, storage.load_dataset(pid, did)


def status(pid: str, did: str):
    meta = storage.get_dataset(pid, did)
    return {'dataset': meta, 'versions': storage.list_versions(pid, did)}


@app.get('/api/updates/status')
def updates_status():
    root = Path(os.environ.get('STOBR_INSTALL_ROOT', str(ROOT)))
    import update_manager as updater
    return {'version': app.version, **updater.channel_config(ROOT), 'channels_enabled': os.environ.get('STOBR_CHANNELS') == '1', 'hidden': os.environ.get('STOBR_HIDDEN') == '1', 'enabled': bool(os.environ.get('STOBR_UPDATE_REQUEST') and getattr(app.state, 'request_shutdown', None)),
            'progress_enabled':os.environ.get('STOBR_PROGRESS')=='1', 'progress_token':Path(os.environ.get('STOBR_UPDATE_REQUEST','')).stem if os.environ.get('STOBR_PROGRESS')=='1' else None, 'installation':updater.installation_info(root,ROOT,DATA_ROOT), 'receipts':updater.receipts(root),
            'status':updater.status_snapshot(root)}

@app.get('/api/updates/check')
def updates_check():
    import sys
    if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
    import update_manager as updater
    try:
        release = updater.latest(Path(os.environ.get('STOBR_INSTALL_ROOT', str(ROOT))))
        return {'current': app.version, 'latest': release['version'], 'available': updater.version_key(release['version']) > updater.version_key(app.version), 'notes': release['notes'], 'url': release['url'], 'sizes':release.get('sizes',{}), 'published_at':release.get('published_at')}
    except Exception as exc:
        raise HTTPException(503, 'Не удалось проверить релиз GitHub: ' + str(exc)) from exc

@app.get('/api/updates/channels')
def updates_channels():
    import update_manager as updater
    try:
        root=Path(os.environ.get('STOBR_INSTALL_ROOT',str(ROOT)))
        return {'channels':[{k:v for k,v in item.items() if k!='urls'} for item in updater.channels(root)]}
    except Exception as exc:
        raise HTTPException(503,'Не удалось получить список сборок: '+str(exc)) from exc

@app.post('/api/updates/switch')
def updates_switch(request: Request, body: dict = Body(...)):
    import update_manager as updater
    import re
    marker=os.environ.get('STOBR_UPDATE_REQUEST'); shutdown=getattr(app.state,'request_shutdown',None)
    if request.headers.get('origin') not in ('http://127.0.0.1:8765','http://localhost:8765'): raise HTTPException(403,'Требуется локальный интерфейс')
    if os.environ.get('STOBR_CHANNELS')!='1' or not marker or not shutdown: raise HTTPException(409,'Требуется новая чистая установка программы')
    tag=body.get('tag'); action=body.get('action','switch')
    if action not in ('switch','stop'): raise HTTPException(400,'Некорректное действие')
    if action=='switch':
        if not isinstance(tag,str) or not (updater.PREVIEW_TAG.fullmatch(tag) or re.fullmatch(r'v\d+\.\d+\.\d+',tag)): raise HTTPException(400,'Некорректный релиз')
        if tag==updater.channel_config(ROOT)['tag']: raise HTTPException(400,'Сборка уже установлена')
    try:
        with open(marker,'x',encoding='utf-8') as f: json.dump({'action':action,'tag':tag},f)
        if action=='switch': updater.write_json(Path(marker).parent/'status.json',{'phase':'updating','message':'Переключение сборки…'})
    except FileExistsError: raise HTTPException(409,'Операция уже запрошена')
    return JSONResponse({'accepted':True},background=BackgroundTask(shutdown))

@app.post('/api/updates/install')
def updates_install(request: Request, body: dict = Body(...)):
    from starlette.background import BackgroundTask
    import re
    marker = os.environ.get('STOBR_UPDATE_REQUEST')
    shutdown = getattr(app.state, 'request_shutdown', None)
    if request.headers.get('origin') not in ('http://127.0.0.1:8765', 'http://localhost:8765'):
        raise HTTPException(403, 'Требуется запрос из локального интерфейса')
    if not marker or not shutdown: raise HTTPException(409, 'Запустите приложение через штатный launcher')
    target = body.get('version')
    if not isinstance(target, str) or not re.fullmatch(r'\d+\.\d+\.\d+', target): raise HTTPException(400, 'Некорректная версия')
    if tuple(map(int,target.split('.'))) <= tuple(map(int,app.version.split('-')[0].split('.'))): raise HTTPException(400, 'Версия не новее установленной')
    try:
        import sys
        if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
        from update_manager import write_json
        write_json(Path(marker).parent / 'status.json', {'phase':'updating','message':'Сервер завершает работу перед обновлением…'})
        with open(marker, 'x', encoding='utf-8') as f: json.dump({'version':target},f)
    except FileExistsError: raise HTTPException(409, 'Обновление уже запрошено')
    return JSONResponse({'accepted':True},background=BackgroundTask(shutdown))

@app.get('/api/health')
def health():
    return {'ok': True, 'service': 'Stat_obr Next', 'version': app.version, 'storage': str(DATA_ROOT)}


@app.get('/api/projects')
def list_projects():
    return {'projects': projects.list()}


@app.post('/api/projects', status_code=201)
def create_project(body: dict = Body(...)):
    return projects.create(str(body.get('name', '')), str(body.get('description', '')))


@app.get('/api/projects/{pid}')
def project_detail(pid: str):
    p = projects.get(pid)
    items = storage.list_datasets(pid)
    return {'project': p, 'datasets': items, 'actions': storage.list_actions(pid)[:15],
            'numbers': {'datasets': len(items), 'versions': sum(d['current_version'] for d in items)}}


@app.post('/api/projects/{pid}/rename')
def rename_project(pid: str, body: dict = Body(...)):
    projects.rename(pid, str(body.get('name', '')))
    return projects.get(pid)


# Research Core 2.1: project-level scientific plans and traceable evidence.
# They complement the legacy dataset-scoped study cards; they do NOT execute
# arbitrary workflows or claim that a registered hypothesis was scientifically proven.
@app.get('/api/projects/{pid}/research')
def research_programs(pid: str):
    return {'programs': research_core.list(pid)}


@app.post('/api/projects/{pid}/research', status_code=201)
def create_research_program(pid: str, body: dict = Body(...)):
    return research_core.create(pid, body)


@app.get('/api/projects/{pid}/research/{rid}')
def research_program_detail(pid: str, rid: str):
    return research_core.get(pid, rid)


@app.put('/api/projects/{pid}/research/{rid}/protocol')
def update_research_protocol(pid: str, rid: str, body: dict = Body(...)):
    return research_core.update_protocol(pid, rid, body.get('expected_revision'), body.get('spec'))


@app.get('/api/projects/{pid}/research/{rid}/history')
def research_protocol_history(pid: str, rid: str):
    return {'revisions': research_core.protocol_history(pid, rid)}


@app.post('/api/projects/{pid}/research/{rid}/hypotheses', status_code=201)
def add_research_hypothesis(pid: str, rid: str, body: dict = Body(...)):
    return research_core.add_hypothesis(pid, rid, body)


@app.put('/api/projects/{pid}/research/{rid}/hypotheses/{hid}')
def update_research_hypothesis(pid: str, rid: str, hid: str, body: dict = Body(...)):
    return research_core.update_hypothesis(pid, rid, hid, body.get('expected_revision'), body.get('spec'))


@app.post('/api/projects/{pid}/research/{rid}/evidence', status_code=201)
def add_research_evidence(pid: str, rid: str, body: dict = Body(...)):
    return research_core.add_evidence(pid, rid, body)


@app.delete('/api/projects/{pid}/research/{rid}/evidence/{eid}')
def delete_research_evidence(pid: str, rid: str, eid: str):
    research_core.remove_evidence(pid, rid, eid)
    return {'ok': True}


@app.post('/api/projects/{pid}/research/{rid}/manifests', status_code=201)
def freeze_research_protocol(pid: str, rid: str, body: dict = Body(...)):
    return research_core.freeze(pid, rid, body.get('title', ''))


@app.get('/api/projects/{pid}/research/{rid}/manifests/{mid}')
def read_research_manifest(pid: str, rid: str, mid: str):
    return research_core.get_manifest(pid, rid, mid)


# Statistical Design Engine 2.2: registered, revisioned, inspectable analyses.
@app.get('/api/projects/{pid}/datasets/{did}/design/metadata')
def stat_design_metadata(pid: str, did: str):
    ds, frame = active(pid, did)
    suspect = identifier_hints(frame)
    columns = []
    for key in frame.columns:
        col = frame[key]
        values = col.dropna().astype('string').str.strip().unique().tolist()
        numeric = pd.to_numeric(col, errors='coerce')
        finite = int(np.isfinite(numeric).sum())
        columns.append({'name':str(key),'dtype':str(col.dtype),
                        'numeric_count':finite,'nonmissing_count':int(col.notna().sum()),
                        'identifier_warning':suspect.get(str(key)),
                        'levels':values[:20] if len(values)<=20 else [],
                        'distinct_values':int(len(values))})
    return {'dataset_id':did,'version':ds['current_version'],
            'rows':len(frame),'columns':columns}


@app.get('/api/projects/{pid}/research/{rid}/designs')
def stat_designs(pid: str, rid: str):
    return {'plans': statistical_design.list(pid, rid)}


@app.post('/api/projects/{pid}/research/{rid}/designs/preview')
def preview_stat_design(pid: str, rid: str, body: dict = Body(...)):
    return statistical_design.preview(pid, rid, body)


@app.post('/api/projects/{pid}/research/{rid}/designs', status_code=201)
def create_stat_design(pid: str, rid: str, body: dict = Body(...)):
    return statistical_design.create(pid, rid, body)


@app.get('/api/projects/{pid}/research/{rid}/designs/{plan_id}')
def read_stat_design(pid: str, rid: str, plan_id: str):
    return statistical_design.get(pid, rid, plan_id)


@app.put('/api/projects/{pid}/research/{rid}/designs/{plan_id}')
def change_stat_design(pid: str, rid: str, plan_id: str, body: dict = Body(...)):
    return statistical_design.update(pid, rid, plan_id, body.get('expected_revision'), body.get('spec'))


@app.post('/api/projects/{pid}/research/{rid}/designs/{plan_id}/runs', status_code=201)
def execute_stat_design(pid: str, rid: str, plan_id: str, body: dict = Body(...)):
    return statistical_design.run(pid, rid, plan_id, body.get('expected_revision'))


@app.get('/api/projects/{pid}/research/{rid}/designs/{plan_id}/runs')
def stat_design_runs(pid: str, rid: str, plan_id: str):
    return {'runs': statistical_design.runs(pid, rid, plan_id)}


@app.get('/api/projects/{pid}/datasets')
def list_datasets(pid: str):
    return {'datasets': storage.list_datasets(pid)}


@app.post('/api/projects/{pid}/datasets', status_code=201)
async def upload_dataset(pid: str, file: UploadFile = File(...), separator: str='auto', decimal: str='auto',
                         sheet: str='', text_columns: str='[]', missing: str='[]'):
    name, raw, df, _ = await import_input(file, separator, decimal, sheet, text_columns, missing)
    return datasets.register(pid, name, raw, df)


@app.get('/api/projects/{pid}/datasets/{did}/table')
def table(pid: str, did: str, page: int = Query(1, ge=1), size: int = Query(30, ge=1, le=200),
          search: str = Query('', max_length=180), column: str = Query('', max_length=200)):
    ds = storage.get_dataset(pid, did)
    df = storage.load_dataset(pid, did, ds['current_version']).reset_index(drop=True)
    total = len(df)
    indices = df.index[search_mask(df, search, column)]
    filtered = len(indices)
    page_positions = indices[(page - 1) * size: page * size].to_list()
    rows = safe(df.iloc[page_positions].copy())
    ids = lineage.snapshot(pid, did, ds['current_version'])
    for index, position in enumerate(page_positions):
        rows[index].setdefault('_row_position', position)
        rows[index].setdefault('_row_id', ids[position]['row_id'])
    return {'dataset': ds, 'columns': [str(c) for c in df.columns],
            'dtypes': {str(k): str(v) for k, v in df.dtypes.items()},
            'row_meta':[{'id':ids[p]['row_id'],'position':p} for p in page_positions], 'rows': rows, 'page': page, 'size': size, 'total': total,
            'search':search, 'filtered': filtered, 'pages': max(1, (filtered + size - 1)//size)}


@app.post('/api/projects/{pid}/datasets/{did}/table-analysis')
def table_analysis(pid: str, did: str, body: dict = Body(...)):
    ds = storage.get_dataset(pid,did)
    version = body.get('version')
    if version != ds['current_version']:
        raise ConflictError('Таблица изменилась. Обновите её перед расчётом.')
    frame = storage.load_dataset(pid,did,version).reset_index(drop=True)
    return safe({**analyse(frame,body,detail=body.get('detail') is True),
                 'dataset':ds['name'],'version':version})


@app.post('/api/projects/{pid}/datasets/{did}/excluded-rows')
def excluded_rows(pid: str, did: str, body: dict = Body(...)):
    # Report source positions only; return no subject identifiers or measurements.
    version = body.get('version')
    if type(version) is not int or version < 1:
        raise ValueError('Укажите версию таблицы.')
    frame = storage.load_dataset(pid, did, version).reset_index(drop=True)
    goal, cfg = body.get('kind'), body.get('config', {})
    if goal not in ('describe','chart','correlation','welch','paired') or not isinstance(cfg,dict):
        raise ValueError('Неизвестный вид расчёта.')
    def field(key):
        if not isinstance(key,str) or key not in frame.columns:
            raise ValueError('Показатель отсутствует в таблице.')
        return frame[key]
    def invalid(key):
        return ~np.isfinite(pd.to_numeric(field(key), errors='coerce').astype(float))
    reasons = pd.Series('', index=frame.index)
    if goal=='correlation':
        reasons.loc[invalid(cfg.get('x')) | invalid(cfg.get('y'))] = 'Пропуск в паре показателей'
    elif goal in ('welch','paired'):
        level = field(cfg.get('condition')).astype('string').str.strip()
        target = level.isin([cfg.get('level_a'),cfg.get('level_b')])
        reasons.loc[~target] = 'Другое условие'
        reasons.loc[target & invalid(cfg.get('outcome'))] = 'Нет числового значения'
        if goal=='paired':
            subject = field(cfg.get('subject')).astype('string').str.strip()
            valid = reasons.eq('')
            complete = level[valid].groupby(subject[valid]).transform('nunique').eq(2)
            reasons.loc[complete.index[~complete]] = 'Нет второго измерения с заполненным значением'
    else:
        cols=cfg.get('columns', [])
        col=cols[0] if goal=='describe' and isinstance(cols,list) and len(cols)==1 else cfg.get('column')
        reasons.loc[invalid(col)] = 'Нет числового значения'
    excluded = reasons[reasons.ne('')]
    page = body.get('page',1)
    if type(page) is not int or page<1:
        raise ValueError('Некорректная страница.')
    return {'total':len(excluded),'page':page,'rows':[{'row':int(i)+1,'reason':why}
            for i,why in excluded.iloc[(page-1)*50:page*50].items()]}


@app.get('/api/projects/{pid}/datasets/{did}/versions')
def versions(pid: str, did: str):
    return status(pid, did)


@app.get('/api/projects/{pid}/datasets/{did}/audit')
def audit(pid: str, did: str):
    ds, df = active(pid, did)
    cols = []
    human_columns = friendly_types(df)
    effective_counts = {entry['name']: entry['missing'] for entry in human_columns}
    hints = identifier_hints(df)
    for c in df.columns:
        s = df[c]
        cols.append({'name':str(c), 'dtype':str(s.dtype), 'missing':int(s.isna().sum()), 'effective_missing':effective_counts.get(str(c),0),
                     'unique':int(s.nunique(dropna=True)), 'filled':int(s.notna().sum()),
                     'identifier_warning':hints.get(str(c))})
    return {'version':ds['current_version'], 'rows':len(df), 'columns':cols,
            'duplicates': int(df.duplicated().sum()), 'missing':int(df.isna().sum().sum()),
            'effective_missing':sum(effective_counts.values()), 'friendly_columns': safe(human_columns)}


@app.post('/api/projects/{pid}/datasets/{did}/edits/preview')
def edits_preview(pid: str, did: str, body: dict = Body(...)):
    pre = editor.prepare(pid, did, int(body['version']), body['edits'])
    return {'changes':safe(pre.changes), 'count':len(pre.changes), 'source_version':pre.version}


@app.post('/api/projects/{pid}/datasets/{did}/edits')
def edits_apply(pid: str, did: str, body: dict = Body(...)):
    return safe(editor.apply(pid,did,int(body['version']),body['edits'],str(body.get('description','Правка значений'))))


@app.post('/api/projects/{pid}/datasets/{did}/restore')
def restore(pid: str, did: str, body: dict = Body(...)):
    v = operations.restore(pid,did,int(body['target_version']),int(body['expected_version']))
    return {'version':v}


@app.post('/api/projects/{pid}/datasets/{did}/duplicates/search')
def duplicates_search(pid:str,did:str,body:dict=Body(...)):
    ds,df=active(pid,did)
    mode=body.get('mode','exact')
    cols=body.get('columns') or list(df.columns)
    if not isinstance(cols,list) or any(c not in df.columns for c in cols):
        raise ValueError('Выберите существующие столбцы')
    if mode=='fuzzy':
        name_col=body.get('name_column')
        if name_col not in df.columns: raise ValueError('Укажите столбец ФИО')
        extras=body.get('exact_columns',[])
        if not isinstance(extras,list): raise ValueError('Некорректные дополнительные поля')
        candidates=fuzzy_duplicates(df,name_col,extras,float(body.get('cutoff',85)))
    elif mode in ('exact','normalized'):
        candidates=group_duplicates(df,cols,normalized=(mode=='normalized'))
    else: raise ValueError('Неизвестный режим поиска дубликатов')
    candidates_rows = []
    for candidate in safe(candidates.head(300)):
        first, second = int(candidate['Оставить строку']), int(candidate['Возможный дубликат'])
        candidates_rows.append({**candidate, 'first_values': exact_records(df.iloc[[first-1]])[0],
                                'second_values': exact_records(df.iloc[[second-1]])[0]})
    return {'candidates': candidates_rows, 'count':len(candidates),'source_version':ds['current_version'],
            'truncated':len(candidates)>300}


@app.post('/api/projects/{pid}/datasets/{did}/duplicates/remove')
def duplicates_remove(pid:str,did:str,body:dict=Body(...)):
    ds,df=active(pid,did)
    if int(body.get('version',0))!=ds['current_version']:
        raise ConflictError('Данные изменились, повторите поиск дубликатов')
    mode=body.get('mode','exact');cols=body.get('columns') or list(df.columns)
    if mode=='fuzzy':
        candidates=fuzzy_duplicates(df,body.get('name_column'),body.get('exact_columns',[]),float(body.get('cutoff',85)))
    elif mode in ('exact','normalized'):
        if any(c not in df.columns for c in cols): raise ValueError('Неизвестные столбцы')
        candidates=group_duplicates(df,cols,normalized=(mode=='normalized'))
    else: raise ValueError('Неизвестный режим поиска')
    original={(int(x['Оставить строку']),int(x['Возможный дубликат'])) for x in safe(candidates)}
    if mode in ('exact', 'normalized') and 'remove_positions' in body:
        # A group of 3+ identical rows can be reduced while retaining ANY of
        # its members, not just the arbitrarily first observed row.
        proposed=body['remove_positions']
        if not isinstance(proposed, list) or not proposed or any(type(x) is not int for x in proposed):
            raise ValueError('Выберите номера удаляемых записей')
        remove=set(proposed)
        if len(remove)!=len(proposed) or any(i<1 or i>len(df) for i in remove):
            raise ValueError('Неверные или повторные номера удаляемых строк')
        clusters={}
        for root, duplicate in original:
            clusters.setdefault(root,{root}).add(duplicate)
        participants=set().union(*clusters.values()) if clusters else set()
        if not remove <= participants:
            raise ValueError('Нельзя удалять записи вне актуальных групп дубликатов')
        if any(group<=remove for group in clusters.values()):
            raise ValueError('Сохраните хотя бы одну запись в каждой группе совпадений')
        positions=sorted(i-1 for i in remove)
    else:
        allow=original | {(b,a) for a,b in original}
        pairs=[tuple(map(int,p)) for p in body.get('pairs',[])]
        if not pairs or len(set(pairs))!=len(pairs) or not set(pairs)<=allow:
            raise ValueError('Необходимо явно подтвердить актуальные пары-кандидаты')
        positions=removal_positions(pairs,len(df))
    new=df.drop(df.index[positions]).reset_index(drop=True)
    version=operations.apply(pid,did,new,f'Удаление {len(positions)} подтверждённых дубликатов',ds['current_version'])
    return {'version':version,'removed':len(positions)}


@app.post('/api/projects/{pid}/datasets/{did}/replacements/preview')
def preview_replacements(pid:str,did:str,body:dict=Body(...)):
    _,df=active(pid,did)
    out=replacement_preview(df,body.get('rules',[]))
    return {'total':out['total'],'rules':out['rules']}


@app.post('/api/projects/{pid}/datasets/{did}/replacements')
def apply_replacements(pid:str,did:str,body:dict=Body(...)):
    ds,df=active(pid,did)
    if int(body.get('version',0))!=ds['current_version']:
        raise ConflictError('Версия изменилась; проверьте замены заново')
    out=replacement_preview(df,body.get('rules',[]))
    if not out['total']:raise ValueError('Правила не изменяют значения')
    version=operations.apply(pid,did,out['frame'],'Массовые замены: '+str(out['total'])+' значений',ds['current_version'])
    return {'version':version,'total':out['total'],'rules':out['rules']}


@app.get('/api/projects/{pid}/datasets/{did}/values')
def quality_column_values(pid: str, did: str, column: str, q: str = '', limit: int = 40):
    _, df = active(pid, did)
    return {'column': column, 'values': suggest_values(df, column, q, limit)}


@app.post('/api/projects/{pid}/datasets/{did}/imputation/preview')
def quality_imputation_preview(pid: str, did: str, body: dict = Body(...)):
    ds, df = active(pid, did)
    result = imputation_preview(df, body, dataset_id=did, version=ds['current_version'])
    result.pop('_frame')
    return safe(result)


@app.post('/api/projects/{pid}/datasets/{did}/imputation/apply')
def quality_imputation_apply(pid: str, did: str, body: dict = Body(...)):
    ds, df = active(pid, did)
    if int(body.get('version', -1)) != ds['current_version']:
        raise ConflictError('Таблица изменилась после предпросмотра заполнения')
    result = imputation_preview(df, body, dataset_id=did, version=ds['current_version'])
    if result['token'] != body.get('token') or body.get('confirm') is not True:
        raise ConflictError('Настройки заполнения изменились. Повторите предпросмотр и подтвердите.')
    new_version = operations.apply(pid, did, result['_frame'],
        f'Заполнение {result["changed"]} пропусков в «{result["column"]}» ({result["method"]})',
        ds['current_version'])
    return {'version': new_version, 'changed': result['changed'], 'method': result['method']}


@app.post('/api/projects/{pid}/datasets/{did}/limits/preview')
def preview_limits(pid:str,did:str,body:dict=Body(...)):
    _,df=active(pid,did)
    out=limits_preview(df,body.get('bounds',{}))
    return {'total':out['total'],'bounds':out['bounds']}


@app.post('/api/projects/{pid}/datasets/{did}/limits')
def apply_limits(pid:str,did:str,body:dict=Body(...)):
    ds,df=active(pid,did)
    if int(body.get('version',0))!=ds['current_version']:
        raise ConflictError('Версия изменилась; проверьте лимиты заново')
    out=limits_preview(df,body.get('bounds',{}))
    if not out['total']:raise ValueError('Нет значений за границами')
    version=operations.apply(pid,did,out['frame'],'Контроль числовых границ: '+str(out['total'])+' значений',ds['current_version'])
    return {'version':version,'total':out['total'],'bounds':out['bounds']}


# Data Intelligence 2.3. All destructive-looking operations create new, immutable versions.
@app.get('/api/projects/{pid}/datasets/{did}/dictionary')
def get_data_dictionary(pid: str, did: str):
    return safe(dictionary.get(pid, did))


@app.get('/api/projects/{pid}/datasets/{did}/dictionary/history')
def get_data_dictionary_history(pid: str, did: str):
    return {'revisions': safe(dictionary.history(pid, did))}


@app.put('/api/projects/{pid}/datasets/{did}/dictionary')
def put_data_dictionary(pid: str, did: str, body: dict = Body(...)):
    return safe(dictionary.update(pid, did, body))


@app.post('/api/projects/{pid}/datasets/{did}/missing-rows/preview')
def missing_rows_preview(pid: str, did: str, body: dict = Body(...)):
    ds, df = active(pid, did)
    result = cleanup_preview(df, body, dataset_id=did, version=ds['current_version'])
    result['sample'] = [{**r, 'values': exact_records(df.iloc[[r['position']], :16])[0]}
                        for r in result['sample']]
    result.pop('_positions')
    return result


@app.post('/api/projects/{pid}/datasets/{did}/missing-rows/apply')
def missing_rows_apply(pid: str, did: str, body: dict = Body(...)):
    ds, df = active(pid, did)
    if body.get('version') != ds['current_version']:
        raise ConflictError('Таблица изменилась после предпросмотра; проверьте строки заново')
    result = cleanup_preview(df, body, dataset_id=did, version=ds['current_version'])
    if result['token'] != body.get('token'):
        raise ConflictError('Настройки или список строк изменились после предпросмотра')
    if body.get('confirm') is not True:
        raise ValueError('Подтвердите исключение строк')
    if result['removed'] == 0:
        raise ValueError('По выбранным правилам строки с пропусками не найдены')
    if result['remaining'] == 0 and body.get('allow_empty_result') is not True:
        raise ValueError('Операция уберёт все строки. Остановлено; нужна отдельная явная команда')
    new_frame = without_positions(df, result['_positions'])
    desc = (f'Исключение {result["removed"]} строк с пропусками: '
            f'{result["mode"]} по {", ".join(result["columns"][:8])}')
    version = operations.apply(pid, did, new_frame, desc, ds['current_version'])
    return {'version': version, 'removed': result['removed'], 'remaining': result['remaining'],
            'previous_version': ds['current_version']}


@app.post('/api/projects/{pid}/datasets/{did}/derived/preview')
def derived_column_preview(pid: str, did: str, body: dict = Body(...)):
    ds, df = active(pid, did)
    result = derived_preview(df, formula=body.get('formula'), target=body.get('target'),
                             dataset_id=did, version=ds['current_version'])
    result.pop('_values')
    return safe(result)


@app.post('/api/projects/{pid}/datasets/{did}/derived/apply')
def derived_column_apply(pid: str, did: str, body: dict = Body(...)):
    ds, df = active(pid, did)
    if body.get('version') != ds['current_version']:
        raise ConflictError('Исходная таблица изменилась; повторите проверку формулы')
    result = derived_preview(df, formula=body.get('formula'), target=body.get('target'),
                             dataset_id=did, version=ds['current_version'])
    if result['token'] != body.get('token'):
        raise ConflictError('Формула изменилась после предпросмотра')
    if body.get('confirm') is not True:
        raise ValueError('Подтвердите создание показателя')
    new_frame = df.reset_index(drop=True).copy(deep=True)
    new_frame[result['target']] = result['_values']
    version = operations.apply(pid, did, new_frame,
                                f'Производный показатель {result["target"]}: {result["formula"]}',
                                ds['current_version'])
    return {'version': version, 'created': result['target'], 'missing_result': result['missing_result'],
            'previous_version': ds['current_version']}


@app.get('/api/projects/{pid}/datasets/{did}/export.csv')
def export_csv(pid: str, did: str, version: int | None = None):
    df = storage.load_dataset(pid,did,version)
    return Response(df.to_csv(index=False).encode('utf-8-sig'), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition':'attachment; filename="statobr_export.csv"'})


@app.get('/api/projects/{pid}/datasets/{did}/groups')
def groups(pid: str, did: str):
    return {'groups': research.list_groups(pid,did)}


@app.post('/api/projects/{pid}/datasets/{did}/groups/preview')
def preview_group(pid: str, did: str, body: dict = Body(...)):
    ds, df = active(pid,did)
    selected = group_mask(df.reset_index(drop=True),body['spec'],len(df))
    return {'count':int(selected.sum()), 'total':len(df),'version':ds['current_version']}


@app.post('/api/projects/{pid}/datasets/{did}/groups')
def save_group(pid: str, did: str, body: dict = Body(...)):
    ds, df = active(pid,did)
    group_mask(df.reset_index(drop=True),body['spec'],len(df))
    gid = research.save_group(pid,did,body['spec'],int(body['version']))
    return {'id': gid}


@app.delete('/api/projects/{pid}/datasets/{did}/groups/{gid}')
def delete_group(pid: str,did: str,gid: str):
    research.delete_group(pid,did,gid)
    return {'ok':True}


def result_json(analysis: dict):
    r=analysis['result']
    return safe({'name':r.name,'n':r.n,'p':r.p,'statistic':r.statistic,'stat_name':r.stat_name,
                 'effect':r.effect,'effect_name':r.effect_name,'effect_label':r.effect_label,
                 'ci':r.ci,'why':r.why,'warnings':r.warnings,'method_text':r.method_text,
                 'table':r.table,'posthoc':r.posthoc})


@app.post('/api/projects/{pid}/datasets/{did}/analysis/preview')
def analysis_preview(pid: str,did: str,body: dict = Body(...)):
    ds,df=active(pid,did)
    check_analysis_identifiers(df,body['plan'],confirmed=body.get('confirm_identifier_analysis') is True)
    analysis=run_analysis_plan(df,body['plan'])
    return {'version':ds['current_version'],'plan':analysis['plan'],
            'columns':analysis['columns'],'n':analysis['n'],'result':result_json(analysis),
            'sample':safe(analysis['frame'].head(100))}


@app.post('/api/projects/{pid}/datasets/{did}/analysis/save')
def analysis_save(pid: str,did: str,body: dict = Body(...)):
    ds, df=active(pid,did)
    if int(body['version'])!=ds['current_version']:
        raise ConflictError('Данные изменились после расчёта; выполните его заново')
    check_analysis_identifiers(df,body['plan'],confirmed=body.get('confirm_identifier_analysis') is True)
    analysis=run_analysis_plan(df,body['plan'])
    r=analysis['result']
    title=str(body.get('title','Статистический анализ')).strip()[:160]
    report={'title':title,'text':r.method_text or f'{r.name}: p={r.p}',
            'subset':None,'analysis_spec':analysis['plan'],
            'result_summary':{'test':r.name,'n':r.n,'p':r.p,'effect':r.effect,'statistic':r.statistic},
            'fig':analysis['figure'],'table':r.table,'posthoc':r.posthoc}
    rid=research.add_report(pid,did,ds['current_version'],report)
    return {'id':rid,'title':title,'version':ds['current_version'],'result':result_json(analysis)}


def pathology_params(df: pd.DataFrame, body: dict):
    pathologies = body.get('pathologies', [])
    outcomes = body.get('outcomes', [])
    if not isinstance(pathologies, list) or not isinstance(outcomes, list):
        raise ValueError('Выберите списки признаков и показателей')
    if not (1 <= len(pathologies) <= 25 and 1 <= len(outcomes) <= 25):
        raise ValueError('Укажите от 1 до 25 патологий и числовых показателей')
    if len(pathologies) * len(outcomes) > 250:
        raise ValueError('Слишком много проверок одновременно (максимум 250)')
    if len(set(pathologies)) != len(pathologies) or len(set(outcomes)) != len(outcomes):
        raise ValueError('Переменные должны быть уникальными')
    if any(c not in df.columns for c in pathologies + outcomes):
        raise ValueError('Неизвестный столбец исследования')
    if any(not pd.api.types.is_numeric_dtype(df[c]) for c in outcomes):
        raise ValueError('Результаты должны быть числовыми показателями')
    if set(pathologies) & set(outcomes):
        raise ValueError('Признак патологии не должен быть одновременно результатом')
    try:
        min_group = int(body.get('min_group', 5))
    except (TypeError, ValueError):
        raise ValueError('Минимальный размер группы должен быть целым числом') from None
    if not (5 <= min_group <= 100):
        raise ValueError('Минимальный размер группы: от 5 до 100')
    check_analysis_identifiers(df, {'columns':outcomes}, confirmed=False)
    return pathologies, outcomes, min_group


def pathology_result(pid: str, did: str, body: dict):
    ds, df = active(pid,did)
    pathologies, outcomes, min_group = pathology_params(df, body)
    encoding = audit_encodings(df, pathologies)
    results = compare_levels(df, pathologies, outcomes, min_group=min_group)
    return ds, pathologies, outcomes, min_group, encoding, results


@app.post('/api/projects/{pid}/datasets/{did}/pathology/preview')
def pathology_preview(pid: str, did: str, body: dict = Body(...)):
    ds, pathologies, outcomes, min_group, encoding, results = pathology_result(pid,did,body)
    return {'version':ds['current_version'],'encoding':safe(encoding),'results':safe(results),
            'comparisons':len(results), 'min_group':min_group}


@app.post('/api/projects/{pid}/datasets/{did}/pathology/save')
def pathology_save(pid: str, did: str, body: dict = Body(...)):
    ds, pathologies, outcomes, min_group, encoding, results = pathology_result(pid,did,body)
    if int(body.get('version',0)) != ds['current_version']:
        raise ConflictError('Версия данных изменилась; повторите анализ патологий')
    title = str(body.get('title', 'Ассоциации патологических признаков'))[:160].strip()
    report={'title':title or 'Ассоциации патологических признаков',
            'text': 'Разведочный массовый анализ: критерий Уэлча, FDR-поправка Бенджамини–Хохберга. Ассоциации не являются причинными эффектами. Проверяйте кодировки, пропуски и зависимые наблюдения.',
            'subset': None,
            'analysis_spec': {'method':'pathology_levels','pathologies':pathologies,'outcomes':outcomes,'min_group':min_group},
            'result_summary': {'tests':len(results), 'pathologies':len(pathologies), 'outcomes':len(outcomes)},
            'fig':None,'table':results,'posthoc':None}
    rid=research.add_report(pid,did,ds['current_version'],report)
    return {'id':rid,'version':ds['current_version'],'title':title,'comparisons':len(results)}


@app.get('/api/projects/{pid}/datasets/{did}/reports')
def list_reports(pid: str,did: str):
    items=research.list_reports(pid,did,with_contents=True)
    return {'reports':[{'id':r['id'],'source_version':r['source_version'],'created_at':r['created_at'],
                       'stale':r['stale'],'title':r['title'],'text':r['text'],
                       'result_summary':safe(r.get('result_summary')),
                       'table':safe(r.get('table')),'posthoc':safe(r.get('posthoc'))} for r in items]}


@app.get('/api/projects/{pid}/datasets/{did}/reports/{rid}.html')
def report_html(pid: str,did: str,rid: str):
    items=research.list_reports(pid,did,with_contents=True)
    r=next((x for x in items if x['id']==rid),None)
    if r is None:
        raise KeyError('Отчёт не найден')
    parts=['<!doctype html><html lang="ru"><meta charset="utf-8"><title>Stat_obr Report</title>',
           '<style>body{font:16px/1.55 system-ui;max-width:1000px;margin:40px auto;padding:0 26px;color:#23333b}h1{color:#117c75}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:8px}</style>',
           f'<h1>{html.escape(r["title"])}</h1>', f'<p>{html.escape(r["text"])}</p>']
    if r['fig'] is not None:
        parts.append(r['fig'].to_html(full_html=False,include_plotlyjs=True))
    for col in ('table','posthoc'):
        if r[col] is not None:
            parts.append('<h2>'+('Результаты' if col=='table' else 'Попарные сравнения')+'</h2>')
            parts.append(r[col].to_html(index=False,escape=True))
    parts.append(f'<p>Версия данных: {r["source_version"]}. Статус: {"устарел" if r["stale"] else "актуален"}.</p></html>')
    return HTMLResponse(''.join(parts))


@app.get('/api/projects/{pid}/datasets/{did}/studies')
def list_studies(pid: str,did: str):
    return {'studies':studies.list(pid,did)}


@app.post('/api/projects/{pid}/datasets/{did}/studies')
def save_study(pid: str,did: str,body: dict = Body(...)):
    ident = studies.save(pid,did,int(body['version']),body['spec'],body.get('study_id'))
    return {'id':ident}


@app.get('/api/projects/{pid}/datasets/{did}/identities')
def get_identifiers(pid: str,did: str):
    return {'identity':identity.get(pid,did)}


@app.post('/api/projects/{pid}/datasets/{did}/identities/audit')
def preview_identifiers(pid: str,did: str,body: dict = Body(...)):
    _,df=active(pid,did)
    return safe(audit_identifiers(df,body['spec']))


@app.post('/api/projects/{pid}/datasets/{did}/identities')
def save_identifiers(pid: str,did: str,body: dict = Body(...)):
    return safe(identity.save(pid,did,body['spec'],int(body['version'])))


@app.get('/api/projects/{pid}/datasets/{did}/visits')
def get_visits(pid: str,did: str):
    _,df=active(pid,did)
    identity_rec=identity.get(pid,did)
    if not identity_rec or identity_rec['stale']:
        return {'visits':[], 'configured':False}
    return {'visits':available_visits(df,identity_rec['spec']), 'configured':True}


@app.post('/api/projects/{pid}/datasets/{did}/paired/preview')
def paired_preview(pid: str,did: str,body: dict = Body(...)):
    return safe(paired.preview(pid,did,body['plan']))


@app.post('/api/projects/{pid}/datasets/{did}/paired')
def paired_save(pid: str,did: str,body: dict = Body(...)):
    rid=paired.save(pid,did,int(body['version']),body['plan'])
    return {'id':rid}


@app.get('/api/projects/{pid}/datasets/{did}/paired')
def paired_list(pid: str,did: str):
    return {'runs':safe(paired.list(pid,did))}


@app.post('/api/projects/{pid}/datasets/{did}/repeated/preview')
def repeated_preview(pid: str,did: str,body: dict = Body(...)):
    return safe(repeated.preview(pid,did,body['plan']))


@app.post('/api/projects/{pid}/datasets/{did}/repeated')
def repeated_save(pid: str,did: str,body: dict = Body(...)):
    return {'id':repeated.save(pid,did,int(body['version']),body['plan'])}


@app.get('/api/projects/{pid}/datasets/{did}/repeated')
def repeated_list(pid: str,did: str):
    return {'runs':safe(repeated.list(pid,did))}


@app.post('/api/projects/{pid}/matching/candidates')
def matching_candidates(pid: str,body: dict = Body(...)):
    rows=matching.candidates(pid,body['left_id'],body['right_id'],int(body['left_version']),
                             int(body['right_version']),body['fields'],float(body.get('cutoff',75)),int(body.get('top_n',5)))
    return {'candidates':safe(rows),'count':len(rows)}


@app.post('/api/projects/{pid}/matching/preview')
def matching_preview(pid: str,body: dict = Body(...)):
    p=matching.preview(pid,body['left_id'],body['right_id'],int(body['left_version']),
                       int(body['right_version']),body['fields'],[tuple(x) for x in body.get('pairs',[])],
                       body.get('mode','columns'),body.get('resolution',{}),body.get('compare_map',{}))
    return safe(p)


@app.post('/api/projects/{pid}/matching/commit')
def matching_commit(pid: str,body: dict = Body(...)):
    return safe(matching.commit(pid,body['left_id'],body['right_id'],int(body['left_version']),
                                int(body['right_version']),body['fields'],[tuple(x) for x in body.get('pairs',[])],
                                mode=body.get('mode','columns'),cutoff=float(body.get('cutoff',75)),
                                top_n=int(body.get('top_n',5)), resolution=body.get('resolution',{}),
                                compare_map=body.get('compare_map',{})))


@app.get('/api/projects/{pid}/matching/runs')
def matching_runs(pid: str):
    return {'runs':safe(matching.list_runs(pid))}


@app.get('/api/doctor')
def doctor(deep: bool=False):
    return safe(WorkspaceDoctor(storage).check(deep=deep,scan_orphans=False))


@app.get('/api/backup.zip')
def backup():
    tmpdir=Path(tempfile.mkdtemp(prefix='statobr_backup_'))
    filename=tmpdir/'statobr_workspace_backup.zip'
    WorkspaceArchive(storage).create(filename)
    import shutil
    return FileResponse(filename,media_type='application/zip',filename='statobr_workspace_backup.zip',
                        background=BackgroundTask(lambda: shutil.rmtree(tmpdir,ignore_errors=True)))




# Workflow Studio 2.4 — explicit project-scoped, version-pinned DAG operations.
@app.get('/api/projects/{pid}/workflows')
def workflow_list(pid: str):
    return {'workflows': workflow_studio.list(pid)}

@app.post('/api/projects/{pid}/workflows/preview')
def workflow_preview(pid: str, body: dict = Body(...)):
    return safe(workflow_studio.preview(pid, body.get('spec')))

@app.post('/api/projects/{pid}/workflows', status_code=201)
def workflow_create(pid: str, body: dict = Body(...)):
    return safe(workflow_studio.save(pid, body.get('spec')))

@app.get('/api/projects/{pid}/workflows/{wid}')
def workflow_get(pid: str, wid: str):
    return safe(workflow_studio.get(pid,wid))

@app.put('/api/projects/{pid}/workflows/{wid}')
def workflow_update(pid: str, wid: str, body: dict = Body(...)):
    return safe(workflow_studio.save(pid,body.get('spec'),workflow_id=wid,
                                    expected_revision=body.get('expected_revision')))

@app.post('/api/projects/{pid}/workflows/{wid}/research-link')
def workflow_research_link(pid: str, wid: str, body: dict = Body(...)):
    return safe(workflow_studio.attach(pid,wid,body.get('program_id'),body.get('hypothesis_id')))

@app.get('/api/projects/{pid}/workflows/{wid}/history')
def workflow_history(pid: str,wid: str):
    return {'history': workflow_studio.history(pid,wid)}

@app.get('/api/projects/{pid}/workflows/{wid}/runs')
def workflow_runs(pid: str,wid: str):
    return {'runs': workflow_studio.runs(pid,wid)}

@app.post('/api/projects/{pid}/workflows/{wid}/runs', status_code=201)
def workflow_run(pid: str,wid: str,body: dict = Body(...)):
    return safe(workflow_studio.run(pid,wid,expected_revision=body.get('expected_revision')))

@app.post('/api/projects/{pid}/workflows/{wid}/publish', status_code=201)
def workflow_publish(pid: str,wid: str,body: dict = Body(...)):
    return safe(workflow_studio.publish(pid,wid,body.get('run_id'),body.get('node_id'),body.get('name')))

# Descriptive Statistics Studio 2.8 — read-only summaries, plots, exports.
@app.get('/api/projects/{pid}/datasets/{did}/descriptive/metadata')
def descriptive_metadata(pid: str, did: str):
    return safe(descriptive_studio.metadata(pid,did,dictionary.get(pid,did)))

def report_signature(result):
    data = json.dumps(safe(result), sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(data.encode()).hexdigest()


@app.post('/api/projects/{pid}/datasets/{did}/descriptive/preview')
def descriptive_preview(pid: str, did: str, body: dict = Body(...)):
    result = safe(descriptive_studio.preview(pid,did,body,dictionary.get(pid,did)))
    return {**result, "signature":report_signature(result)}

@app.post('/api/projects/{pid}/datasets/{did}/descriptive/export')
def descriptive_export(pid: str, did: str, body: dict = Body(...)):
    # Recalculate from the pinned source. Never accept client-supplied report numbers.
    result=descriptive_studio.preview(pid,did,body.get('spec',{}),dictionary.get(pid,did))
    ds=storage.get_dataset(pid,did)
    if body.get('signature') and body['signature'] != report_signature(result):
        raise HTTPException(409, detail='Данные или словарь изменились. Повторите расчёт перед экспортом.')
    return encoded_report(result,body.get('format','docx'),ds['name'])

@app.get('/api/projects/{pid}/datasets/{did}/descriptive/presets')
def descriptive_presets(pid: str, did: str):
    return {'presets':descriptive_studio.presets(pid,did)}

@app.post('/api/projects/{pid}/datasets/{did}/descriptive/presets',status_code=201)
def descriptive_save_preset(pid: str, did: str, body: dict = Body(...)):
    return safe(descriptive_studio.save_preset(pid,did,body,dictionary.get(pid,did)))

@app.delete('/api/projects/{pid}/datasets/{did}/descriptive/presets/{preset_id}')
def descriptive_delete_preset(pid: str, did: str, preset_id: str):
    descriptive_studio.delete_preset(pid,did,preset_id)
    return {'ok':True}

# Static SPA: same-origin API, no CORS or external scripts required.
if STATIC_ROOT.exists():
    app.mount('/assets', StaticFiles(directory=str(STATIC_ROOT)),name='frontend')
    @app.get('/', response_class=HTMLResponse)
    def frontend_index():
        return HTMLResponse(content=(STATIC_ROOT/'index.html').read_text(encoding='utf-8'),headers={'Cache-Control':'no-store'})


if __name__=='__main__':
    import uvicorn
    uvicorn.run('api.server:app', host='127.0.0.1',port=8765)
