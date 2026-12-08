#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .venv/bin/python ]; then python3 -m venv .venv; fi
if [ "${STOBR_SKIP_INSTALL:-0}" != "1" ] && [ ! -f .venv/.statobr-ready ]; then
  .venv/bin/python -m pip install -r backend/requirements.txt
  touch .venv/.statobr-ready
fi
echo 'Open http://127.0.0.1:8765 in your browser'
.venv/bin/python run.py "$@"
