"""Owner/user-approved launcher-only transition to the workspace guard.

Run from the reviewed 2.10.5 release or its verified transition kit, not
from inside the installation being updated. No data or active slot changes.
"""
from __future__ import annotations
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import time
import uuid

SOURCE = Path(__file__).resolve().parents[1]
# The previous updater blob verified against the accepted main and v2.10.4.
SUPPORTED_OLD = {'ef3e712a6a466999c41088b93d13671886edbcd1'}
REPOSITORY = 'Timdudkin/Stat_obr_RESEARCH'
sys.path.insert(0, str(SOURCE))
import update_manager as u


def blob(path):
    data=path.read_bytes()
    return hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()


def upgrade(root):
    root=Path(root).resolve(strict=True)
    cfg=u.config(root)
    src=SOURCE/'update_manager.py'; dst=root/'update_manager.py'
    if u.config(SOURCE).get('workspace_epoch')!=2 or u.config(SOURCE)['repository']!=REPOSITORY:
        raise ValueError('Use the reviewed 2.10.5 transition kit')
    if root==SOURCE or cfg['repository']!=REPOSITORY or not (root/'run.py').is_file() or not dst.is_file() or dst.is_symlink():
        raise ValueError('Select the root of the existing Stat_obr installation, not a version slot or kit')
    if root.parent.name=='versions' and root.parent.parent.name=='.updates': raise ValueError('Select installation root, not a version slot')
    if (root/'.updates').is_symlink(): raise ValueError('Unsafe updater directory')
    with u.exclusive(root):
        with socket.socket() as probe:
            probe.settimeout(1)
            if probe.connect_ex(('127.0.0.1',8765))==0: raise RuntimeError('Stop Stat_obr completely before upgrading the launcher')
        if u.digest(src)==u.digest(dst): return None
        if blob(dst) not in SUPPORTED_OLD:
            raise ValueError('Unknown launcher. Do not overwrite. Use a clean 2.10.5 installation with a separate verified workspace copy or request a compatible transition kit.')
        backup=u.state_dir(root)/'launcher-backups'/('launcher-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
        backup.mkdir(parents=True,mode=0o700)
        shutil.copy2(dst,backup/'update_manager.py')
        if u.digest(backup/'update_manager.py')!=u.digest(dst): raise RuntimeError('Launcher backup verification failed')
        fd,tmp=tempfile.mkstemp(prefix='.launcher-',dir=root)
        try:
            with os.fdopen(fd,'wb') as f:
                f.write(src.read_bytes());f.flush();os.fsync(f.fileno())
            if u.digest(Path(tmp))!=u.digest(src): raise RuntimeError('Launcher copy verification failed')
            shutil.copymode(dst,tmp)
            os.replace(tmp,dst)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        return backup


if __name__=='__main__':
    u.configure_console()
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('installation',nargs='?');a=p.parse_args()
    root=a.installation or input('Existing Stat_obr installation folder: ').strip().strip('"')
    if not root: raise SystemExit('No installation selected')
    try:
        result=upgrade(root)
        print('Launcher updated. Backup: '+str(result) if result else 'Launcher already updated.')
        print('No workspace or active version changed. Start the existing application and use its normal update button after v2.10.5 is published.')
    except Exception as e:
        raise SystemExit('Launcher not upgraded: '+str(e))
