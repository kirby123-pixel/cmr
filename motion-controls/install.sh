#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd -- "$(dirname -- "$0")" && pwd)"
cd "$HERE"

python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

echo
echo "Installation complete."
echo "On Linux, follow the /dev/uinput permission steps in README.md."
echo "Start with: ./run.sh"
