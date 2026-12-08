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
    assets = {a['name']:a for a in release['assets']}; urls = {}
    for name, limit in [(ARCHIVE,MAX_ARCHIVE),(CHECKSUM,4096),(DELTA,MAX_ARCHIVE),(DELTA_CHECKSUM,4096)]:
        if name not in assets and name in (DELTA,DELTA_CHECKSUM): continue
        asset=assets[name]; url=f'https://github.com/{repo}/releases/download/{tag}/{name}'
        if asset['browser_download_url'] != url or not 0 < asset['size'] <= limit: raise ValueError('Invalid release asset')
        urls[name]=url
    return {'version':v,'tag':tag,'branch':branch,'preview':preview,'notes':str(release.get('body') or '')[:5000], 'urls':urls,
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

def backup_workspace(root,data):
    data=data.resolve(); updates=state_dir(root).resolve()
    preview_parent=updates/'preview-workspaces'
    isolated = data.parent==preview_parent and bool(re.fullmatch(r'[0-9a-f]{24}',data.name))
    if data==root or data in root.parents or data==updates or (updates in data.parents and not isolated): raise ValueError('Unsafe workspace location')
    if any(p.is_symlink() for p in data.rglob('*')): raise ValueError('Workspace contains symbolic links; backup aborted')
    backup=updates/'backups'/('workspace-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
    backup.mkdir(parents=True,mode=0o700)
    if data.exists(): shutil.copytree(data,backup/'projects')
    else: (backup/'projects').mkdir()
    return backup

def child_flags():
    return {'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' and os.environ.get('STOBR_HIDDEN')=='1' else {}

def preflight(root,slot,backup):
    with tempfile.TemporaryDirectory(dir=state_dir(root)) as t:
        test_data=Path(t)/'projects'; shutil.copytree(backup/'projects',test_data)
        env=os.environ.copy(); env['STOBR_DATA_DIR']=str(test_data)
        env.pop('STOBR_UPDATE_REQUEST',None)
        subprocess.run([str(python_for(root,slot)), '-c',
            'import sys; sys.path.insert(0,"backend"); from api.server import app, health; assert health()["ok"]; assert app.version == '+repr(config(slot)['version'])],
            cwd=slot,env=env,check=True,timeout=120,**child_flags())

def status(root, phase, message):
    write_json(state_dir(root)/'status.json',{'phase':phase,'message':message})
    print(message,flush=True)

def install(root,data,target,tag=None):
    old=active(root); d=state_dir(root); slot=None
    try:
        status(root,'updating','Проверка и скачивание обновления…')
        rel=preview_release(root,tag) if tag and PREVIEW_TAG.fullmatch(tag) else latest(root)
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
                    apply_delta(checked_download(rel,DELTA,DELTA_CHECKSUM,t),old,slot); used_delta=True
                except Exception:
                    shutil.rmtree(slot); slot.mkdir()
            if not used_delta: unpack(checked_download(rel,ARCHIVE,CHECKSUM,t),slot)
        c=config(slot); incoming=channel_config(slot)
        if c['repository']!=config(root)['repository'] or c['update_protocol']!=1: raise ValueError('Incompatible package')
        if switching:
            if incoming['tag']!=tag or incoming['branch']!=rel['branch'] or incoming['preview']!=rel['preview']: raise ValueError('Channel mismatch')
            if not rel['preview'] and c['version']!=rel['version']: raise ValueError('Version mismatch')
        elif c['version']!=target or incoming['preview']: raise ValueError('Incompatible package')
        target=c['version']; target_data=workspace_for(root,data,slot)
        status(root,'updating','Резервное копирование исследований…')
        backup=backup_workspace(root,target_data)
        status(root,'updating','Установка зависимостей новой версии…')
        subprocess.run([str(python_for(root,root)),'-m','venv',str(slot/'.venv')],check=True,timeout=300,**child_flags())
        subprocess.run([str(python_for(root,slot)),'-m','pip','install','-r',str(slot/'backend/requirements.txt')],check=True,timeout=1800,**child_flags())
        status(root,'updating','Проверка новой версии на копии исследований…')
        preflight(root,slot,backup)
        write_json(d/'active.json',{'active':slot.name,'previous':slot_name(root,old),'backup':str(backup),'delta':used_delta})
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
    target_data=workspace_for(root,data,candidate)
    backup=backup_workspace(root,target_data)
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
            if channel_config(active(root))['preview']: raise RuntimeError('Switch to stable through the application')
            if version_key(release['version'])>version_key(config(active(root))['version']):
                if not install(root,data,release['version']): raise SystemExit(1)
            else: print('Установлена актуальная версия.')
        elif action=='rollback': rollback(root,data)
        if action: return
        while True:
            slot=active(root); marker=state_dir(root)/('request-'+uuid.uuid4().hex+'.json')
            env=os.environ.copy(); env.update(STOBR_DATA_DIR=str(workspace_for(root,data,slot)),STOBR_INSTALL_ROOT=str(root),STOBR_UPDATE_REQUEST=str(marker),STOBR_CHANNELS='1')
            try:
                kwargs={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' and env.get('STOBR_HIDDEN')=='1' else {}
                result=subprocess.run([str(python_for(root,slot)),str(slot/'run.py'),'--serve-only'],cwd=slot,env=env,**kwargs)
            except KeyboardInterrupt: return
            if result.returncode!=0 or not marker.exists(): return
            req=read_json(marker); marker.unlink()
            if req.get('action')=='stop': return
            install(root,data,req.get('version'),req.get('tag'))

if __name__=='__main__':
    configure_console()
    parser=argparse.ArgumentParser(); parser.add_argument('action',choices=['update','rollback']); parser.add_argument('--data-dir',default=os.environ.get('STOBR_DATA_DIR',str(ROOT/'projects'))); args=parser.parse_args()
    supervise(ROOT,Path(args.data_dir).resolve(),args.action)
