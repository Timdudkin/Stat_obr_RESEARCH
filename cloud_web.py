"""Invite-only server alpha. Research API never exposed without a workspace binding."""
from __future__ import annotations
import asyncio
from collections import OrderedDict, deque
from contextlib import contextmanager
import hashlib
import hmac
import html
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
import json

from fastapi import FastAPI, Form, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool
from starlette.staticfiles import StaticFiles

COOKIE = '__Host-statobr_session'
TTL = 7 * 86400
MAX_BODY = 8 * 1024 * 1024
ROOT = Path(__file__).resolve().parent
CORE_VERSION = json.loads((ROOT / 'version.json').read_text())['version']


def password_hash(password, salt):
    return hashlib.scrypt(password.encode('utf-8'), salt=salt, n=16384, r=8, p=1, dklen=32)


def esc(value):
    return html.escape(str(value), quote=True)


def page(title, body):
    return HTMLResponse(f'''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} — Stat_obr</title><style>
    *{{box-sizing:border-box}}body{{margin:0;background:#eef4f4;color:#18323b;font:16px system-ui,sans-serif}}header{{background:#12343c;color:#fff;padding:22px max(24px,calc((100% - 960px)/2));letter-spacing:.04em;font-weight:700}}main{{max-width:960px;margin:42px auto;padding:0 22px}}h1{{font-size:clamp(27px,4vw,42px);line-height:1.1;margin:12px 0}}p{{line-height:1.6}}.eyebrow{{color:#16796d;font-size:12px;letter-spacing:.14em;font-weight:700}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px}}.card{{background:white;border:1px solid #d5e3e5;border-radius:15px;padding:24px;box-shadow:0 5px 24px #173f4010}}label{{display:block;margin:12px 0;color:#35535b;font-size:14px}}input{{display:block;width:100%;padding:12px;margin-top:6px;border:1px solid #a9c2c4;border-radius:8px;font:inherit}}button,.button{{background:#16796d;color:white;border:0;border-radius:8px;padding:12px 18px;font:600 15px system-ui;display:inline-block;text-decoration:none;cursor:pointer}}.secondary{{background:#e0eeee;color:#174640}}.notice{{border-left:4px solid #be8b37;background:#fff9ee;padding:12px 16px;border-radius:4px;font-size:14px}}small{{color:#536c72}}code{{overflow-wrap:anywhere}}footer{{font-size:13px;color:#567079;margin-top:24px}}.row{{display:flex;gap:12px;align-items:center;flex-wrap:wrap}}
    </style><header>STAT_OBR / RESEARCH LAB</header><main>{body}<footer>Server alpha · закрытое тестирование · только синтетические данные</footer></main></html>''')


class Accounts:
    def __init__(self, root, limit=8):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = self.root / 'accounts.sqlite3'
        self.limit = limit
        self.lock = threading.Lock()
        self.attempts = deque()
        with self.conn() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, login TEXT UNIQUE NOT NULL,
                salt BLOB NOT NULL, digest BLOB NOT NULL, selected TEXT);
                CREATE TABLE IF NOT EXISTS sessions(digest TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users(id), expires INTEGER NOT NULL);''')

    @contextmanager
    def conn(self):
        db = sqlite3.connect(self.db, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            yield db
            db.commit()
        finally:
            db.close()

    def throttle(self):
        with self.lock:
            now = time.monotonic()
            while self.attempts and self.attempts[0] < now - 60:
                self.attempts.popleft()
            if len(self.attempts) >= 20:
                raise HTTPException(429, 'Слишком много попыток. Повторите позже.')
            self.attempts.append(now)

    def register(self, login, password):
        self.throttle()
        if not re.fullmatch(r'[a-z0-9_.-]{3,40}', login) or not 12 <= len(password) <= 128:
            raise HTTPException(400, 'Логин: 3–40 латинских букв, цифр или ._-; пароль: 12–128 символов.')
        salt = secrets.token_bytes(16)
        digest = password_hash(password, salt)
        uid = secrets.token_hex(16)
        try:
            with self.conn() as db:
                db.execute('BEGIN IMMEDIATE')
                if db.execute('SELECT count(*) FROM users').fetchone()[0] >= self.limit:
                    raise HTTPException(403, 'Лимит тестовых аккаунтов достигнут.')
                db.execute('INSERT INTO users VALUES (?,?,?,?,NULL)', (uid, login, salt, digest))
        except sqlite3.IntegrityError:
            raise HTTPException(409, 'Логин недоступен.') from None

    def login(self, login, password):
        self.throttle()
        if len(password) > 128 or len(login) > 40:
            raise HTTPException(401, 'Неверный логин или пароль.')
        with self.conn() as db:
            row = db.execute('SELECT * FROM users WHERE login=?', (login,)).fetchone()
        actual = password_hash(password, row['salt'] if row else b'\0'*16)
        if not hmac.compare_digest(actual, row['digest'] if row else b'\0'*32) or not row:
            raise HTTPException(401, 'Неверный логин или пароль.')
        token = secrets.token_urlsafe(32)
        with self.conn() as db:
            db.execute('DELETE FROM sessions WHERE expires<=?', (int(time.time()),))
            db.execute('INSERT INTO sessions VALUES (?,?,?)', (self.token_digest(token), row['id'], int(time.time())+TTL))
        return token

    @staticmethod
    def token_digest(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def user(self, token):
        if not token or len(token) > 128:
            return None
        with self.conn() as db:
            row = db.execute('SELECT u.id,u.login,u.selected FROM users u JOIN sessions s ON s.uid=u.id WHERE s.digest=? AND s.expires>?', (self.token_digest(token), int(time.time()))).fetchone()
        return dict(row) if row else None

    def logout(self, token):
        if token:
            with self.conn() as db:
                db.execute('DELETE FROM sessions WHERE digest=?', (self.token_digest(token),))

    def select(self, uid, version):
        with self.conn() as db:
            db.execute('UPDATE users SET selected=? WHERE id=?', (version, uid))


class WorkspaceCache:
    def __init__(self, root, factory):
        self.root, self.factory = root, factory
        self.lock = threading.Lock()
        self.cache = OrderedDict()

    def get(self, uid, version):
        # Both identifiers are generated server-side, never user paths.
        if not re.fullmatch(r'[0-9a-f]{32}', uid) or not re.fullmatch(r'[0-9a-f]{40}', version):
            raise RuntimeError('Invalid workspace identifier')
        key = (uid, version)
        with self.lock:
            if key not in self.cache:
                self.cache[key] = self.factory(self.root / 'workspaces' / uid / version)
            self.cache.move_to_end(key)
            while len(self.cache) > 8:
                self.cache.popitem(last=False)
            return self.cache[key]


def create_app(root, host, build, invite, research):
    if not (re.fullmatch(r'[a-zA-Z0-9.-]+', host) or re.fullmatch(r'127\.0\.0\.1:[0-9]{1,5}',host)) or not re.fullmatch(r'[0-9a-f]{40}', build):
        raise RuntimeError('Configure valid cloud host and exact Git commit SHA')
    if not isinstance(invite, str) or len(invite) < 24:
        raise RuntimeError('STOBR_INVITE_CODE requires at least 24 characters')
    origin = 'https://' + host
    accounts = Accounts(root)
    workspaces = WorkspaceCache(Path(root), research.create_workspace)
    api_slots = asyncio.Semaphore(1)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    static = ROOT / 'frontend' / 'dist'
    if not all((static / name).is_file() for name in ('index.html','app.js','style.css')):
        raise RuntimeError('Missing frontend assets')
    app.mount('/assets', StaticFiles(directory=static), name='assets')

    def get_user(request):
        return accounts.user(request.cookies.get(COOKIE))

    def page_binding(request):
        return hashlib.sha256(('statobr-page-v1:'+build+':'+(request.cookies.get(COOKIE) or '')).encode()).hexdigest()

    def valid_binding(request):
        provided = request.headers.get('x-statobr-page')
        path = request.url.path
        # Navigation/download links cannot send a custom header. This identifier
        # is not a session credential and is valid only with its HttpOnly cookie.
        if not provided and request.method == 'GET' and (path == '/api/backup.zip' or
                (path.startswith('/api/projects/') and path.endswith(('/export.csv','.html')))):
            provided = request.query_params.get('page_binding')
        return bool(provided and len(provided)==64 and hmac.compare_digest(provided.encode(),page_binding(request).encode()))

    def active_user(request):
        user = get_user(request)
        if not user:
            raise HTTPException(401, 'Войдите в аккаунт.')
        if user['selected'] != build:
            raise HTTPException(409, 'Выберите доступную версию на главной странице.')
        if not valid_binding(request):
            raise HTTPException(409, 'Сессия страницы изменилась. Откройте личный кабинет заново.')
        return user

    @app.get('/health')
    def health():
        return {'ok': True, 'mode': 'server-alpha', 'core_version': CORE_VERSION, 'build': build[:12]}

    @app.get('/')
    def portal(request: Request):
        user = get_user(request)
        notice = '<div class="notice">Закрытая альфа. Не загружайте персональные, медицинские и другие конфиденциальные сведения. Делайте резервные копии.</div>'
        if not user:
            return page('Вход', '<div class="eyebrow">ONLINE / PRIVATE ALPHA</div><h1>Ваше исследовательское пространство</h1><p>Работа со статистикой через браузер; вычисления выполняются на сервере. Рабочая версия выбирается вами.</p>'+notice+'''<div class="grid" style="margin-top:22px"><section class="card"><h2>Войти</h2><form method="post" action="/auth/login"><label>Логин<input name="login" required maxlength="40" autocomplete="username"></label><label>Пароль<input name="password" type="password" required maxlength="128" autocomplete="current-password"></label><button>Войти</button></form></section><section class="card"><h2>Создать аккаунт</h2><form method="post" action="/auth/register"><label>Логин<input name="login" required maxlength="40" autocomplete="username"></label><label>Пароль (от 12 символов)<input name="password" type="password" required minlength="12" maxlength="128" autocomplete="new-password"></label><label>Код приглашения<input name="invite_code" type="password" required maxlength="256" autocomplete="off"></label><button>Зарегистрироваться</button></form></section></div>''')
        selected = user['selected'] == build
        previous = user['selected']
        warning = ('<p class="notice">Ваша предыдущая сборка '+esc(previous[:12])+' сейчас не запущена. Данные сохранены отдельно. Переключение создаёт новое рабочее пространство; перенос исследований пока не реализован.</p>') if previous and not selected else ''
        state = 'Выбрана вами' if selected else 'Доступна для выбора'
        action = '<a class="button" href="/workspace">Открыть Research Lab</a>' if selected else f'<form method="post" action="/versions/select"><input type="hidden" name="build_id" value="{build}"><button>Выбрать эту сборку</button></form>'
        return page('Версии', f'<div class="eyebrow">ЛИЧНЫЙ КАБИНЕТ</div><h1>Здравствуйте, {esc(user["login"])}</h1><p>Вы выбираете сборку самостоятельно. Обновление не переключает вашу версию автоматически.</p>{notice}{warning}<section class="card" style="margin-top:22px"><small>Доступная сборка · {state}</small><h2>Server alpha · ядро {esc(CORE_VERSION)}</h2><p>Идентификатор: <code>{build}</code></p><p>Исследования изолированы по аккаунту и сборке.</p><div class="row">{action}<form method="post" action="/auth/logout"><button class="secondary">Выйти</button></form></div></section><p><small>На данном сервере сейчас развёрнута одна сборка. Старые сборки не имитируются: для их открытия нужны отдельные развёртывания.</small></p>')

    @app.post('/auth/register')
    def register(login: str=Form(...), password: str=Form(...), invite_code: str=Form(...)):
        if not hmac.compare_digest(invite_code.encode(), invite.encode()):
            accounts.throttle()
            raise HTTPException(403, 'Неверный код приглашения.')
        accounts.register(login.strip().lower(), password)
        return page('Аккаунт создан', '<h1>Аккаунт создан</h1><p>Войдите с выбранным логином и паролем.</p><a class="button" href="/">Перейти ко входу</a>')

    @app.post('/auth/login')
    def login(request: Request, login: str=Form(...), password: str=Form(...)):
        token = accounts.login(login.strip().lower(), password)
        accounts.logout(request.cookies.get(COOKIE))
        response = RedirectResponse('/', 303)
        response.set_cookie(COOKIE, token, max_age=TTL, secure=True, httponly=True, samesite='strict', path='/')
        return response

    @app.post('/auth/logout')
    def logout(request: Request):
        accounts.logout(request.cookies.get(COOKIE))
        response = RedirectResponse('/', 303)
        response.delete_cookie(COOKIE, path='/', secure=True, httponly=True, samesite='strict')
        return response

    @app.post('/versions/select')
    def select(request: Request, build_id: str=Form(...)):
        user = get_user(request)
        if not user:
            raise HTTPException(401, 'Войдите в аккаунт.')
        if build_id != build:
            raise HTTPException(404, 'Сборка не развёрнута.')
        accounts.select(user['id'], build)
        return RedirectResponse('/workspace', 303)

    @app.get('/workspace')
    def workspace(request: Request):
        user = get_user(request)
        if not user or user['selected'] != build:
            return RedirectResponse('/', 303)
        index = (static/'index.html').read_text(encoding='utf-8')
        nav = '<a href="/" style="position:fixed;bottom:16px;right:18px;z-index:9999;padding:10px 16px;background:#12343c;color:#fff;border-radius:10px;text-decoration:none;box-shadow:0 3px 12px #0003">Личный кабинет / версии</a>'
        return HTMLResponse(index.replace('</head>', '<meta name="statobr-cloud-binding" content="'+page_binding(request)+'"/></head>').replace('</body>', nav+'</body>'))

    @app.get('/api/updates/status')
    def update_status(request: Request):
        active_user(request)
        return {'version':CORE_VERSION, 'tag':'v'+CORE_VERSION, 'branch':'server-alpha', 'enabled':False, 'channels_enabled':False, 'progress_enabled':False, 'receipts':[], 'status':{'message':'Серверная сборка. Выбор версии — в личном кабинете.'}}

    @app.get('/api/updates/check')
    def update_check(request: Request):
        active_user(request)
        return {'latest':CORE_VERSION, 'available':False, 'notes':'Выбор серверной сборки — в личном кабинете.'}

    class Guard:
        def __init__(self, app): self.app = app
        async def __call__(self, scope, receive, send):
            if scope['type'] != 'http':
                return await self.app(scope, receive, send)
            request = Request(scope)
            path = scope['path']
            async def reject(code, detail):
                return await JSONResponse({'detail':detail}, status_code=code)(scope, receive, secured)
            async def secured(message):
                if message['type'] == 'http.response.start':
                    headers = [(k,v) for k,v in message.get('headers',[]) if k.lower() not in (b'cache-control',b'content-security-policy',b'referrer-policy',b'x-content-type-options',b'x-frame-options')]
                    csp = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
                    # Existing Plotly HTML reports contain inline JS: isolate origin/cookies with sandbox.
                    if path.startswith('/api/projects/') and path.endswith('.html'):
                        csp = "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; connect-src 'none'; frame-ancestors 'none'"
                    # HTML form navigation must keep its same-origin Origin header;
                    # exports and all other responses retain no-referrer.
                    policy = b'same-origin' if path in ('/', '/workspace', '/auth/register', '/auth/login', '/auth/logout', '/versions/select') else b'no-referrer'
                    headers.extend([(b'cache-control',b'no-store'),(b'content-security-policy',csp.encode()),(b'x-content-type-options',b'nosniff'),(b'referrer-policy',policy),(b'x-frame-options',b'DENY')])
                    message = {**message,'headers':headers}
                await send(message)
            # Railway health checks use healthcheck.railway.app; expose only readiness there.
            if path == '/health' and request.method == 'GET':
                return await self.app(scope, receive, secured)
            if request.headers.get('host') != host:
                return await reject(400,'Недопустимый Host.')
            if request.method not in ('GET','HEAD','OPTIONS'):
                if request.headers.get('origin') != origin or request.headers.get('sec-fetch-site') == 'cross-site':
                    return await reject(403,'Межсайтовый запрос заблокирован.')
                if request.headers.get('transfer-encoding'):
                    return await reject(411,'Потоковые тела запросов не поддерживаются в альфа-режиме.')
                lengths = request.headers.getlist('content-length')
                if not lengths and request.method == 'DELETE': lengths=['0']
                if len(lengths)!=1 or not lengths[0].isdigit():
                    return await reject(411,'Требуется размер запроса.')
                if int(lengths[0])>MAX_BODY or (path.startswith('/auth/') and int(lengths[0])>8192):
                    return await reject(413,'Запрос слишком велик для альфа-сервера.')
            # Restrict forwarding to the reviewed research routes. No desktop updater,
            # global diagnostics, OpenAPI, shutdown, or path-based workspace selection.
            forwarded = path == '/api/projects' or path.startswith('/api/projects/') or path in ('/api/import/preview','/api/backup.zip')
            if not forwarded:
                if path.startswith('/api/') and path not in ('/api/updates/status','/api/updates/check'):
                    return await reject(404,'Маршрут недоступен в облачном режиме.')
                return await self.app(scope, receive, secured)
            user = await run_in_threadpool(get_user,request)
            if not user:
                return await reject(401,'Войдите в аккаунт.')
            if user['selected'] != build:
                return await reject(409,'Выберите сборку в личном кабинете.')
            if not valid_binding(request):
                return await reject(409,'Сессия страницы изменилась. Откройте личный кабинет заново.')
            async with api_slots:
                bundle = await run_in_threadpool(workspaces.get,user['id'],build)
                token = research.workspace_context.set(bundle)
                try:
                    await research.app(scope,receive,secured)
                finally:
                    research.workspace_context.reset(token)
    return Guard(app)


def production_app():
    # Configuration must be explicit; no silent fallback to an ephemeral volume.
    root = Path('/data')
    if os.environ.get('RAILWAY_VOLUME_MOUNT_PATH') != '/data' or not any(line.split()[4] == '/data' for line in Path('/proc/self/mountinfo').read_text().splitlines()):
        raise RuntimeError('Attach a persistent Railway volume at /data before enabling alpha')
    host = os.environ['RAILWAY_PUBLIC_DOMAIN']
    if not re.fullmatch(r'[a-zA-Z0-9.-]+',host):
        raise RuntimeError('RAILWAY_PUBLIC_DOMAIN must be a hostname without a port')
    os.environ['STOBR_CLOUD_MODE']='1'
    os.environ['STOBR_CLOUD_HOST']=host
    from api import server
    return create_app(root, host, os.environ['RAILWAY_GIT_COMMIT_SHA'], os.environ['STOBR_INVITE_CODE'], server)
