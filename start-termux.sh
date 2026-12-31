#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
APP_DIR="$HOME/CreatorOS"
cd "$APP_DIR"
if [ ! -x ".venv/bin/python" ]; then
  printf 'CreatorOS environment is missing. Run install-termux.sh first.\n' >&2
  exit 1
fi
mkdir -p data/media
exec .venv/bin/python -m uvicorn creatoros.main:app --host 127.0.0.1 --port 8000
