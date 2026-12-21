#!/usr/bin/env bash
# Build a self-contained Linux binary with PyInstaller.
# Mirrors the "package" job in .github/workflows/build.yml.
set -euo pipefail
cd "$(dirname "$0")"

python3 -m venv .venv-build
.venv-build/bin/pip install --quiet --upgrade pip
.venv-build/bin/pip install --quiet -r requirements.txt pyinstaller
# pynput loads its platform backend through a runtime-computed dynamic import
# (importlib.import_module('._xorg', ...)), which PyInstaller's static analysis
# cannot see. Without these hidden imports the binary dies at startup with
# "No module named 'pynput.keyboard._xorg'" on every Linux machine.
.venv-build/bin/pyinstaller --onefile --name auto-clicker \
  --hidden-import pynput.keyboard._xorg \
  --hidden-import pynput.mouse._xorg \
  clicker.py

echo
echo "Built dist/auto-clicker"
