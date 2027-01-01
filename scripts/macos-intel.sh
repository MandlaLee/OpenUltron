#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [[ "$(uname -s)" != Darwin ]]; then echo "This launcher is for macOS."; exit 1; fi
PYTHON="${ULTRON_PYTHON:-python3}"

"$PYTHON" -c 'import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else "Python 3.11–3.13 required")'
VENV="$ROOT/.venv-mac-pilot"
if [[ ! -x "$VENV/bin/python" ]]; then "$PYTHON" -m venv "$VENV"; fi
if ! "$VENV/bin/python" -c 'import Quartz, AppKit, ApplicationServices' >/dev/null 2>&1; then
  "$VENV/bin/python" -m pip install --disable-pip-version-check -r "$ROOT/scripts/macos-intel-requirements.txt"
fi
exec "$VENV/bin/python" "$ROOT/scripts/macos_intel.py" "$@"
