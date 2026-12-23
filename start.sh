#!/bin/sh
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
if command -v node >/dev/null 2>&1; then
  cd frontend
  [ -d node_modules ] || npm install
  npm run build
  cd ..
fi
python run.py
