"""Select the native desktop backend without changing the public module API."""
import sys

if sys.platform == "darwin":
    from ultron.server import desktop_control_macos as _backend
else:
    from ultron.server import desktop_control_windows as _backend

# Preserve mutable globals (HALT, GLIDE, CURSOR) and existing import paths.
sys.modules[__name__] = _backend
