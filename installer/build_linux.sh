#!/usr/bin/env bash
# Builds the Linux installer: dist/LossHunterAI-<version>.deb
# Run on Linux (Ubuntu 22.04 is best, so the result also runs on newer systems):
#   bash installer/build_linux.sh 1.0.0
set -euo pipefail

VERSION="${1:-1.0.0}"
PYTHON="${PYTHON:-python3}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "== 1/3 Build the website (nuxt build)"
(cd web && npm ci --no-audit --no-fund && npm run build)

echo "== 2/3 Bundle Python, the backend, PostgreSQL and Node.js (PyInstaller)"
"$PYTHON" -m pip install --upgrade pip
"$PYTHON" -m pip install -r installer/requirements-desktop.txt
"$PYTHON" -m PyInstaller --noconfirm --clean --distpath build/pyinstaller --workpath build/work installer/losshunter.spec

echo "== 3/3 Package as .deb"
bash installer/linux/make_deb.sh "$VERSION"
