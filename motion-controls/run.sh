#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd -- "$(dirname -- "$0")" && pwd)"
PYTHON="$HERE/.venv/bin/python"

if [[ ! -x "$PYTHON" ]]; then
  echo "Not installed. Run ./install.sh first." >&2
  exit 1
fi

exec "$PYTHON" "$HERE/motion_controls.py" "$@"
