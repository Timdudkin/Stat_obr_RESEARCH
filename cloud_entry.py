"""Container entry point. Drop privileges before importing application code."""
import os
from pathlib import Path
import sys

mode = os.environ.get('STOBR_SERVER_MODE', 'smoke')
if mode not in ('smoke', 'alpha'):
    raise SystemExit('Invalid STOBR_SERVER_MODE')
if mode == 'alpha':
    if os.environ.get('RAILWAY_VOLUME_MOUNT_PATH') != '/data' or not any(line.split()[4] == '/data' for line in Path('/proc/self/mountinfo').read_text().splitlines()):
        raise SystemExit('Persistent volume /data is required')
    if os.getuid() == 0:
        os.chown('/data', 10001, 10001)
        os.chmod('/data', 0o700)
if os.getuid() == 0:
    os.setgroups([])
    os.setgid(10001)
    os.setuid(10001)
os.umask(0o077)
port = os.environ.get('PORT', '8080')
if not port.isdigit() or not 1 <= int(port) <= 65535:
    raise SystemExit('Invalid PORT')
args = [sys.executable, '-m', 'uvicorn', 'cloud_smoke:app' if mode == 'smoke' else 'cloud_web:production_app', '--host', '0.0.0.0', '--port', port, '--limit-concurrency', '24']
if mode == 'alpha': args.append('--factory')
os.execv(sys.executable, args)
