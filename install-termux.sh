#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

REPO_URL="https://github.com/kgfk81898-netizen/CreatorOS.git"
APP_DIR="$HOME/CreatorOS"

printf '\n=== CreatorOS installer for Termux ===\n'
printf 'This installs the local dashboard and its API. AI media providers need separate API keys.\n'

pkg update -y
pkg upgrade -y
# Rust builds pydantic-core on Android; clang/binutils build native Python dependencies.
pkg install -y python python-pip git rust binutils clang make pkg-config

if [ -d "$APP_DIR/.git" ]; then
  printf '\nExisting CreatorOS checkout found. Updating it...\n'
  git -C "$APP_DIR" pull --ff-only
else
  if [ -e "$APP_DIR" ]; then
    printf 'Error: %s exists but is not a Git repository. Rename it and retry.\n' "$APP_DIR" >&2
    exit 1
  fi
  git clone "$REPO_URL" "$APP_DIR"
fi

cd "$APP_DIR"
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
# Limit parallel Rust compilation to reduce memory pressure on the phone.
export CARGO_BUILD_JOBS=2
export MAKEFLAGS="-j2"
python -m pip install --no-cache-dir -r requirements-termux.txt
mkdir -p data/media

printf '\nInstallation complete. Start CreatorOS with:\n'
printf '  cd "$HOME/CreatorOS" && bash start-termux.sh\n'
printf '\nThen open Chrome at http://127.0.0.1:8000\n'
