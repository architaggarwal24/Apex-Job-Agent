#!/usr/bin/env bash
# desktop/scripts/build-engine.sh - build the Apex engine for the desktop app (macOS/Linux).
# Same steps as build-engine.ps1: UI build, PyInstaller, copy into desktop/src-tauri/engine/.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$root"
python3 -m pip install --quiet --upgrade pyinstaller
(cd frontend && npm ci && npm run build)
python3 -m PyInstaller --noconfirm --clean \
  --distpath desktop/build/dist --workpath desktop/build/work \
  desktop/engine/apex-engine.spec
target=desktop/src-tauri/engine
find "$target" -mindepth 1 ! -name README.txt -exec rm -rf {} +
cp -R desktop/build/dist/apex-engine/. "$target"/
echo "Engine ready in $target"
