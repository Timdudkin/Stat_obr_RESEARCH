"""Local release updater. No project data is included in release packages."""
from __future__ import annotations
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
import zipfile

ROOT = Path(__file__).resolve().parent
ARCHIVE = 'Stat_obr_Research_Lab.zip'
CHECKSUM = ARCHIVE + '.sha256'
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
    return data

def request(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Stat_obr-Research-Lab-Updater/1','Accept':'application/vnd.github+json'}),timeout=30)

def latest(root=ROOT):
    repo = config(root)['repository']
    with request(f'https://api.github.com/repos/{repo}/releases/latest') as response:
        release = json.loads(response.read(2*1024**2))
    tag = release['tag_name']; v = tag.removeprefix('v'); version_key(v)
    if release.get('draft') or release.get('prerelease') or '-' in v: raise ValueError('Not a stable release')
    if not re.fullmatch(r'v?\d+\.\d+\.\d+',tag): raise ValueError('Invalid release tag')
    assets = {a['name']:a for a in release['assets']}
    urls = {}
    for name, limit in [(ARCHIVE,MAX_ARCHIVE),(CHECKSUM,4096)]:
        asset=assets[name]; url=f'https://github.com/{repo}/releases/download/{tag}/{name}'
        if asset['browser_download_url'] != url or not 0 < asset['size'] <= limit: raise ValueError('Invalid release asset')
        urls[name]=url
    return {'version':v,'notes':str(release.get('body') or '')[:5000], 'urls':urls,
            'url':f'https://github.com/{repo}/releases/tag/{tag}'}

def download(url, path, limit):
    with request(url) as response, open(path,'wb') as out:
        total=0
        while chunk:=response.read(1024*1024):
            total+=len(chunk)
            if total>limit: raise ValueError('Download too large')
            out.write(chunk)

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
    if root==slot: return Path(sys.executable)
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

def backup_workspace(root,data):
    data=data.resolve(); updates=state_dir(root).resolve()
    if data==root or data in root.parents or data==updates or updates in data.parents: raise ValueError('Unsafe workspace location')
    if any(p.is_symlink() for p in data.rglob('*')): raise ValueError('Workspace contains symbolic links; backup aborted')
    backup=updates/'backups'/('workspace-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
    backup.mkdir(parents=True,mode=0o700)
    if data.exists(): shutil.copytree(data,backup/'projects')
    else: (backup/'projects').mkdir()
    return backup

def preflight(root,slot,backup):
    with tempfile.TemporaryDirectory(dir=state_dir(root)) as t:
        test_data=Path(t)/'projects'; shutil.copytree(backup/'projects',test_data)
        env=os.environ.copy(); env['STOBR_DATA_DIR']=str(test_data)
        env.pop('STOBR_UPDATE_REQUEST',None)
        subprocess.run([str(python_for(root,slot)), '-c',
            'import sys; sys.path.insert(0,"backend"); from api.server import app, health; assert health()["ok"]; assert app.version == '+repr(config(slot)['version'])],
            cwd=slot,env=env,check=True,timeout=120)

def status(root, phase, message):
    write_json(state_dir(root)/'status.json',{'phase':phase,'message':message})
    print(message,flush=True)

def install(root,data,target):
    old=active(root); d=state_dir(root); slot=None
    try:
        status(root,'updating','Проверка и скачивание обновления…')
        rel=latest(root)
        if rel['version']!=target or version_key(target)<=version_key(config(old)['version']): raise ValueError('Release changed or is not newer; check again')
        with tempfile.TemporaryDirectory(dir=d) as t:
            t=Path(t); download(rel['urls'][ARCHIVE],t/ARCHIVE,MAX_ARCHIVE); download(rel['urls'][CHECKSUM],t/CHECKSUM,4096)
            expected=(t/CHECKSUM).read_text('ascii').split()[0]
            if not re.fullmatch(r'[a-fA-F0-9]{64}',expected) or digest(t/ARCHIVE)!=expected.lower(): raise ValueError('Checksum mismatch')
            slot=d/'versions'/('slot-'+uuid.uuid4().hex); slot.mkdir(parents=True)
            unpack(t/ARCHIVE,slot)
        c=config(slot)
        if c['version']!=target or c['repository']!=config(root)['repository'] or c['update_protocol']!=1: raise ValueError('Incompatible package')
        status(root,'updating','Резервное копирование исследований…')
        backup=backup_workspace(root,data)
        status(root,'updating','Установка зависимостей новой версии…')
        subprocess.run([sys.executable,'-m','venv',str(slot/'.venv')],check=True,timeout=300)
        subprocess.run([str(python_for(root,slot)),'-m','pip','install','-r',str(slot/'backend/requirements.txt')],check=True,timeout=1800)
        status(root,'updating','Проверка новой версии на копии исследований…')
        preflight(root,slot,backup)
        write_json(d/'active.json',{'active':slot.name,'previous':slot_name(root,old),'backup':str(backup)})
    except Exception as e:
        if slot and slot.exists(): shutil.rmtree(slot,ignore_errors=True)
        status(root,'failed','Обновление не установлено. Старая версия сохранена. '+str(e))
        return False
    status(root,'success','Установлена версия '+target+'. Исследования сохранены; резервная копия: '+str(backup))
    return True

def rollback(root,data):
    d=state_dir(root); p=d/'active.json'
    if not p.exists(): raise ValueError('No previous version')
    info=read_json(p); old=active(root); prev=info.get('previous','')
    if prev=='root': candidate=root
    elif re.fullmatch(r'slot-[0-9a-f]{32}',prev): candidate=d/'versions'/prev
    else: raise ValueError('No previous version')
    backup=backup_workspace(root,data)
    preflight(root,candidate,backup)
    write_json(p,{'active':slot_name(root,candidate),'previous':slot_name(root,old),'backup':str(backup)})
    status(root,'success','Откат выполнен. Резервная копия: '+str(backup))

def supervise(root,data,action=None):
    with exclusive(root):
        if action:
            with socket.socket() as probe:
                probe.settimeout(1)
                if probe.connect_ex(('127.0.0.1',8765))==0: raise RuntimeError('Stop the running server before updating or rolling back')
        if action=='update':
            release=latest(root)
            if version_key(release['version'])>version_key(config(active(root))['version']):
                if not install(root,data,release['version']): raise SystemExit(1)
            else: print('Установлена актуальная версия.')
        elif action=='rollback': rollback(root,data)
        if action: return
        while True:
            slot=active(root); marker=state_dir(root)/('request-'+uuid.uuid4().hex+'.json')
            env=os.environ.copy(); env.update(STOBR_DATA_DIR=str(data),STOBR_INSTALL_ROOT=str(root),STOBR_UPDATE_REQUEST=str(marker))
            try:
                result=subprocess.run([str(python_for(root,slot)),str(slot/'run.py'),'--serve-only'],cwd=slot,env=env)
            except KeyboardInterrupt: return
            if result.returncode!=0 or not marker.exists(): return
            target=read_json(marker)['version']; marker.unlink()
            install(root,data,target)

if __name__=='__main__':
    configure_console()
    parser=argparse.ArgumentParser(); parser.add_argument('action',choices=['update','rollback']); parser.add_argument('--data-dir',default=os.environ.get('STOBR_DATA_DIR',str(ROOT/'projects'))); args=parser.parse_args()
    supervise(ROOT,Path(args.data_dir).resolve(),args.action)
