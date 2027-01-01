#!/bin/bash
# Build an actual Finder .app, preserving previous launchers.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$HOME/Desktop/OpenUltron Intel.app"
REPLACE=0
while [[ $# -gt 0 ]]; do
    case "$1" in
      --output) APP="$2"; shift 2 ;;
      --replace) REPLACE=1; shift ;;
      *) echo "Usage: bash scripts/build-macos-intel-launcher.sh [--output /path/to/name.app] [--replace]"; exit 2 ;;
    esac
done
ICON="$ROOT/frontend/src-tauri/icons/icon.icns"
[[ -f "$ICON" ]] || ICON="$ROOT/assets/Ultron.icns"
[[ -f "$ICON" ]] || { echo "Original Ultron ICNS not found."; exit 1; }
[[ -f "$ROOT/scripts/macos_gui.py" ]] || { echo "GUI source missing."; exit 1; }
if [[ -e "$APP" && "$REPLACE" != 1 ]]; then echo "App exists. Use --replace to preserve it in the launcher backup folder and install the update."; exit 1; fi
STAGE="$(mktemp -d "$ROOT/.gui-app.XXXXXX")"
BUNDLE="$STAGE/OpenUltron Intel.app"
mkdir -p "$BUNDLE/Contents/MacOS" "$BUNDLE/Contents/Resources"
cp "$ICON" "$BUNDLE/Contents/Resources/Ultron.icns"
printf '%s\n' "$ROOT" > "$BUNDLE/Contents/Resources/install-root"
cat > "$BUNDLE/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>OpenUltron Intel</string>
<key>CFBundleDisplayName</key><string>OpenUltron Intel</string>
<key>CFBundleIdentifier</key><string>com.mandlalee.openultron.intel.launcher</string>
<key>CFBundleExecutable</key><string>OpenUltronIntel</string>
<key>CFBundleIconFile</key><string>Ultron.icns</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>0.2.0</string>
<key>CFBundleVersion</key><string>2</string>
<key>LSMinimumSystemVersion</key><string>12.0</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
cat > "$BUNDLE/Contents/MacOS/OpenUltronIntel" <<'LAUNCH'
#!/bin/bash
set -e
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
IFS= read -r ROOT < "$RES/install-root"
PY="$ROOT/.venv-mac-pilot/bin/python"
if [[ -x "$PY" && -f "$ROOT/scripts/macos_gui.py" ]]; then
    cd "$ROOT"
    exec "$PY" "$ROOT/scripts/macos_gui.py"
fi
if [[ -f "$ROOT/Start Ultron Intel GUI.command" ]]; then
    exec /usr/bin/open -a Terminal "$ROOT/Start Ultron Intel GUI.command"
fi
/usr/bin/osascript -e 'display alert "OpenUltron Intel" message "The installation folder is missing. Restore the project before launching." as critical'
exit 1
LAUNCH
chmod +x "$BUNDLE/Contents/MacOS/OpenUltronIntel"
/usr/bin/plutil -lint "$BUNDLE/Contents/Info.plist"
/usr/bin/codesign --force --sign - "$BUNDLE"
/usr/bin/codesign --verify --verbose=2 "$BUNDLE"
if [[ -e "$APP" ]]; then
    mkdir -p "$ROOT/Launcher backups"
    BACKUP="$ROOT/Launcher backups/OpenUltron Intel-$(date +%Y%m%d-%H%M%S).app"
    [[ ! -e "$BACKUP" ]] || { echo "Backup path collision; no replacement performed."; exit 1; }
    mv "$APP" "$BACKUP"
fi
if ! mv "$BUNDLE" "$APP"; then
    [[ -z "${BACKUP:-}" ]] || mv "$BACKUP" "$APP"
    exit 1
fi
rmdir "$STAGE"
echo "GUI launcher: $APP"
