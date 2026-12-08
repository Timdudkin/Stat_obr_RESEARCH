from pathlib import Path
import json
import shutil
import sys
import zipfile
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import update_manager as u

@pytest.fixture
def install_root(tmp_path):
    root=tmp_path/'app'; root.mkdir(); (root/'projects').mkdir(); (root/'projects'/'study.csv').write_text('x\n1\n')
    u.write_json(root/'version.json',{'version':'2.9.4','repository':'owner/repo','update_protocol':1})
    return root

def make_package(tmp_path, version='2.9.5'):
    p=tmp_path/'release.zip'
    with zipfile.ZipFile(p,'w') as z:
        for name in ['run.py','update_manager.py','backend/requirements.txt','backend/api/server.py','frontend/dist/app.js','frontend/dist/index.html']:
            z.writestr(name,'test')
        z.writestr('version.json',json.dumps({'version':version,'repository':'owner/repo','update_protocol':1}))
    return p

def mock_download(monkeypatch,p,bad=False):
    monkeypatch.setattr(u,'latest',lambda root:{'version':'2.9.5','urls':{u.ARCHIVE:'zip',u.CHECKSUM:'sum'}})
    def download(url,path,limit):
        if url=='zip':shutil.copyfile(p,path)
        else:path.write_text('0'*64 if bad else u.digest(p))
    monkeypatch.setattr(u,'download',download)
    monkeypatch.setattr(u.subprocess,'run',lambda *a,**k:None)

def test_versions():
    assert u.version_key('2.9.10')>u.version_key('2.9.9')>u.version_key('2.9.9-rc.2')
    with pytest.raises(ValueError):u.version_key('../bad')

@pytest.mark.parametrize('entry',['../outside','backend/../../outside','projects/study.csv','backend/a.db','frontend\\evil','C:/bad','backend/CON','backend/.env','backend//evil','backend/./evil'])
def test_reject_unsafe(tmp_path,entry):
    p=tmp_path/'bad.zip'
    with zipfile.ZipFile(p,'w') as z:
        # Preserve the malicious raw spelling on Windows, too.
        info=zipfile.ZipInfo(entry);info.filename=entry;info.orig_filename=entry
        z.writestr(info,'bad')
    d=tmp_path/'out';d.mkdir()
    with pytest.raises(ValueError):u.unpack(p,d)
    assert not list(d.iterdir())

def test_success_and_rollback(tmp_path,install_root,monkeypatch):
    root=install_root;data=root/'projects';p=make_package(tmp_path);mock_download(monkeypatch,p)
    assert u.install(root,data,'2.9.5')
    assert u.config(u.active(root))['version']=='2.9.5'
    assert (data/'study.csv').read_text()=='x\n1\n'
    info=u.read_json(root/'.updates/active.json');assert (Path(info['backup'])/'projects/study.csv').read_text()=='x\n1\n'
    (data/'study.csv').write_text('x\n2\n');u.rollback(root,data)
    assert u.active(root)==root and (data/'study.csv').read_text()=='x\n2\n'

def test_checksum_failure(tmp_path,install_root,monkeypatch):
    root=install_root;p=make_package(tmp_path);mock_download(monkeypatch,p,bad=True)
    assert not u.install(root,root/'projects','2.9.5')
    assert u.active(root)==root and u.read_json(root/'.updates/status.json')['phase']=='failed'

def test_preflight_failure(tmp_path,install_root,monkeypatch):
    root=install_root;p=make_package(tmp_path);mock_download(monkeypatch,p)
    def fail(*a):raise RuntimeError('startup failed')
    monkeypatch.setattr(u,'preflight',fail)
    assert not u.install(root,root/'projects','2.9.5')
    assert u.active(root)==root and (root/'projects/study.csv').read_text()=='x\n1\n'
    assert not list((root/'.updates/versions').iterdir())

def test_lock(install_root):
    with u.exclusive(install_root):
        with pytest.raises(RuntimeError):
            with u.exclusive(install_root):pass

def test_backup_rejects_root(install_root):
    with pytest.raises(ValueError):u.backup_workspace(install_root,install_root)


def test_updater_console_legacy_codepage(tmp_path):
    import os
    import subprocess
    message = 'Обновление установлено. Исследования сохранены.'
    result = subprocess.run(
        [sys.executable, '-c',
         'import sys; from pathlib import Path; import update_manager as u; '
         'u.configure_console(); u.status(Path(sys.argv[1]), "success", sys.argv[2])',
         str(tmp_path), message],
        cwd=u.ROOT, env={**os.environ, 'PYTHONIOENCODING': 'cp1252'},
        capture_output=True, encoding='utf-8', check=True)
    assert result.stdout.strip() == message
    assert u.read_json(tmp_path / '.updates' / 'status.json')['message'] == message
