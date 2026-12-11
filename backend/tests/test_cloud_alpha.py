"""Cloud integration runs in a fresh process so desktop test imports stay local."""
import os
from pathlib import Path
import subprocess
import sys
import pytest


def test_cloud_isolation_and_persistence(tmp_path):
    root = Path(__file__).resolve().parents[2]
    if not (root/'cloud_web.py').exists():
        pytest.skip('Cloud service is not included in the desktop release archive')
    env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(root), str(root/'backend'))),
               STOBR_CLOUD_MODE='1', STOBR_CLOUD_HOST='alpha.example.test', OPENBLAS_NUM_THREADS='1')
    result = subprocess.run([sys.executable, str(root/'scripts'/'cloud_alpha_checks.py'), str(tmp_path)],
                            cwd=root, env=env, capture_output=True, text=True, timeout=100)
    assert result.returncode == 0, result.stdout+'\n'+result.stderr
    assert 'CLOUD_ALPHA_OK' in result.stdout
