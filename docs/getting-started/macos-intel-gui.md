# Intel desktop UI (0.2 alpha)

The macOS Intel branch now includes a lightweight graphical assistant for the Monterey Intel target. The prior terminal Pilot remains available.

## Start
From a checked-out macos-intel branch, first run:

    bash scripts/macos-intel.sh doctor
    bash "Start Ultron Intel GUI.command"

Python 3.11 with Tk 8.6 is recommended. No Electron, local model downloads, Rust builds, or running web server are needed for this edition.

Build the Finder launcher using the original project icon:

    bash scripts/build-macos-intel-launcher.sh

Use --replace only if you want to replace an existing launcher; the old app is backed up in the project. The resulting app is locally ad-hoc signed, not distributed/notarized.

## Chat & model configuration
In Model settings, choose an OpenAI-compatible endpoint. Presets exist for OpenAI, OpenRouter, and local Ollama; custom HTTPS endpoints are supported. Enter the model ID and an API key if your provider requires it. Load model list to request models from the selected endpoint. Model API usage is separate from a ChatGPT subscription.

No provider or key is configured automatically. API keys remain in memory and are not saved. The endpoint and model ID can be stored locally, and conversation saving is opt-in. Chat does not execute desktop actions.

## Pilot
Select a running app and inspect the available accessibility labels. Manual actions accept names or recent IDs. For model-assisted tasks, enter a request and start AI Pilot. You must acknowledge the endpoint data sharing notice before sending any task/labels. By default each of up to 12 proposed steps requires your approval; optionally, verified simple Calculator buttons run automatically for that session. Other actions still require approval, and risky controls may trigger a second backend confirmation. Press Escape twice to stop Pilot while another application is in front. Stop cancels pending actions and discards a pending model reply. A network request already in flight may take up to 40 seconds to return.

Do not inspect sensitive windows. macOS Accessibility permission may need to be granted separately to the GUI host. Unknown windows, incomplete trees and secure fields still fail closed. Visual screenshot control, drag-and-drop, voice activation and unrestricted background automation are not present in this release.

## Tests
The Mac backend's eight unit tests and the model adapter's ten unit/loopback integration tests run with Python's standard unittest. GUI smoke test opens and navigates the three pages, then exits:

    .venv-mac-pilot/bin/python tests/test_macos_pilot_backend.py
    .venv-mac-pilot/bin/python tests/test_macos_model_gui.py
    .venv-mac-pilot/bin/python scripts/macos_gui.py --smoke-test
    .venv-mac-pilot/bin/python tests/test_macos_gui_workflow.py

The local test provider validates the HTTP request/response workflow without a real cloud key. Real provider access and model-guided app control require user configuration and additional live testing.

The real Tk/window test renders a chat reply from an ephemeral local mock server, validates an AI Pilot step awaiting GUI approval, and checks the next planner response. The AX action in that particular test is simulated; no live provider credentials are used. All 18 unit tests and both GUI checks passed on an Intel MacBook Air running Monterey 12.7.6.
