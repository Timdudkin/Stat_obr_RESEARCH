#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .venv/bin/python ]; then echo 'Run run_linux_macos.sh first and close the server.'; exit 1; fi
.venv/bin/python update_manager.py update "$@"
