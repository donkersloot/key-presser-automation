#!/usr/bin/env bash
# Build a self-contained Linux binary with PyInstaller.
# Mirrors the "package" job in .github/workflows/build.yml.
set -euo pipefail
cd "$(dirname "$0")"

python3 -m venv .venv-build
.venv-build/bin/pip install --quiet --upgrade pip
.venv-build/bin/pip install --quiet -r requirements.txt pyinstaller
.venv-build/bin/pyinstaller --onefile --name auto-clicker clicker.py

echo
echo "Built dist/auto-clicker"
