#!/usr/bin/env bash
# PartBridge AI one-click start for macOS/Linux
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
( sleep 4; (command -v open >/dev/null && open http://127.0.0.1:8000) || xdg-open http://127.0.0.1:8000 ) >/dev/null 2>&1 &
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
