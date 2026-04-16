#!/usr/bin/env bash
# Udsalgstracker — one-shot start script.
# Double-click this file in Finder, or run it from a terminal: ./start.command
#
# On first run this creates a local .venv and installs the Python deps.
# On subsequent runs it just starts the backend.

set -euo pipefail

cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  echo "→ First run: creating virtual environment in .venv/"
  python3 -m venv .venv
  echo "→ Installing dependencies from requirements.txt"
  ./.venv/bin/pip install --upgrade pip >/dev/null
  ./.venv/bin/pip install -r requirements.txt
  echo
fi

echo "→ Starting Udsalgstracker backend on http://127.0.0.1:8000"
echo "   (Press Ctrl+C to stop. Close this window when done.)"
echo
exec ./.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
