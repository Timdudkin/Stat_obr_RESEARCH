"""Exercise the packaged app, real server, update preflight and rollback.

The release transport is substituted with a local ZIP; all application code
and HTTP requests are real. In CI, installation uses a fresh venv and pip.
STOBR_SMOKE_OFFLINE=1 is only for an offline developer environment: reuse its
already installed packages through a real system-site-packages venv.
"""
from __future__ import annotations
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import update_manager as u


@contextmanager
def running(python, slot, data, version, log):
    root = slot.parent.parent.parent if slot.parent.name == 'versions' else slot
    u.prepare_workspace(root, slot, data)
    env = os.environ.copy()
    env['STOBR_WORKSPACE_GUARD'] = str(u.WORKSPACE_GUARD)
    env['STOBR_DATA_DIR'] = str(data)
    # Force the problematic legacy encoding on every OS. The app must handle it.
    env['PYTHONIOENCODING'] = 'cp1252'
    for key in ('STOBR_UPDATE_REQUEST', 'STOBR_INSTALL_ROOT'):
        env.pop(key, None)
    with log.open('wb') as output:
        child = subprocess.Popen([str(python), str(slot / 'run.py'), '--serve-only'],
                                 cwd=slot, env=env, stdout=output, stderr=subprocess.STDOUT)
        try:
            with httpx.Client(base_url='http://127.0.0.1:8765', timeout=10, trust_env=False) as client:
                deadline = time.monotonic() + 90
                while True:
                    if child.poll() is not None or time.monotonic() > deadline:
                        raise AssertionError('Packaged server did not start: ' + log.read_text(encoding='utf-8', errors='replace'))
                    try:
                        response = client.get('/api/health')
                        if response.status_code == 200:
                            result = response.json()
                            assert result['ok'] and result['version'] == version
                            assert Path(result['storage']).resolve() == data.resolve()
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(.25)
                assert client.get('/').status_code == 200
                assert client.get('/assets/app.js').status_code == 200
                assert client.get('/assets/style.css').status_code == 200
                yield client
        finally:
            child.terminate()
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=15)


def checked(response):
    response.raise_for_status()
    return response.json()


def test_packaged_upgrade_and_rollback(monkeypatch):
    release = Path(os.environ.get('STOBR_RELEASE_DIR', 'release')).resolve()
    package = release / u.ARCHIVE
    assert u.digest(package) == (release / u.CHECKSUM).read_text('ascii').split()[0]
    with zipfile.ZipFile(package) as z:
        assert z.testzip() is None
    # Keep paths short enough for Windows venv and dataset snapshots.
    with tempfile.TemporaryDirectory(prefix='sto-smoke-') as directory:
        root = Path(directory) / 'app'; root.mkdir()
        u.unpack(package, root)
        cfg = u.config(root); target = cfg['version']
        # A synthetic previous version of this release exercises the real
        # updater without claiming compatibility with every historical version.
        major, minor, patch = map(int, target.split('.'))
        previous = f'{major}.{minor}.{patch-1}' if patch else f'{major}.{minor-1}.999' if minor else f'{major-1}.999.999'
        preview=bool(cfg.get('preview')); tag=cfg.get('release_tag')
        u.write_json(root / 'version.json', {k:v for k,v in {**cfg, 'version': previous}.items() if k not in ('branch','release_tag','preview')})
        data = root / 'projects'; data.mkdir()
        log = Path(directory) / 'server.log'
        with running(sys.executable, root, data, previous, log) as client:
            pid = checked(client.post('/api/projects', json={'name':'Release smoke'}))['id']
            did = checked(client.post(f'/api/projects/{pid}/datasets', files={'file': ('smoke.csv', b'id,value\n001,12\n002,19\n', 'text/csv')}))['id']
            table_url = f'/api/projects/{pid}/datasets/{did}/table'
            original = checked(client.get(table_url))['rows']
            assert len(original) == 2
        rel={'version':target,'tag':tag or 'v'+target,'branch':cfg.get('branch','main'),'preview':preview,'urls':{u.ARCHIVE:'local-zip',u.CHECKSUM:'local-sha'}}
        monkeypatch.setattr(u, 'latest', lambda root: rel)
        monkeypatch.setattr(u, 'preview_release', lambda root,tag: rel)
        def download(url, path, limit):
            source = package if url == 'local-zip' else release / u.CHECKSUM
            assert source.stat().st_size <= limit
            shutil.copyfile(source, path)
        monkeypatch.setattr(u, 'download', download)
        if os.environ.get('STOBR_SMOKE_OFFLINE') == '1':
            import site
            monkeypatch.setenv('PYTHONPATH', os.pathsep.join(site.getsitepackages()))
            real_run = subprocess.run
            def offline_run(args, *a, **kw):
                if args[1:3] == ['-m','venv']:
                    args = [*args[:3], '--system-site-packages', *args[3:]]
                elif args[1:4] == ['-m','pip','install']:
                    # CI never takes this branch; developer environment already
                    # has the package requirements installed.
                    return subprocess.CompletedProcess(args, 0)
                return real_run(args, *a, **kw)
            monkeypatch.setattr(u.subprocess, 'run', offline_run)
        assert u.install(root, data, target,tag if preview else None)
        slot = u.active(root)
        assert slot != root and u.config(slot)['version'] == target
        backup = Path(u.read_json(root/'.updates'/'active.json')['backup'])
        slot_data=u.workspace_for(root,data,slot)
        assert (backup/'projects'/'workspace.sqlite3').is_file() == (not preview)
        with running(u.python_for(root,slot), slot, slot_data, target, log) as client:
            if preview:
                assert client.get(table_url).status_code==404
                assert checked(client.get('/api/updates/status'))['branch']==cfg['branch']
            else: assert checked(client.get(table_url))['rows'] == original
            extra = checked(client.post('/api/projects', json={'name':'Created after update'}))['id']
        u.rollback(root,data)
        assert u.active(root) == root
        with running(sys.executable, root, data, previous, log) as client:
            assert checked(client.get(table_url))['rows'] == original
            if preview: assert client.get(f'/api/projects/{extra}').status_code==404
            else: assert checked(client.get(f'/api/projects/{extra}'))['project']['name'] == 'Created after update'
