#!/usr/bin/env bash
# Reel Studio — one-shot local runner
set -euo pipefail
cd "$(dirname "$0")"

PORT="${PORT:-8000}"

if [ ! -d .venv ]; then
  echo "→ virtualenv bana rahe hain…"
  python3 -m venv .venv
fi

echo "→ dependencies install/update…"
./.venv/bin/pip install --quiet --upgrade pip
./.venv/bin/pip install --quiet -r requirements.txt

echo "→ Reel Studio chalu: http://localhost:${PORT}"
exec ./.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
