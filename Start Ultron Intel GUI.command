#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
VENV="$ROOT/.venv-mac-pilot"
if [[ ! -x "$VENV/bin/python" ]] || ! "$VENV/bin/python" -c 'import AppKit, Quartz, ApplicationServices' >/dev/null 2>&1; then
    bash "$ROOT/scripts/macos-intel.sh" doctor
fi
if ! "$VENV/bin/python" -c 'import tkinter' >/dev/null 2>&1; then
    echo "Tk is not installed in this Python. The Lite terminal interface is still available."
    exec bash "$ROOT/Start Ultron Intel.command"
fi
exec "$VENV/bin/python" "$ROOT/scripts/macos_gui.py" "$@"
