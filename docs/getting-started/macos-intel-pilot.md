# OpenUltron Intel Mac Pilot — experimental port

This fork retains upstream OpenUltron and adds a native Accessibility backend for Intel macOS.
Target: x86_64, macOS Monterey 12.7, Python 3.11, 4 GB RAM. No Apple Silicon hardware or Apple Intelligence is required.

## Lightweight edition (recommended on 4 GB RAM)
From the fork's macos-intel branch:

    bash scripts/macos-intel.sh doctor

The script creates a dedicated virtual environment and installs only pinned macOS bindings.
It does not install Ollama, download models, start a network service, or change operating-system permissions.

Grant Accessibility manually to the terminal/Python host you actually use:
System Preferences > Security & Privacy > Privacy > Accessibility. Restart the host after granting access.
No Screen Recording permission is needed. Revoke Accessibility to disable automation.

Open Calculator manually, then inspect and activate a named control:

    bash scripts/macos-intel.sh inspect Calculator
    bash scripts/macos-intel.sh act Calculator desktop_click '{"name":"2"}'

With an OpenAI-compatible chat-completions endpoint configured by you, optional AI-assisted operation is available:

    export ULTRON_MODEL_URL='https://YOUR_PROVIDER/v1/chat/completions'
    export ULTRON_MODEL_NAME='YOUR_MODEL'
    # Set ULTRON_MODEL_KEY in your private environment only if your provider requires it.
    bash scripts/macos-intel.sh pilot Calculator "Add 12 and 30"

The lightweight planner asks before sharing accessibility labels with the selected model endpoint and before each generated action.
No model provider is enabled by default. An external provider may receive your task and visible labels: do not use sensitive windows.

## Full upstream interface
The upstream web/desktop UI and server are retained. Install them using the upstream instructions if your hardware can support the dependencies.
Install this fork's pinned macOS bindings in the same Python environment that runs Ultron, then start the upstream backend with
ULTRON_ENABLE_MAC_PILOT=1. The existing Pilot mode uses the macOS backend and the original approval workflow.
ULTRON_DISABLE_DESKTOP_CONTROL=1 overrides that opt-in.

## Scope / known limits
- Native Accessibility inspection and AXPress activation, verified text entry, key events and paging.
- No screen capture, visual point/drag, right/double clicks, Windows cursor overlay, arbitrary shell commands or silent permission changes.
- Unlabeled/ambiguous, secure, blocked or incomplete Accessibility trees fail closed. Browsers and custom-drawn apps may expose incomplete trees.
- Risky or unfamiliar controls and non-navigation shortcuts require confirmation. The lite planner requires confirmation at every step.
- The port has no signed/notarized macOS app bundle, and does not claim parity with Windows voice/HUD features.
- No model or provider has been chosen for you. Full upstream dependencies can be demanding on 4 GB RAM; this lite launcher is deliberately separate.
- Upstream Windows implementation remains in desktop_control_windows.py and is selected by the compatibility module.
- Live automation needs a real graphical macOS login and explicit Accessibility authorization.

See LICENSE and NOTICE for upstream Apache-2.0 attribution.

## Launch from Finder
Double-click Start Ultron Intel.command from the repository, or run it in Terminal. The menu supports inspection, named controls and the optional AI planner.

Native smoke test on an actual Intel MacBook Air running macOS 12.7.6: Accessibility inspection succeeded, and the backend activated Calculator controls to compute 12 + 30. The real AX display returned 42. Eight portable safety tests also passed on that machine. The full voice/HUD and model-guided workflow have not been verified.

If macOS reports an application-level menu instead of a real window, Pilot refuses to inspect it. Bring the target window forward manually and retry. The native test succeeded with Calculator open in its normal window; background or windowless access is not guaranteed.
