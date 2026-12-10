"""Closed Railway deployment smoke test. Never expose the local research API."""
import os
import tempfile
from pathlib import Path

# Unconditionally isolate smoke data from existing research workspaces.
os.environ['STOBR_DATA_DIR'] = tempfile.mkdtemp(prefix='statobr-cloud-smoke-')
from api.server import app as research_app, health as research_health
from fastapi import FastAPI, HTTPException

ROOT = Path(__file__).resolve().parent
app = FastAPI(title='Stat_obr deployment smoke test', docs_url=None,
              redoc_url=None, openapi_url=None)

@app.get('/health')
def health():
    if not all((ROOT / 'frontend' / 'dist' / name).is_file()
               for name in ('index.html', 'app.js', 'style.css')):
        raise HTTPException(503, 'Frontend assets missing')
    if not research_health().get('ok'):
        raise HTTPException(503, 'Research API not ready')
    return {'ok': True, 'version': research_app.version,
            'mode': 'closed-deployment-smoke-test'}
