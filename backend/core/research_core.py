"""Research Core 2.1: project-scoped protocols, hypotheses and provenance.

A research *plan* is not an executed analysis. Frozen manifests record the exact
protocol/revisions and supporting evidence; running statistical computations
remains the responsibility of the existing, separately tested analysis modules.
No real patient data is copied to research plan or manifest rows.
"""
from __future__ import annotations

import hashlib
import json
from uuid import uuid4

from core.project_storage import ProjectStorage, ConflictError, _uuid, _now
from core.research_manager import ResearchManager
from core.longitudinal_manager import LongitudinalManager
from core.repeated_visits_manager import RepeatedVisitsManager

DESIGNS = {'observational', 'experimental', 'longitudinal', 'cross_sectional', 'exploratory'}
HYPOTHESIS_STATES = {'planned', 'in_progress', 'review', 'completed'}
ARTIFACT_KINDS = {'dataset', 'group', 'report', 'paired', 'repeated'}
ROLES = {'source', 'cohort', 'primary_result', 'secondary_result', 'supporting'}


def _text(value, field: str, limit: int, required: bool = False) -> str:
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f'Поле «{field}»: требуется текст длиной до {limit} символов')
    return value.strip()


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _protocol(obj) -> dict:
    if not isinstance(obj, dict):
        raise ValueError('Протокол должен быть объектом')
    keys = {'population': 3000, 'inclusion': 4000, 'exclusion': 4000,
            'outcomes': 4000, 'methods': 5000, 'limitations': 4000, 'notes': 5000}
    if set(obj) - set(keys):
        raise ValueError('Неизвестные поля протокола')
    return {key: _text(obj.get(key, ''), key, limit) for key, limit in keys.items()}


def _hypothesis(obj) -> dict:
    if not isinstance(obj, dict):
        raise ValueError('Гипотеза должна быть объектом')
    if set(obj) - {'code', 'statement', 'primary_outcome', 'decision_rule', 'notes', 'state'}:
        raise ValueError('Неизвестные поля гипотезы')
    state = obj.get('state', 'planned')
    if state not in HYPOTHESIS_STATES:
        raise ValueError('Недопустимый этап гипотезы')
    return {
        'code': _text(obj.get('code', ''), 'код', 32, True),
        'statement': _text(obj.get('statement', ''), 'утверждение', 1800, True),
        'primary_outcome': _text(obj.get('primary_outcome', ''), 'первичная переменная', 200),
        'decision_rule': _text(obj.get('decision_rule', ''), 'правило интерпретации', 2500),
        'notes': _text(obj.get('notes', ''), 'заметки', 4000),
        'state': state,
    }


class ResearchCore:
    def __init__(self, storage: ProjectStorage):
        self.storage = storage
        # The research graph can reference results created through these managers.
        # Ensure their schemas exist even for a fresh program without API server startup.
        ResearchManager(storage)
        LongitudinalManager(storage)
        RepeatedVisitsManager(storage)
        with storage._conn() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS rc_programs (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL,
                    name TEXT NOT NULL, question TEXT NOT NULL, objective TEXT NOT NULL,
                    design TEXT NOT NULL, revision INTEGER NOT NULL,
                    protocol_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id)
                );
                CREATE INDEX IF NOT EXISTS ix_rc_programs_project ON rc_programs(project_id, created_at);
                CREATE TABLE IF NOT EXISTS rc_protocol_history (
                    program_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    details_json TEXT NOT NULL, saved_at TEXT NOT NULL,
                    PRIMARY KEY(program_id, revision),
                    FOREIGN KEY(program_id) REFERENCES rc_programs(id)
                );
                CREATE TABLE IF NOT EXISTS rc_hypotheses (
                    id TEXT PRIMARY KEY, program_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    spec_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    FOREIGN KEY(program_id) REFERENCES rc_programs(id)
                );
                CREATE TABLE IF NOT EXISTS rc_hypothesis_history (
                    hypothesis_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    spec_json TEXT NOT NULL, saved_at TEXT NOT NULL,
                    PRIMARY KEY(hypothesis_id, revision),
                    FOREIGN KEY(hypothesis_id) REFERENCES rc_hypotheses(id)
                );
                CREATE TABLE IF NOT EXISTS rc_evidence (
                    id TEXT PRIMARY KEY, program_id TEXT NOT NULL, hypothesis_id TEXT,
                    dataset_id TEXT NOT NULL, kind TEXT NOT NULL, ref_id TEXT NOT NULL,
                    source_version INTEGER NOT NULL, source_revision INTEGER,
                    role TEXT NOT NULL, label TEXT NOT NULL, created_at TEXT NOT NULL,
                    FOREIGN KEY(program_id) REFERENCES rc_programs(id),
                    FOREIGN KEY(hypothesis_id) REFERENCES rc_hypotheses(id),
                    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
                );
                CREATE INDEX IF NOT EXISTS ix_rc_evidence_program ON rc_evidence(program_id);
                CREATE TABLE IF NOT EXISTS rc_manifests (
                    id TEXT PRIMARY KEY, program_id TEXT NOT NULL, title TEXT NOT NULL,
                    graph_hash TEXT NOT NULL, manifest_json TEXT NOT NULL, created_at TEXT NOT NULL,
                    FOREIGN KEY(program_id) REFERENCES rc_programs(id)
                );
            ''')

    def _program_row(self, db, project_id: str, program_id: str):
        row = db.execute('SELECT * FROM rc_programs WHERE project_id=? AND id=?',
                         (_uuid(project_id), _uuid(program_id))).fetchone()
        if row is None:
            raise KeyError('Исследование не найдено в выбранном проекте')
        return row

    @staticmethod
    def _program(row):
        d = dict(row)
        d['protocol'] = json.loads(d.pop('protocol_json'))
        return d

    def list(self, project_id: str) -> list[dict]:
        self.storage.get_project(project_id)
        with self.storage._conn() as db:
            rows = db.execute('SELECT * FROM rc_programs WHERE project_id=? ORDER BY created_at DESC, id',
                              (_uuid(project_id),)).fetchall()
        return [self._program(r) for r in rows]

    def create(self, project_id: str, spec: dict) -> dict:
        self.storage.get_project(project_id)
        if not isinstance(spec, dict):
            raise ValueError('Исследование должно быть объектом')
        title = _text(spec.get('name', ''), 'название', 160, True)
        question = _text(spec.get('question', ''), 'научный вопрос', 3000, True)
        objective = _text(spec.get('objective', ''), 'цель', 3000)
        design = spec.get('design', 'observational')
        if design not in DESIGNS:
            raise ValueError('Недопустимый тип исследования')
        protocol = _protocol(spec.get('protocol', {}))
        pid, now = str(uuid4()), _now()
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT INTO rc_programs VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (pid, _uuid(project_id), title, question, objective, design, 1, _json(protocol), now, now))
            db.execute('INSERT INTO rc_protocol_history VALUES (?,?,?,?)',
                       (pid, 1, _json({'name': title, 'question': question, 'objective': objective,
                                      'design': design, 'protocol': protocol}), now))
        return self.get(project_id, pid)

    def update_protocol(self, project_id: str, program_id: str, expected_revision: int, spec: dict) -> dict:
        if not isinstance(spec, dict):
            raise ValueError('Исследование должно быть объектом')
        title = _text(spec.get('name', ''), 'название', 160, True)
        question = _text(spec.get('question', ''), 'научный вопрос', 3000, True)
        objective = _text(spec.get('objective', ''), 'цель', 3000)
        design = spec.get('design', 'observational')
        if design not in DESIGNS:
            raise ValueError('Недопустимый тип исследования')
        protocol = _protocol(spec.get('protocol', {}))
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._program_row(db, project_id, program_id)
            if type(expected_revision) is not int or row['revision'] != expected_revision:
                raise ConflictError('Протокол изменился. Обновите карточку перед сохранением')
            revision, now = expected_revision + 1, _now()
            db.execute('UPDATE rc_programs SET name=?,question=?,objective=?,design=?,revision=?,protocol_json=?,updated_at=? WHERE id=?',
                       (title, question, objective, design, revision, _json(protocol), now, row['id']))
            db.execute('INSERT INTO rc_protocol_history VALUES (?,?,?,?)',
                       (row['id'], revision, _json({'name': title, 'question': question, 'objective': objective,
                                                   'design': design, 'protocol': protocol}), now))
        return self.get(project_id, program_id)

    def add_hypothesis(self, project_id: str, program_id: str, spec: dict) -> dict:
        parsed = _hypothesis(spec)
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            self._program_row(db, project_id, program_id)
            rows = db.execute('SELECT spec_json FROM rc_hypotheses WHERE program_id=?', (_uuid(program_id),)).fetchall()
            if any(json.loads(r['spec_json'])['code'].casefold() == parsed['code'].casefold() for r in rows):
                raise ValueError('Код гипотезы уже используется в этом исследовании')
            hid, now = str(uuid4()), _now()
            db.execute('INSERT INTO rc_hypotheses VALUES (?,?,?,?,?,?)',
                       (hid, _uuid(program_id), 1, _json(parsed), now, now))
            db.execute('INSERT INTO rc_hypothesis_history VALUES (?,?,?,?)', (hid, 1, _json(parsed), now))
        return self.get_hypothesis(project_id, program_id, hid)

    def get_hypothesis(self, project_id: str, program_id: str, hypothesis_id: str) -> dict:
        with self.storage._conn() as db:
            self._program_row(db, project_id, program_id)
            row = db.execute('SELECT * FROM rc_hypotheses WHERE program_id=? AND id=?',
                             (_uuid(program_id), _uuid(hypothesis_id))).fetchone()
        if not row:
            raise KeyError('Гипотеза не принадлежит этому исследованию')
        return {**dict(row), 'spec': json.loads(row['spec_json'])}

    def update_hypothesis(self, project_id: str, program_id: str, hypothesis_id: str, expected_revision: int, spec: dict) -> dict:
        parsed = _hypothesis(spec)
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            self._program_row(db, project_id, program_id)
            row = db.execute('SELECT * FROM rc_hypotheses WHERE program_id=? AND id=?',
                             (_uuid(program_id), _uuid(hypothesis_id))).fetchone()
            if not row:
                raise KeyError('Гипотеза не принадлежит этому исследованию')
            if type(expected_revision) is not int or row['revision'] != expected_revision:
                raise ConflictError('Гипотеза изменена; обновите данные')
            others = db.execute('SELECT spec_json FROM rc_hypotheses WHERE program_id=? AND id<>?',
                                (_uuid(program_id), _uuid(hypothesis_id))).fetchall()
            if any(json.loads(other['spec_json'])['code'].casefold() == parsed['code'].casefold() for other in others):
                raise ValueError('Код гипотезы уже используется')
            revision, now = expected_revision + 1, _now()
            db.execute('UPDATE rc_hypotheses SET revision=?,spec_json=?,updated_at=? WHERE id=?',
                       (revision, _json(parsed), now, row['id']))
            db.execute('INSERT INTO rc_hypothesis_history VALUES (?,?,?,?)', (row['id'], revision, _json(parsed), now))
        return self.get_hypothesis(project_id, program_id, hypothesis_id)

    def _validate_artifact(self, db, project_id: str, spec: dict) -> tuple:
        if not isinstance(spec, dict):
            raise ValueError('Ссылка должна быть объектом')
        kind, role = spec.get('kind'), spec.get('role', 'supporting')
        if kind not in ARTIFACT_KINDS or role not in ROLES:
            raise ValueError('Неизвестный тип материала или его роль')
        dataset_id = _uuid(spec.get('dataset_id', ''))
        ref = _uuid(spec.get('ref_id', ''))
        row = db.execute('SELECT current_version FROM datasets WHERE project_id=? AND id=?',
                         (_uuid(project_id), dataset_id)).fetchone()
        if not row:
            raise KeyError('Набор данных из другого проекта или отсутствует')
        version = row['current_version']
        group_revision = None
        if kind == 'dataset':
            if ref != dataset_id:
                raise ValueError('Для источника данных ref_id должен совпадать с dataset_id')
        else:
            table, column = {'group': ('research_groups', 'group_id'),
                             'report': ('research_reports', 'id'),
                             'paired': ('longitudinal_runs', 'id'),
                             'repeated': ('repeated_visits_runs', 'id')}[kind]
            row = db.execute(f'SELECT source_version FROM {table} WHERE dataset_id=? AND {column}=?',
                             (dataset_id, ref)).fetchone()
            if row is None:
                raise KeyError('Материал не найден в выбранной таблице')
            version = row['source_version']
            if kind == 'group':
                r = db.execute('SELECT MAX(revision) AS r FROM research_group_revisions WHERE dataset_id=? AND group_id=?',
                               (dataset_id, ref)).fetchone()
                group_revision = r['r'] if r else None
        # Не разрешаем молча привязывать старый результат как актуальное доказательство.
        current = db.execute('SELECT current_version FROM datasets WHERE id=?', (dataset_id,)).fetchone()[0]
        if current != version:
            raise ConflictError('Выбранный материал относится к старой версии данных')
        return dataset_id, kind, ref, version, group_revision, role

    def add_evidence(self, project_id: str, program_id: str, spec: dict) -> dict:
        label = _text(spec.get('label', ''), 'описание', 250)
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            self._program_row(db, project_id, program_id)
            hypothesis_id = spec.get('hypothesis_id') or None
            if hypothesis_id is not None:
                hypothesis_id = _uuid(hypothesis_id)
                if not db.execute('SELECT 1 FROM rc_hypotheses WHERE program_id=? AND id=?',
                                  (_uuid(program_id), hypothesis_id)).fetchone():
                    raise KeyError('Гипотеза не принадлежит этому исследованию')
            did, kind, ref, version, group_revision, role = self._validate_artifact(db, project_id, spec)
            # Идентичная связь не должна случайно повторяться в графе.
            already = db.execute('SELECT id FROM rc_evidence WHERE program_id=? AND dataset_id=? AND kind=? AND ref_id=? '
                                 'AND role=? AND hypothesis_id IS ?',
                                 (_uuid(program_id), did, kind, ref, role, hypothesis_id)).fetchone()
            if already:
                raise ValueError('Такая связь уже существует')
            eid = str(uuid4())
            db.execute('INSERT INTO rc_evidence VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       (eid, _uuid(program_id), hypothesis_id, did, kind, ref, version, group_revision,
                        role, label, _now()))
        return self.get(project_id, program_id)

    def remove_evidence(self, project_id: str, program_id: str, evidence_id: str) -> None:
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            self._program_row(db, project_id, program_id)
            count = db.execute('DELETE FROM rc_evidence WHERE program_id=? AND id=?',
                               (_uuid(program_id), _uuid(evidence_id))).rowcount
            if count == 0:
                raise KeyError('Связь не найдена')

    @staticmethod
    def _edge_status(db, edge: dict) -> dict:
        row = db.execute('SELECT current_version FROM datasets WHERE id=?', (edge['dataset_id'],)).fetchone()
        if not row:
            return {'stale': True, 'reason': 'Исходная таблица удалена'}
        if row['current_version'] != edge['source_version']:
            return {'stale': True, 'reason': f'Таблица обновлена до v{row["current_version"]}'}
        kind = edge['kind']
        if kind == 'dataset':
            return {'stale': False, 'reason': ''}
        table, column = {'group': ('research_groups', 'group_id'),
                         'report': ('research_reports', 'id'),
                         'paired': ('longitudinal_runs', 'id'),
                         'repeated': ('repeated_visits_runs', 'id')}[kind]
        item = db.execute(f'SELECT source_version FROM {table} WHERE dataset_id=? AND {column}=?',
                          (edge['dataset_id'], edge['ref_id'])).fetchone()
        if item is None:
            return {'stale': True, 'reason': 'Материал удалён'}
        if item['source_version'] != edge['source_version']:
            return {'stale': True, 'reason': 'Изменилась версия материала'}
        if kind == 'group':
            rev = db.execute('SELECT MAX(revision) AS r FROM research_group_revisions WHERE dataset_id=? AND group_id=?',
                             (edge['dataset_id'], edge['ref_id'])).fetchone()
            if rev is None or rev['r'] != edge['source_revision']:
                return {'stale': True, 'reason': 'Изменилось определение группы'}
        return {'stale': False, 'reason': ''}

    @staticmethod
    def _statistical_plans(db, program_id):
        """Read-only integration with versioned statistical designs, if installed."""
        present=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sd_plans'").fetchone()
        if not present:
            return []
        rows=db.execute('SELECT id,revision,dataset_id,spec_json FROM sd_plans WHERE program_id=? ORDER BY created_at,id',
                        (program_id,)).fetchall()
        plans=[]
        for r in rows:
            spec=json.loads(r['spec_json'])
            latest=db.execute('SELECT current_version FROM datasets WHERE id=?',(r['dataset_id'],)).fetchone()
            stale=latest is None or latest['current_version']!=spec['dataset_version']
            plans.append({'id':r['id'],'revision':r['revision'],'dataset_id':r['dataset_id'],
                          'source_version':spec['dataset_version'],'title':spec['title'],
                          'hypothesis_id':spec.get('hypothesis_id'), 'method': 'Welch t' if spec['design']=='independent' else 'Парный t',
                          'stale':stale})
        return plans

    @staticmethod
    def _workflow_links(db, program_id):
        required={'wf_workflows','wf_research_links'}
        tables={r['name'] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not required <= tables:
            return []
        rows=db.execute('''SELECT w.id,w.revision,w.spec_json,l.workflow_revision,l.hypothesis_id
            FROM wf_research_links l JOIN wf_workflows w ON w.id=l.workflow_id
            WHERE l.program_id=? ORDER BY w.id''',(program_id,)).fetchall()
        results=[]
        for r in rows:
            spec=json.loads(r['spec_json'])
            sources=[]
            stale=r['revision']!=r['workflow_revision']
            for node in spec.get('nodes',[]):
                if node.get('kind')!='source':continue
                cfg=node.get('config',{})
                ds=db.execute('SELECT current_version FROM datasets WHERE id=?',(cfg.get('dataset_id'),)).fetchone()
                old=cfg.get('version')
                bad=ds is None or ds['current_version']!=old
                stale=stale or bad
                sources.append({'dataset_id':cfg.get('dataset_id'),'version':old,'stale':bad})
            results.append({'id':r['id'],'revision':r['revision'],
                            'linked_revision':r['workflow_revision'],'name':spec.get('name',''),
                            'hypothesis_id':r['hypothesis_id'], 'stale':bool(stale), 'sources':sources})
        return results

    def _graph_state(self, db, row):
        program = self._program(row)
        hrows = db.execute('SELECT * FROM rc_hypotheses WHERE program_id=? ORDER BY created_at,id',
                           (row['id'],)).fetchall()
        hypotheses = [{**dict(h), 'spec': json.loads(h['spec_json'])} for h in hrows]
        erows = db.execute('SELECT * FROM rc_evidence WHERE program_id=? ORDER BY created_at,id',
                           (row['id'],)).fetchall()
        evidence = [{**dict(r), **self._edge_status(db, dict(r))} for r in erows]
        # Fingerprint tracks the *definition* of the plan and its attached versions.
        # A changed dataset version is detected by edge status separately.
        fingerprint_payload = {
            'protocol_revision': program['revision'],
            'hypotheses': [(h['id'], h['revision']) for h in hypotheses],
            'evidence': [(e['id'], e['kind'], e['ref_id'], e['source_version'], e['source_revision'],
                          e['hypothesis_id'], e['role']) for e in evidence],
        }
        workflows=self._workflow_links(db,row['id'])
        if workflows:
            fingerprint_payload['workflows']=[(w['id'],w['revision'],w['linked_revision'],w['hypothesis_id'],[(x['dataset_id'],x['version']) for x in w['sources']]) for w in workflows]
        designs=self._statistical_plans(db,row['id'])
        if designs:
            fingerprint_payload['statistical_plans']=[(d['id'],d['revision'],d['dataset_id'],d['source_version'],
                                                        d['hypothesis_id']) for d in designs]
        fingerprint = hashlib.sha256(_json(fingerprint_payload).encode('utf-8')).hexdigest()
        return program, hypotheses, evidence, fingerprint

    def get(self, project_id: str, program_id: str) -> dict:
        with self.storage._conn() as db:
            row = self._program_row(db, project_id, program_id)
            program, hypotheses, evidence, fingerprint = self._graph_state(db, row)
            designs = self._statistical_plans(db,row['id'])
            workflows = self._workflow_links(db,row['id'])
            snaps = db.execute('SELECT id,title,graph_hash,created_at FROM rc_manifests WHERE program_id=? ORDER BY created_at DESC,id DESC',
                               (row['id'],)).fetchall()
        return {'program': program, 'hypotheses': hypotheses, 'evidence': evidence,
                'graph_hash': fingerprint,
                'stale_evidence': sum(e['stale'] for e in evidence),
                'design_plans': designs, 'workflows':workflows,
                'stale_workflows':sum(w['stale'] for w in workflows),
                'manifests': [{**dict(s), 'stale': s['graph_hash'] != fingerprint or any(e['stale'] for e in evidence) or any(d['stale'] for d in designs) or any(w['stale'] for w in workflows)} for s in snaps]}

    def freeze(self, project_id: str, program_id: str, title: str) -> dict:
        title = _text(title, 'название снимка', 160, True)
        with self.storage._conn() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._program_row(db, project_id, program_id)
            program, hypotheses, evidence, fingerprint = self._graph_state(db, row)
            designs=self._statistical_plans(db,row['id'])
            workflows=self._workflow_links(db,row['id'])
            if any(e['stale'] for e in evidence) or any(d['stale'] for d in designs) or any(w['stale'] for w in workflows):
                raise ConflictError('Нельзя зафиксировать план с устаревшими материалами или статистическими моделями')
            manifest = {'format': 1, 'program': program, 'hypotheses': hypotheses,
                        'evidence': evidence, 'statistical_plans': designs,'workflows':workflows, 'graph_hash': fingerprint,
                        'disclaimer': 'Паспорт плана; не является запуском статистического анализа'}
            mid, now = str(uuid4()), _now()
            db.execute('INSERT INTO rc_manifests VALUES (?,?,?,?,?,?)',
                       (mid, row['id'], title, fingerprint, _json(manifest), now))
        return {'id': mid, 'title': title, 'created_at': now, 'graph_hash': fingerprint, 'stale': False}

    def get_manifest(self, project_id: str, program_id: str, manifest_id: str) -> dict:
        with self.storage._conn() as db:
            row = self._program_row(db, project_id, program_id)
            snap = db.execute('SELECT * FROM rc_manifests WHERE program_id=? AND id=?',
                              (row['id'], _uuid(manifest_id))).fetchone()
            if not snap:
                raise KeyError('Снимок плана не найден')
            _, _, evidence, fingerprint = self._graph_state(db, row)
            designs=self._statistical_plans(db,row['id'])
            workflows=self._workflow_links(db,row['id'])
        return {'id': snap['id'], 'title': snap['title'], 'created_at': snap['created_at'],
                'stale': fingerprint != snap['graph_hash'] or any(e['stale'] for e in evidence) or any(d['stale'] for d in designs) or any(w['stale'] for w in workflows),
                'manifest': json.loads(snap['manifest_json'])}

    def protocol_history(self, project_id: str, program_id: str) -> list[dict]:
        with self.storage._conn() as db:
            self._program_row(db, project_id, program_id)
            rows = db.execute('SELECT * FROM rc_protocol_history WHERE program_id=? ORDER BY revision DESC',
                              (_uuid(program_id),)).fetchall()
        return [{**dict(r), 'details': json.loads(r['details_json'])} for r in rows]
