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


def test_delta_exact_and_modified_base(tmp_path,install_root):
    from scripts.build_delta import build
    old=make_package(tmp_path,'2.9.4'); base=tmp_path/'base';base.mkdir();u.unpack(old,base)
    old.rename(tmp_path/'old.zip');new=make_package(tmp_path,'2.9.5')
    # Large unchanged asset makes the differential archive smaller.
    for p in [tmp_path/'old.zip',new]:
        with zipfile.ZipFile(p,'a') as z:z.writestr('frontend/dist/big.bin',bytes(range(256))*4096)
    (base/'frontend/dist/big.bin').write_bytes(bytes(range(256))*4096)
    out=tmp_path/'delta';assert build(tmp_path/'old.zip',new,out)
    dest=tmp_path/'dest';dest.mkdir();u.apply_delta(out/u.DELTA,base,dest)
    expected=tmp_path/'expected';expected.mkdir();u.unpack(new,expected)
    assert {p.relative_to(dest).as_posix():u.digest(p) for p in dest.rglob('*') if p.is_file()}=={p.relative_to(expected).as_posix():u.digest(p) for p in expected.rglob('*') if p.is_file()}
    (base/'run.py').write_text('modified');bad=tmp_path/'bad';bad.mkdir()
    with pytest.raises(ValueError):u.apply_delta(out/u.DELTA,base,bad)


def test_preview_isolated_and_return_to_stable(tmp_path,install_root,monkeypatch):
    import hashlib
    root=install_root;data=root/'projects';branch='feature/demo';tag='preview-'+hashlib.sha256(branch.encode()).hexdigest()[:12]+'-'+'a'*40
    p=make_package(tmp_path,'2.9.4');q=tmp_path/'preview.zip'
    with zipfile.ZipFile(p) as src,zipfile.ZipFile(q,'w') as z:
        for name in src.namelist():
            z.writestr(name,json.dumps({'version':'2.9.4','repository':'owner/repo','update_protocol':1,'preview':True,'branch':branch,'release_tag':tag}) if name=='version.json' else src.read(name))
    mock_download(monkeypatch,q)
    monkeypatch.setattr(u,'preview_release',lambda root,tag:{'tag':tag,'version':None,'branch':branch,'preview':True,'urls':{u.ARCHIVE:'zip',u.CHECKSUM:'sum'}})
    assert u.install(root,data,None,tag)
    slot=u.active(root);isolated=u.workspace_for(root,data,slot);assert isolated!=data
    isolated.mkdir(parents=True);(isolated/'preview.csv').write_text('test')
    u.rollback(root,data);assert u.active(root)==root and not (data/'preview.csv').exists()
    assert (data/'study.csv').read_text()=='x\n1\n'


def test_preview_metadata_rejects_mismatched_branch(install_root):
    tag='preview-'+'a'*12+'-'+'b'*40
    with pytest.raises(ValueError):u.release_info(install_root,{'tag_name':tag,'name':'Preview: feature/demo','prerelease':True},True)


def test_update_receipt_file_changes(tmp_path,install_root,monkeypatch):
    root=install_root
    (root/'run.py').write_text('old')
    (root/'backend').mkdir();(root/'backend'/'old.py').write_text('remove')
    p=make_package(tmp_path);mock_download(monkeypatch,p)
    assert u.install(root,root/'projects','2.9.5')
    receipt=u.receipts(root)[-1]
    assert receipt['phase']=='success' and receipt['mode']=='full'
    changes={x['path']:x['kind'] for x in receipt['changes']['files']}
    assert changes['run.py']=='modified' and changes['backend/old.py']=='removed'
    assert changes['frontend/dist/app.js']=='added'
    modified=next(x for x in receipt['changes']['files'] if x['path']=='run.py')
    assert modified['before_sha256'] and modified['after_sha256'] and modified['before_sha256']!=modified['after_sha256']
    assert 'projects/study.csv' not in changes
    assert Path(receipt['active_path'])==u.active(root).resolve()
    assert Path(receipt['backup_path']).is_dir()
    assert receipt['installed']['tag']=='v2.9.5'
    assert u.status_snapshot(root)['id']==receipt['id']


def test_failure_receipt(install_root,tmp_path,monkeypatch):
    mock_download(monkeypatch,make_package(tmp_path),bad=True)
    assert not u.install(install_root,install_root/'projects','2.9.5')
    assert u.receipts(install_root)[-1]['phase']=='failed'
    assert u.active(install_root)==install_root


def test_progress_bridge_authentication(install_root):
    import urllib.request, urllib.error
    u.status(install_root,'updating','test')
    with u.progress_bridge(install_root,'request-secret',0) as port:
        assert port
        url=f'http://127.0.0.1:{port}/api/updates/progress?token=request-secret'
        with urllib.request.urlopen(urllib.request.Request(url,headers={'Origin':'http://127.0.0.1:8765'}),timeout=3) as r:
            assert json.load(r)['status']['message']=='test'
            assert r.headers['Access-Control-Allow-Origin']=='http://127.0.0.1:8765'
        for bad,headers in [(url.replace('request-secret','wrong'),{}),(url,{'Origin':'https://example.org'}),(url,{'Host':'evil.example'})]:
            with pytest.raises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(urllib.request.Request(bad,headers=headers),timeout=3)
            assert err.value.code==403


def test_transfer_progress_actual_bytes(install_root,monkeypatch,tmp_path):
    import io
    payload=b'x'*1500000
    progress=u.UpdateProgress(install_root,install_root,'v2.9.5');progress.sizes={u.ARCHIVE:len(payload)}
    monkeypatch.setattr(u,'_progress',progress)
    monkeypatch.setattr(u,'request',lambda url:io.BytesIO(payload))
    u.download('test',tmp_path/u.ARCHIVE,u.MAX_ARCHIVE)
    transfer=u.status_snapshot(install_root)['transfers'][u.ARCHIVE]
    assert transfer['received']==transfer['total']==len(payload)
    assert (tmp_path/u.ARCHIVE).read_bytes()==payload


def test_rollback_receipt(tmp_path,install_root,monkeypatch):
    mock_download(monkeypatch,make_package(tmp_path))
    assert u.install(install_root,install_root/'projects','2.9.5')
    u.rollback(install_root,install_root/'projects')
    record=u.receipts(install_root)[-1]
    assert record['mode']=='rollback' and record['phase']=='success'
    assert record['installed']['tag']=='v2.9.4'
    assert Path(record['active_path'])==install_root.resolve()
    assert Path(record['backup_path']).is_dir()
