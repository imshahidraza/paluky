#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  PY=""
  for v in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$v" >/dev/null 2>&1 && "$v" -c 'import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)'; then
      PY="$v"
      break
    fi
  done
  [ -n "$PY" ] || { echo "Paluky needs Python 3.10, 3.11, 3.12 or 3.13."; exit 1; }
  "$PY" -m venv .venv
fi
if ! cmp -s requirements.txt .venv/installed.txt; then
  echo "Setting up Paluky. The first time takes a few minutes..."
  .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
  cp requirements.txt .venv/installed.txt
fi
exec .venv/bin/python -m paluky "$@"
