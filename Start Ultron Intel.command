#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
L="$ROOT/scripts/macos-intel.sh"
bash "$L" doctor || exit 1
while true; do
  printf '\nOpenUltron Intel • Pilot Lite\n1  Inspect an open app\n2  Activate a named control\n3  Run AI Pilot (configured model required)\n4  Exit\n'
  read -r -p "Choose: " choice || exit 0
  case "$choice" in
    1) read -r -p "Open app name: " app; bash "$L" inspect "$app" || true ;;
    2) read -r -p "Open app name: " app; read -r -p "Exact control name: " name
       payload="$(python3 -c 'import json,sys;print(json.dumps({"name":sys.argv[1]}))' "$name")"
       bash "$L" act "$app" desktop_click "$payload" || true ;;
    3) read -r -p "Open app name: " app; read -r -p "Task: " task
       bash "$L" pilot "$app" "$task" || true ;;
    4) exit 0 ;;
    *) printf 'Choose 1, 2, 3 or 4.\n' ;;
  esac
done
