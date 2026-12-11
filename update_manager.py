"""Local release updater. No project data is included in release packages."""
from __future__ import annotations
import argparse
import contextlib
import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.request
import uuid
import zipfile

ROOT = Path(__file__).resolve().parent
WORKSPACE_GUARD = 2
WORKSPACE_MARKER = '.statobr-workspace-format.json'
PROGRESS_PORT = 8766
_progress = None
ARCHIVE = 'Stat_obr_Research_Lab.zip'
CHECKSUM = ARCHIVE + '.sha256'
DELTA = 'Stat_obr_delta.zip'
DELTA_CHECKSUM = DELTA + '.sha256'
PREVIEW_TAG = re.compile(r'preview-[0-9a-f]{12}-[0-9a-f]{40}')
BRANCH = re.compile(r'(?:feature|fix|refactor|experiment|docs|preview)/[A-Za-z0-9][A-Za-z0-9._/-]{0,100}')
MAX_ARCHIVE = 100 * 1024**2
MAX_EXPANDED = 300 * 1024**2
ROOT_FILES = {'run.py','update_manager.py','version.json','run_windows.bat','run_linux_macos.sh',
              'update_windows.bat','update_linux_macos.sh','check_windows.bat','README.md','.gitignore'}
ROOT_DIRS = {'backend','frontend','docs','legacy_streamlit','scripts','.github'}
EXCLUDED = {'.git','.venv','.updates','projects','node_modules','__pycache__','.pytest_cache'}

def configure_console():
    """Use UTF-8 for text output, even when Windows redirects to a legacy code page."""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='backslashreplace')


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def write_json(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(value,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp): os.unlink(temp)

def version_key(value):
    m = re.fullmatch(r'v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-(alpha|beta|rc)\.(\d+))?', value)
    if not m: raise ValueError('Invalid release version')
    return (*map(int,m.group(1,2,3)), {'alpha':0,'beta':1,'rc':2,None:3}[m[4]], int(m[5] or 0))

def config(root=ROOT):
    data = read_json(root/'version.json')
    if not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+',data['repository']): raise ValueError('Invalid repository')
    version_key(data['version'])
    if type(data.get('workspace_epoch',1)) is not int or data.get('workspace_epoch',1) not in (1,2): raise ValueError('Unknown workspace compatibility epoch')
    return data

def request(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Stat_obr-Research-Lab-Updater/1','Accept':'application/vnd.github+json'}),timeout=30)

def release_info(root, release, preview=False):
    repo = config(root)['repository']
    tag = release['tag_name']
    if release.get('draft'): raise ValueError('Draft release')
    if preview:
        branch = str(release.get('name') or '').removeprefix('Preview: ')
        if not release.get('prerelease') or not PREVIEW_TAG.fullmatch(tag) or not BRANCH.fullmatch(branch): raise ValueError('Invalid preview release')
        if tag.split('-')[1] != hashlib.sha256(branch.encode()).hexdigest()[:12]: raise ValueError('Preview branch mismatch')
        v = None
    else:
        branch = 'main'; v = tag.removeprefix('v'); version_key(v)
        if release.get('prerelease') or not re.fullmatch(r'v\d+\.\d+\.\d+',tag): raise ValueError('Not a stable release')
    assets = {a['name']:a for a in release['assets']}; urls = {}; sizes = {}
    for name, limit in [(ARCHIVE,MAX_ARCHIVE),(CHECKSUM,4096),(DELTA,MAX_ARCHIVE),(DELTA_CHECKSUM,4096)]:
        if name not in assets and name in (DELTA,DELTA_CHECKSUM): continue
        asset=assets[name]; url=f'https://github.com/{repo}/releases/download/{tag}/{name}'
        if asset['browser_download_url'] != url or not 0 < asset['size'] <= limit: raise ValueError('Invalid release asset')
        urls[name]=url; sizes[name]=asset['size']
    return {'version':v,'tag':tag,'branch':branch,'preview':preview,'notes':str(release.get('body') or '')[:5000], 'urls':urls, 'sizes':sizes, 'published_at':release.get('published_at'),
            'url':f'https://github.com/{repo}/releases/tag/{tag}'}

def latest(root=ROOT):
    repo = config(root)['repository']
    with request(f'https://api.github.com/repos/{repo}/releases/latest') as response:
        return release_info(root,json.loads(response.read(2*1024**2)))

def preview_release(root,tag):
    if not PREVIEW_TAG.fullmatch(tag): raise ValueError('Invalid preview tag')
    with request(f'https://api.github.com/repos/{config(root)["repository"]}/releases/tags/{tag}') as response:
        return release_info(root,json.loads(response.read(2*1024**2)),True)

def channels(root):
    stable=latest(root); result=[stable]; found=set()
    # Only published, tested prereleases, newest per branch. No raw branch execution.
    repo=config(root)['repository']
    for page in range(1,4):
        with request(f'https://api.github.com/repos/{repo}/releases?per_page=100&page={page}') as response:
            releases=json.loads(response.read(16*1024**2))
        for rel in releases:
            if not PREVIEW_TAG.fullmatch(str(rel.get('tag_name',''))): continue
            try: item=release_info(root,rel,True)
            except (ValueError,KeyError,TypeError): continue
            if item['branch'] not in found:
                found.add(item['branch']); result.append(item)
        if len(releases)<100: break
    return result

def channel_config(slot):
    c=config(slot)
    return {'branch':c.get('branch','main'),'tag':c.get('release_tag','v'+c['version']), 'preview':bool(c.get('preview',False))}

def workspace_for(root, stable_data, slot):
    c=channel_config(slot)
    if not c['preview']: return stable_data
    if not BRANCH.fullmatch(c['branch']): raise ValueError('Invalid preview workspace')
    parent=state_dir(root)/'preview-workspaces'; path=parent/hashlib.sha256(c['branch'].encode()).hexdigest()[:24]
    if parent.is_symlink() or path.is_symlink() or path.resolve().parent!=parent.resolve(): raise ValueError('Unsafe preview workspace')
    return path

def download(url, path, limit):
    with request(url) as response, open(path,'wb') as out:
        total=0; started=time.monotonic(); last=0
        if _progress and path.name in (ARCHIVE,DELTA):
            _progress.download(path.name,0)
        while chunk:=response.read(1024*1024):
            total+=len(chunk)
            if total>limit: raise ValueError('Download too large')
            out.write(chunk)
            if _progress and path.name in (ARCHIVE,DELTA) and time.monotonic()-last>=.25:
                _progress.download(path.name,total,started); last=time.monotonic()
        if _progress and path.name in (ARCHIVE,DELTA): _progress.download(path.name,total,started)

def digest(path):
    with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else _digest(f)

def _digest(f):
    h=hashlib.sha256()
    while chunk:=f.read(1024*1024): h.update(chunk)
    return h.hexdigest()

def allowed_path(name):
    parts = PurePosixPath(name).parts
    if not parts or str(PurePosixPath(name)) != name or name.startswith('/') or '\\' in name or ':' in name or any(p in EXCLUDED or p in ('.','..') or p.endswith(('.', ' ')) for p in parts): return False
    if any(re.fullmatch(r'(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?', p, re.I) for p in parts): return False
    if any(p.lower().endswith(('.db','.sqlite','.sqlite3','.parquet','.pyc','.bak','.pem','.key')) or p.startswith('.env') for p in parts): return False
    return (len(parts)==1 and parts[0] in ROOT_FILES) or parts[0] in ROOT_DIRS

def unpack(archive,destination):
    seen=set(); expanded=0
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            name=info.filename.rstrip('/'); key=name.casefold()
            if info.orig_filename != info.filename or not allowed_path(name) or key in seen or stat.S_ISLNK(info.external_attr>>16): raise ValueError(f'Unsafe package entry: {name}')
            seen.add(key); expanded+=info.file_size
            if expanded>MAX_EXPANDED or len(seen)>10000: raise ValueError('Expanded package too large')
            path=destination.joinpath(*PurePosixPath(name).parts)
            if info.is_dir(): path.mkdir(parents=True,exist_ok=True); continue
            path.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as source, path.open('xb') as target: shutil.copyfileobj(source,target)
    for name in ['version.json','run.py','update_manager.py','backend/requirements.txt','backend/api/server.py','frontend/dist/app.js','frontend/dist/index.html']:
        if not (destination/name).is_file(): raise ValueError('Missing package file: '+name)

def checked_download(rel, name, checksum, directory):
    path=directory/name; side=directory/checksum
    download(rel['urls'][name],path,MAX_ARCHIVE); download(rel['urls'][checksum],side,4096)
    expected=side.read_text('ascii').split()[0]
    if not re.fullmatch(r'[a-fA-F0-9]{64}',expected) or digest(path)!=expected.lower(): raise ValueError('Checksum mismatch')
    return path

def apply_delta(archive, base, destination):
    """Rebuild complete tree with verified unchanged files; never patch live files."""
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        if len(infos)>10001 or len({i.filename.casefold() for i in infos})!=len(infos): raise ValueError('Invalid delta entries')
        manifest=z.getinfo('manifest.json')
        if manifest.file_size>4*1024**2: raise ValueError('Delta manifest too large')
        entries=json.loads(z.read(manifest))
        if not isinstance(entries,dict) or len(entries)>10000: raise ValueError('Invalid delta manifest')
        known={'manifest.json'}; total=0; seen=set()
        for name,meta in entries.items():
            if not allowed_path(name) or name.casefold() in seen or not isinstance(meta,dict): raise ValueError('Unsafe delta path')
            seen.add(name.casefold()); size=meta['size']; h=meta['sha256']; changed=meta['changed']
            if type(size) is not int or size<0 or not re.fullmatch(r'[a-f0-9]{64}',h) or type(changed) is not bool: raise ValueError('Invalid delta metadata')
            total+=size
            if total>MAX_EXPANDED: raise ValueError('Delta too large')
            out=destination.joinpath(*PurePosixPath(name).parts); out.parent.mkdir(parents=True,exist_ok=True)
            if changed:
                member='files/'+name; known.add(member); info=z.getinfo(member)
                if info.orig_filename!=info.filename or info.file_size!=size or stat.S_ISLNK(info.external_attr>>16): raise ValueError('Unsafe delta entry')
                with z.open(info) as source, out.open('xb') as target: shutil.copyfileobj(source,target)
            else:
                source=base.joinpath(*PurePosixPath(name).parts)
                if not source.is_file() or source.is_symlink() or any(x.is_symlink() for x in source.parents if x!=base and base in x.parents): raise ValueError('Delta base missing')
                if source.stat().st_size!=size or digest(source)!=h: raise ValueError('Delta base mismatch')
                shutil.copyfile(source,out)
            if out.stat().st_size!=size or digest(out)!=h: raise ValueError('Delta file mismatch')
        if {i.filename for i in infos}!=known: raise ValueError('Unexpected delta entry')
    for name in ['version.json','run.py','update_manager.py','backend/requirements.txt','backend/api/server.py','frontend/dist/app.js','frontend/dist/index.html']:
        if not (destination/name).is_file(): raise ValueError('Missing delta file: '+name)


def state_dir(root):
    d=root/'.updates'; d.mkdir(mode=0o700,exist_ok=True); return d

def active(root):
    p=state_dir(root)/'active.json'
    if not p.exists(): return root
    name=read_json(p)['active']
    if name=='root': return root
    if not re.fullmatch(r'slot-[0-9a-f]{32}',name): raise ValueError('Invalid active slot')
    slot=state_dir(root)/'versions'/name
    if not (slot/'version.json').is_file(): raise ValueError('Missing active slot')
    return slot

def slot_name(root,slot): return 'root' if root==slot else slot.name

def python_for(root,slot):
    if root==slot:
        executable=Path(sys.executable)
        return executable.with_name('python.exe') if os.name=='nt' and executable.name.lower()=='pythonw.exe' else executable
    return slot/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')

@contextlib.contextmanager
def exclusive(root):
    with (state_dir(root)/'lock').open('a+b') as f:
        try:
            if f.seek(0,2)==0: f.write(b'0'); f.flush()
            f.seek(0)
            if os.name=='nt':
                import msvcrt; msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl; fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e: raise RuntimeError('Another launcher is already running') from e
        yield

def _file_inventory(directory):
    result = {}
    for path in sorted(directory.rglob('*')):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError('Unsafe workspace entry; backup aborted')
        if path.is_file():
            result[path.relative_to(directory).as_posix()] = digest(path)
    return result


def backup_workspace(root,data):
    if data.is_symlink(): raise ValueError('Unsafe workspace location')
    data=data.resolve(); updates=state_dir(root).resolve()
    preview_parent=updates/'preview-workspaces'
    isolated = data.parent==preview_parent and bool(re.fullmatch(r'[0-9a-f]{24}',data.name))
    if data==root or data in root.parents or data==updates or (updates in data.parents and not isolated): raise ValueError('Unsafe workspace location')
    before=_file_inventory(data)
    backup=updates/'backups'/('workspace-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
    backup.mkdir(parents=True,mode=0o700)
    try:
        copy=backup/'projects'
        if data.exists(): shutil.copytree(data,copy)
        else: copy.mkdir()
        if before != _file_inventory(copy) or before != _file_inventory(data):
            raise RuntimeError('Workspace changed during backup or copy verification failed')
        db=copy/'workspace.sqlite3'
        if db.exists():
            # Check an independent copy; SQLite may create sidecars when reading WAL.
            with tempfile.TemporaryDirectory(dir=backup) as check:
                check=Path(check)
                for suffix in ('','-wal','-shm','-journal'):
                    p=copy/('workspace.sqlite3'+suffix)
                    if p.exists(): shutil.copyfile(p,check/p.name)
                with contextlib.closing(sqlite3.connect((check/db.name).as_uri()+'?mode=ro',uri=True)) as conn:
                    if conn.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
                        raise RuntimeError('Backup SQLite integrity check failed')
        write_json(backup/'manifest.json',{'format':1,'files':before})
    except Exception:
        shutil.rmtree(backup,ignore_errors=True)
        raise
    return backup


def required_workspace_epoch(data):
    """Conservative format detection, including pre-release writes without a marker."""
    data=Path(data)
    marker=data/WORKSPACE_MARKER
    required=1
    if marker.exists() or marker.is_symlink():
        if marker.is_symlink() or not marker.is_file(): raise ValueError('Invalid workspace format marker')
        value=read_json(marker)
        if type(value.get('epoch')) is not int or value['epoch'] not in (1,2):
            raise ValueError('Unknown workspace format; do not open with this version')
        required=value['epoch']
    db=data/'workspace.sqlite3'
    if db.is_symlink(): raise ValueError('Unsafe workspace database')
    if not db.exists(): return required
    # Read only. A malformed/unknown format is a blocker, not a legacy workspace.
    with contextlib.closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=10)) as conn:
        tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'versions' in tables:
            for (fmt,) in conn.execute('SELECT DISTINCT format FROM versions'):
                if fmt not in ('parquet','json-table','json-table-v2'): raise ValueError('Unknown snapshot format')
                if fmt=='json-table-v2': required=2
        if 'research_reports' in tables:
            for (fmt,) in conn.execute("SELECT DISTINCT json_extract(result_json, '$.format') FROM research_reports"):
                if fmt not in (1,2): raise ValueError('Unknown research report format')
                if fmt==2: required=2
    return required


def assert_workspace_compatible(slot,data):
    if required_workspace_epoch(data)>config(slot).get('workspace_epoch',1):
        raise ValueError('Несовместимый формат исследований. Откат заблокирован. Используйте отдельную копию резервной копии до перехода на 2.10.5.')


def prepare_workspace(root,slot,data):
    """Run only with server stopped, before starting a writer."""
    assert_workspace_compatible(slot,data)
    if config(slot).get('workspace_epoch',1)<2: return None
    marker=data/WORKSPACE_MARKER
    if marker.exists() and read_json(marker)['epoch']==2: return None
    backup=backup_workspace(root,data)
    write_json(marker,{'epoch':2,'backup':str(backup.resolve())})
    return backup


def ensure_slot_guard(slot):
    # Older supervisors remain outside application slots. A normal update
    # must not activate a new writer through a supervisor that cannot guard rollback.
    if (slot.parent.name=='versions' and slot.parent.parent.name=='.updates'
            and re.fullmatch(r'slot-[0-9a-f]{32}',slot.name)
            and os.environ.get('STOBR_WORKSPACE_GUARD')!=str(WORKSPACE_GUARD)):
        raise RuntimeError('Обновите загрузчик Stat_obr перед переходом на 2.10.5 (UPGRADE_LAUNCHER.bat).')

def child_flags():
    return {'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' and os.environ.get('STOBR_HIDDEN')=='1' else {}

def preflight(root,slot,backup):
    with tempfile.TemporaryDirectory(dir=state_dir(root)) as t:
        test_data=Path(t)/'projects'; shutil.copytree(backup/'projects',test_data)
        env=os.environ.copy(); env['STOBR_DATA_DIR']=str(test_data)
        env.pop('STOBR_UPDATE_REQUEST',None)
        env['STOBR_WORKSPACE_GUARD']=str(WORKSPACE_GUARD)
        assert_workspace_compatible(slot,test_data)
        subprocess.run([str(python_for(root,slot)), '-c',
            'import sys; sys.path.insert(0,"backend"); from api.server import app, health; assert health()["ok"]; assert app.version == '+repr(config(slot)['version'])],
            cwd=slot,env=env,check=True,timeout=120,**child_flags())

def status(root, phase, message, **extra):
    write_json(state_dir(root)/'status.json',{'phase':phase,'message':message,**extra})
    print(message,flush=True)


def status_snapshot(root):
    try: return read_json(root/'.updates'/'status.json')
    except (OSError,ValueError): return None


def receipts(root):
    try:
        result=read_json(root/'.updates'/'receipts.json')
        return result[-10:] if isinstance(result,list) else []
    except (OSError,ValueError): return []


def installation_info(root,slot,data):
    return {'install_root':str(root.resolve()),'active_path':str(slot.resolve()),
            'data_path':str(data.resolve()),'log_path':str(root.resolve()/'.updates'/'server.log')}


def program_files(root):
    result={}
    for directory, dirs, files in os.walk(root,followlinks=False):
        directory=Path(directory)
        dirs[:]=[d for d in dirs if d not in EXCLUDED and not (directory/d).is_symlink()
                 and (directory!=root or d in ROOT_DIRS)]
        for filename in files:
            p=directory/filename; name=p.relative_to(root).as_posix()
            if allowed_path(name) and not p.is_symlink() and p.is_file(): result[name]=(p.stat().st_size,digest(p))
    return result


def file_changes(old,new):
    a,b=program_files(old),program_files(new); items=[]; counts={'added':0,'modified':0,'removed':0,'unchanged':0}
    for name in sorted(a.keys()|b.keys()):
        kind='added' if name not in a else 'removed' if name not in b else 'unchanged' if a[name]==b[name] else 'modified'
        counts[kind]+=1
        if kind!='unchanged': items.append({'path':name,'kind':kind,'before_bytes':a.get(name,(0,''))[0],'after_bytes':b.get(name,(0,''))[0],'before_sha256':a.get(name,(0,''))[1] or None,'after_sha256':b.get(name,(0,''))[1] or None})
    return {'counts':counts,'files':items}


class UpdateProgress:
    def __init__(self,root,old,target):
        self.root=root; self.sizes={}; self.started=time.time()
        self.data={'id':uuid.uuid4().hex,'started_at':self.started,'from':channel_config(old),'target':target,
                   'stage':'resolve','events':[],'transfers':{},'source_path':str(old.resolve())}
    def emit(self,stage,message,phase='updating',**extra):
        self.data.update(extra,stage=stage)
        self.data['elapsed_seconds']=round(time.time()-self.started,1)
        self.data['updated_at']=time.time()
        self.data['events'].append({'stage':stage,'message':message,'at':time.time()})
        try: status(self.root,phase,message,**self.data)
        except OSError as exc: print('Не удалось записать статус операции: '+str(exc), file=sys.stderr, flush=True)
    def download(self,name,n,started=None):
        elapsed=max(.001,time.monotonic()-started) if started is not None else 0
        self.data['transfers'][name]={'received':n,'total':self.sizes.get(name),'bytes_per_second':round(n/elapsed) if elapsed else 0}
        self.data.update(stage='download',asset=name,elapsed_seconds=round(time.time()-self.started,1),updated_at=time.time())
        try: write_json(state_dir(self.root)/'status.json',{'phase':'updating','message':'Скачивание архива…',**self.data})
        except OSError: pass  # A transient telemetry failure must not cancel a valid download.
    def finish(self,phase,message,**extra):
        self.emit(phase,message,phase,**extra)
        try:
            write_json(state_dir(self.root)/'receipts.json',(receipts(self.root)+[{'phase':phase,'message':message,**self.data}])[-10:])
        except OSError: pass  # Receipt failure must not change the active version.


@contextlib.contextmanager
def progress_bridge(root,token,port=PROGRESS_PORT):
    """Read-only loopback status while the main API is restarting. No remote access."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            origin=self.headers.get('Origin'); allowed=('http://127.0.0.1:8765','http://localhost:8765')
            if self.headers.get('Host') not in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}') or (origin and origin not in allowed):
                self.send_error(403); return
            if not hmac.compare_digest(self.path, '/api/updates/progress?token='+token): self.send_error(403); return
            body=json.dumps({'bridge':True,'status':status_snapshot(root)},ensure_ascii=False).encode('utf-8')
            self.send_response(200); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store')
            if origin: self.send_header('Access-Control-Allow-Origin',origin); self.send_header('Vary','Origin')
            self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    try: server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    except OSError:
        yield None; return  # normal update remains available if the auxiliary port is busy
    thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.1},daemon=True); thread.start()
    try: yield server.server_port
    finally: server.shutdown(); server.server_close(); thread.join(timeout=2)


def install(root,data,target,tag=None):
    global _progress
    old=active(root); d=state_dir(root); slot=None; _progress=UpdateProgress(root,old,tag or target)
    progress=_progress
    try:
        progress.emit('resolve','Проверка релиза…')
        rel=preview_release(root,tag) if tag and PREVIEW_TAG.fullmatch(tag) else latest(root)
        progress.sizes=rel.get('sizes',{}); progress.emit('download','Подготовка скачивания…',notes=rel.get('notes',''),release_url=rel.get('url'),asset_sizes=progress.sizes)
        current=channel_config(old); switching=bool(tag)
        if switching:
            if rel['tag']!=tag or current['tag']==tag: raise ValueError('Release changed or already installed')
            if not rel['preview'] and (version_key(rel['version'])<version_key(config(root)['version']) or (not current['preview'] and version_key(rel['version'])<=version_key(config(old)['version']))): raise ValueError('Stable downgrade rejected')
        elif rel['version']!=target or current['preview'] or version_key(target)<=version_key(config(old)['version']): raise ValueError('Release changed or is not newer; check again')
        slot=d/'versions'/('slot-'+uuid.uuid4().hex); slot.mkdir(parents=True)
        with tempfile.TemporaryDirectory(dir=d) as t:
            t=Path(t); used_delta=False
            if DELTA in rel['urls'] and DELTA_CHECKSUM in rel['urls']:
                try:
                    delta=checked_download(rel,DELTA,DELTA_CHECKSUM,t); progress.emit('verify','Контрольная сумма пакета изменений подтверждена.')
                    progress.emit('extract','Восстановление неизменённых и новых файлов…'); apply_delta(delta,old,slot); used_delta=True
                except Exception as exc:
                    progress.emit('download','Пакет изменений неприменим. Скачивается полный архив.',fallback_reason=str(exc))
                    shutil.rmtree(slot); slot.mkdir()
            if not used_delta:
                package=checked_download(rel,ARCHIVE,CHECKSUM,t); progress.emit('verify','Контрольная сумма полного архива подтверждена.')
                progress.emit('extract','Распаковка новой сборки…'); unpack(package,slot)
        c=config(slot); incoming=channel_config(slot)
        if c['repository']!=config(root)['repository'] or c['update_protocol']!=1: raise ValueError('Incompatible package')
        if switching:
            if incoming['tag']!=tag or incoming['branch']!=rel['branch'] or incoming['preview']!=rel['preview']: raise ValueError('Channel mismatch')
            if not rel['preview'] and c['version']!=rel['version']: raise ValueError('Version mismatch')
        elif c['version']!=target or incoming['preview']: raise ValueError('Incompatible package')
        target=c['version']; target_data=workspace_for(root,data,slot)
        assert_workspace_compatible(slot,target_data)
        changes=file_changes(old,slot)
        progress.emit('backup','Резервное копирование исследований…',changes=changes,mode='delta' if used_delta else 'full',**installation_info(root,slot,target_data))
        backup=backup_workspace(root,target_data)
        progress.emit('dependencies','Установка зависимостей новой версии…',backup_path=str(backup.resolve()))
        subprocess.run([str(python_for(root,root)),'-m','venv',str(slot/'.venv')],check=True,timeout=300,**child_flags())
        subprocess.run([str(python_for(root,slot)),'-m','pip','install','-r',str(slot/'backend/requirements.txt')],check=True,timeout=1800,**child_flags())
        progress.emit('preflight','Проверка новой версии на копии исследований…')
        preflight(root,slot,backup)
        progress.emit('activate','Переключение активной сборки…')
        write_json(d/'active.json',{'active':slot.name,'previous':slot_name(root,old),'backup':str(backup),'delta':used_delta})
    except Exception as e:
        if slot and slot.exists(): shutil.rmtree(slot,ignore_errors=True)
        progress.finish('failed','Обновление не установлено. Старая версия сохранена. '+str(e),active_path=str(old.resolve()))
        return False
    finally: _progress=None
    progress.finish('success','Активирована версия '+target+'. Предварительная проверка пройдена; резервная копия: '+str(backup),installed=channel_config(slot))
    return True

def rollback(root,data):
    d=state_dir(root); p=d/'active.json'
    if not p.exists(): raise ValueError('No previous version')
    info=read_json(p); old=active(root); prev=info.get('previous','')
    if prev=='root': candidate=root
    elif re.fullmatch(r'slot-[0-9a-f]{32}',prev): candidate=d/'versions'/prev
    else: raise ValueError('No previous version')
    progress=UpdateProgress(root,old,channel_config(candidate)['tag'])
    try:
        target_data=workspace_for(root,data,candidate)
        assert_workspace_compatible(candidate,target_data)
        progress.emit('backup','Резервное копирование перед откатом…',changes=file_changes(old,candidate),mode='rollback',**installation_info(root,candidate,target_data))
        backup=backup_workspace(root,target_data)
        progress.emit('preflight','Проверка предыдущей сборки…',backup_path=str(backup.resolve()))
        preflight(root,candidate,backup)
        progress.emit('activate','Возврат к предыдущей сборке…')
        write_json(p,{'active':slot_name(root,candidate),'previous':slot_name(root,old),'backup':str(backup)})
    except Exception as exc:
        progress.finish('failed','Откат не выполнен. Активная сборка сохранена. '+str(exc),active_path=str(old.resolve()))
        raise
    progress.finish('success','Откат выполнен. Резервная копия: '+str(backup),installed=channel_config(candidate))

def supervise(root,data,action=None):
    with exclusive(root):
        if action:
            with socket.socket() as probe:
                probe.settimeout(1)
                if probe.connect_ex(('127.0.0.1',8765))==0: raise RuntimeError('Stop the running server before updating or rolling back')
        if action=='update':
            release=latest(root)
            if channel_config(active(root))['preview']: raise RuntimeError('Switch to stable through the application')
            if version_key(release['version'])>version_key(config(active(root))['version']):
                if not install(root,data,release['version']): raise SystemExit(1)
            else: print('Установлена актуальная версия.')
        elif action=='rollback': rollback(root,data)
        if action: return
        while True:
            slot=active(root); slot_data=workspace_for(root,data,slot)
            prepare_workspace(root,slot,slot_data)
            marker=state_dir(root)/('request-'+uuid.uuid4().hex+'.json')
            env=os.environ.copy(); env.update(STOBR_DATA_DIR=str(slot_data),STOBR_WORKSPACE_GUARD=str(WORKSPACE_GUARD),STOBR_INSTALL_ROOT=str(root),STOBR_UPDATE_REQUEST=str(marker),STOBR_CHANNELS='1',STOBR_PROGRESS='1')
            try:
                kwargs={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' and env.get('STOBR_HIDDEN')=='1' else {}
                result=subprocess.run([str(python_for(root,slot)),str(slot/'run.py'),'--serve-only'],cwd=slot,env=env,**kwargs)
            except KeyboardInterrupt: return
            if result.returncode!=0 or not marker.exists(): return
            req=read_json(marker); marker.unlink()
            if req.get('action')=='stop': return
            with progress_bridge(root,marker.stem): install(root,data,req.get('version'),req.get('tag'))

if __name__=='__main__':
    configure_console()
    parser=argparse.ArgumentParser(); parser.add_argument('action',choices=['update','rollback']); parser.add_argument('--data-dir',default=os.environ.get('STOBR_DATA_DIR',str(ROOT/'projects'))); args=parser.parse_args()
    supervise(ROOT,Path(args.data_dir).resolve(),args.action)
