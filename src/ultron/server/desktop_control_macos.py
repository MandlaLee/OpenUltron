"""Native, opt-in macOS Pilot backend (Monterey/Intel compatible).

No screen capture, AppleScript, shell commands, or private APIs. Accessibility
permission is required; a refused AX action never falls back to blind clicks.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any

try:
    import AppKit as NS
    import ApplicationServices as AX
    import Quartz as CG
except ImportError:
    NS = AX = CG = None

GLIDE = False
_SHOWN: dict[int, tuple[str, tuple[tuple, ...]]] = {}
_HWNDS: dict = {}

def HALT() -> bool:
    return False

def _tool(name, description, fields, required=()):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": fields, "required": list(required)}}}

S = {"type": "string"}
I = {"type": "integer"}
B = {"type": "boolean"}
TOOLS = [
    _tool("desktop_elements", "Read named accessibility controls in a macOS window. No screenshots.", {"app": S}),
    _tool("desktop_click", "Activate a unique named control or current numbered control via Accessibility.",
          {"app": S, "name": S, "id": I, "double": B, "right": B}),
    _tool("desktop_type", "Type into a verified non-secure focused text field.", {"app": S, "text": S, "field": S, "id": I}, ("text",)),
    _tool("desktop_keys", "Press macOS keys, e.g. cmd+t, esc, pageup. Some require approval.", {"app": S, "keys": S}, ("keys",)),
    _tool("desktop_scroll", "Page up/down in the active window.", {"app": S, "direction": S, "steps": I}, ("direction",)),
]
NAMES = {x["function"]["name"] for x in TOOLS}

_SECRET = re.compile(r"password|passcode|credential|keychain|security code|\b(?:pin|otp|cvv|cvc)\b|card number|seed phrase|recovery phrase", re.I)
_BLOCKED = re.compile(r"keychain|password|1password|bitwarden|keepass|system preferences|system settings|terminal|iterm|banking|apple pay|wallet", re.I)
_RISKY = re.compile(r"delete|remove|erase|install|uninstall|send|post|publish|submit|buy|pay|purchase|order|transfer|reset|restart|shutdown|allow|grant|accept|agree|close|sign out|log out|save|share|export|upload|download|checkout|confirm|authorize|connect|enable|disable|move|replace", re.I)
_SAFE_BUTTON = re.compile(r"^(?:[0-9]|[+\-×÷=.%]|clear|all clear|decimal|back|forward|next|previous|cancel|search|find|show|hide|expand|collapse|play|pause|stop|zoom in|zoom out)$", re.I)
_EDIT = {"AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"}
_ROLES = {"AXButton", "AXCheckBox", "AXRadioButton", "AXMenuItem", "AXPopUpButton", "AXTab", "AXLink", "AXRow", "AXCell", "AXOutline", "AXStaticText", "AXTextField", "AXTextArea", "AXComboBox", "AXSearchField", "AXSlider", "AXDisclosureTriangle", "AXMenuButton", "AXHeading"}
_NAMES = {"AXTextField":"Edit", "AXTextArea":"Edit", "AXStaticText":"Text", "AXSecureTextField":"Secure"}
_ALIAS = {"file explorer": "finder", "notepad": "textedit", "settings": "system preferences", "edge": "microsoft edge", "chrome": "google chrome"}

def available():
    return AX is not None and CG is not None and NS is not None

def permission():
    try:
        return available() and bool(AX.AXIsProcessTrusted())
    except Exception:
        return False

def cursor_pos():
    if not available():
        return (0, 0)
    p = CG.CGEventGetLocation(CG.CGEventCreate(None))
    return int(p.x), int(p.y)

def escape_down():
    if not available():
        return False
    return bool(CG.CGEventSourceKeyState(CG.kCGEventSourceStateCombinedSessionState, 53))

def _attr(el, name, default=None):
    if el is None:
        return default
    try:
        err, value = AX.AXUIElementCopyAttributeValue(el, name, None)
        return value if err == 0 and value is not None else default
    except Exception:
        return default

def _app(pid):
    return NS.NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))

def _front():
    a = NS.NSWorkspace.sharedWorkspace().frontmostApplication()
    return int(a.processIdentifier()) if a else 0

def _window(pid):
    app = AX.AXUIElementCreateApplication(pid)
    try:
        AX.AXUIElementSetMessagingTimeout(app, 0.5)
    except Exception:
        pass
    candidates = [_attr(app, "AXFocusedWindow"), _attr(app, "AXMainWindow")]
    candidates += list(_attr(app, "AXWindows", []) or [])
    # Some apps return an AXApplication/menu in place of an inactive window.
    # Never walk that tree (it can include the OS menu and recent items).
    for win in candidates:
        if win is not None and _attr(win, "AXRole") in ("AXWindow", "AXSheet"):
            return app, win
    return app, None

def _title(pid, win):
    a = _app(pid)
    name = str(a.localizedName() or "App") if a else "App"
    title = str(_attr(win, "AXTitle", "") or "")
    return f"{name} — {title}" if title and title != name else name

def app_window(app):
    if not permission():
        return None
    if not app:
        return _front() or None
    wanted = str(app).strip().casefold()
    wanted = _ALIAS.get(wanted, wanted)
    matches = []
    for a in NS.NSWorkspace.sharedWorkspace().runningApplications():
        pid = int(a.processIdentifier())
        name = str(a.localizedName() or "").casefold()
        if not name or not pid:
            continue
        if name == wanted:
            matches.append(pid)
            continue
        if wanted.startswith(name + " — "):
            _, w = _window(pid)
            if _title(pid, w).casefold() == wanted:
                matches.append(pid)
    return matches[0] if len(matches) == 1 else None

def _find_hwnd(want, alias, min_rank=1):
    return app_window(want) or app_window(alias)

def switch_to_tab(site):
    # Do not guess or reuse a tab without a verified accessibility target.
    return False

def focus(pid):
    if HALT() or not permission():
        return False
    if _front() == pid:
        return True
    a = _app(pid)
    if not a or not a.activateWithOptions_(NS.NSApplicationActivateIgnoringOtherApps):
        return False
    for _ in range(10):
        if _front() == pid:
            return True
        time.sleep(0.07)
    return False

@dataclass
class Element:
    ref: Any
    role: str
    name: str
    ident: str
    path: tuple[int, ...]
    secure: bool

    @property
    def signature(self):
        return (self.role, self.name, self.ident, self.path)

def _secret_element(el, role=""):
    sub = str(_attr(el, "AXSubrole", "") or "")
    label = " ".join(str(_attr(el, k, "") or "") for k in ("AXTitle", "AXDescription", "AXPlaceholderValue"))
    return bool("secure" in (role + sub).casefold() or _SECRET.search(label))

def _snapshot(win):
    """Bound the walk; never read editable values or send screenshots."""
    result, secure, complete = [], False, True
    todo = [(win, (), 0)]
    seen = 0
    deadline = time.monotonic() + 10.0
    while todo:
        if seen >= 450 or time.monotonic() > deadline:
            complete = False
            break
        el, path, depth = todo.pop()
        seen += 1
        role = str(_attr(el, "AXRole", ""))
        if not role:
            complete = False
            continue
        if role in {"AXMenuBar", "AXApplication", "AXSystemWide"}:
            continue
        is_secure = _secret_element(el, role)
        if is_secure:
            secure = True
            continue
        name = str(_attr(el, "AXTitle", "") or _attr(el, "AXDescription", "") or _attr(el, "AXPlaceholderValue", "") or "")
        if not name and role == "AXStaticText":
            value = _attr(el, "AXValue", "")
            name = value if isinstance(value, str) else ""
        if role in _ROLES and (name or role in _EDIT) and _attr(el, "AXEnabled", True):
            result.append(Element(el, role, name[:120] or "Unnamed text field",
                                  str(_attr(el, "AXIdentifier", "") or ""), path, False))
        if depth >= 18:
            complete = False
            continue
        children = _attr(el, "AXChildren", [])
        if children:
            for i in reversed(range(min(len(children), 80))):
                todo.append((children[i], path + (i,), depth + 1))
            if len(children) > 80:
                complete = False
    return result, secure, complete

def _session(app):
    if not permission():
        return "I can't access macOS Accessibility. Grant permission in System Preferences → Security & Privacy → Privacy → Accessibility, then restart Ultron."
    pid = app_window(app)
    if not pid:
        return "I can't find a unique open application."
    a, w = _window(pid)
    if w is None and app and focus(pid):
        time.sleep(0.2)
        a, w = _window(pid)
    if w is None:
        return "I can't see an accessible app window. Bring the app forward and try again."
    title = _title(pid, w)
    if _BLOCKED.search(title) or _SECRET.search(title):
        return "I can't automate this sensitive or system window."
    return pid, a, w, title

def _target(items, title, pid, args):
    if args.get("id") is not None:
        try:
            n = int(args["id"])
        except (TypeError, ValueError):
            return None
        stored = _SHOWN.get(pid)
        sigs = tuple(x.signature for x in items)
        if stored != (title, sigs) or not (1 <= n <= len(items)):
            return None
        return items[n - 1]
    target = str(args.get("name") or args.get("field") or "").casefold().strip()
    matches = [e for e in items if e.name.casefold() == target]
    return matches[0] if target and len(matches) == 1 else None

_KEYS = {"a":0,"s":1,"d":2,"f":3,"h":4,"g":5,"z":6,"x":7,"c":8,"v":9,"b":11,"q":12,"w":13,"e":14,"r":15,"y":16,"t":17,"1":18,"2":19,"3":20,"4":21,"6":22,"5":23,"=":24,"9":25,"7":26,"-":27,"8":28,"0":29,"]":30,"o":31,"u":32,"[":33,"i":34,"p":35,"enter":36,"l":37,"j":38,"'":39,"k":40,";":41,"\\":42,",":43,"/":44,"n":45,"m":46,".":47,"tab":48,"space":49,"backspace":51,"esc":53,"home":115,"pageup":116,"delete":117,"end":119,"pagedown":121,"left":123,"right":124,"down":125,"up":126}
_MODS = {"cmd": 1 << 20, "shift": 1 << 17, "ctrl": 1 << 18, "alt": 1 << 19}
_KEYALIAS = {"command":"cmd","meta":"cmd","win":"cmd","control":"ctrl","option":"alt","return":"enter","escape":"esc","del":"delete"}
_NAV = {"esc", "tab", "up", "down", "left", "right", "pageup", "pagedown", "home", "end"}

def _combo(value):
    parts = [_KEYALIAS.get(k, k) for k in str(value).lower().replace(" ", "").split("+")]
    if not parts or parts[-1] not in _KEYS or any(k not in _MODS for k in parts[:-1]) or len(set(parts[:-1])) != len(parts[:-1]):
        return None
    return "+".join(parts)

def _key(combo):
    if HALT():
        return False
    parts = combo.split("+")
    flags = sum(_MODS[m] for m in parts[:-1])
    for down in (True, False):
        event = CG.CGEventCreateKeyboardEvent(None, _KEYS[parts[-1]], down)
        CG.CGEventSetFlags(event, flags)
        CG.CGEventPost(CG.kCGHIDEventTap, event)
    return True

def _confirm(action, prompt, pid, title, extra):
    return {"confirm": prompt + " Say yes to continue, or cancel.",
            "action": action, "args": {"pid": pid, "window": title, **extra}}

def _activate(el):
    if HALT():
        return "I stopped before activating."
    try:
        err = AX.AXUIElementPerformAction(el.ref, "AXPress")
        if err == 0:
            return f"Activated “{el.name}”. Inspect the window to verify the result."
    except Exception:
        pass
    return "I couldn't activate that control through Accessibility."

def execute(action, args):
    """Revalidate a previously prepared action; never retarget by name alone."""
    if HALT() or not permission():
        return "I stopped or Accessibility permission is unavailable."
    try:
        pid = int(args["pid"])
    except (KeyError, ValueError, TypeError):
        return "I can't verify the approved target."
    # Confirmation is bound to the exact foreground window, not a new prompt.
    if not focus(pid):
        return "I can't focus the approved app. Inspect again."
    session = _session(args.get("window", ""))
    if isinstance(session, str) or session[0] != pid or session[3] != args.get("window"):
        return "I can't verify the approved window. Inspect again."
    _, a, w, title = session
    items, secure, complete = _snapshot(w)
    if secure or not complete:
        return "I can't rule out a sensitive or changed control; action stopped."
    if action == "click":
        sig = args.get("signature")
        match = [e for e in items if [e.role, e.name, e.ident, list(e.path)] == sig]
        return _activate(match[0]) if len(match) == 1 else "I can't verify the original control."
    if action == "keys":
        combo = _combo(args.get("keys", ""))
        if combo and not _secret_element(_attr(a, "AXFocusedUIElement")) and _key(combo):
            return f"Pressed {combo}."
    return "I couldn't execute the approved action."

def run(name, args, said=""):
    session = _session(args.get("app", ""))
    if isinstance(session, str):
        return session
    pid, a, w, title = session
    items, secure, complete = _snapshot(w)
    if secure:
        return "I can't inspect or automate a window containing a secure field."
    if name == "desktop_elements":
        if not complete:
            return "I can't safely inspect this entire window. Try a simpler window."
        _SHOWN[pid] = (title, tuple(e.signature for e in items))
        page = {"window": title, "elements": [
            f"#{i} {_NAMES.get(e.role, e.role.removeprefix('AX'))} {e.name}"
            for i, e in enumerate(items, 1)]}
        # Calculator exposes the result as AXValue on a named static display.
        # Read only numeric results, not editable fields or arbitrary values.
        if title == "Calculator":
            display = next((e for e in items if e.role == "AXStaticText" and e.name.casefold() == "main display"), None)
            if display:
                value = str(_attr(display.ref, "AXValue", "") or "")
                if re.fullmatch(r"[\d\s.,+\-−eE%]+", value):
                    page["text"] = ["Display is " + value]
        return {"page": page}
    if not complete:
        return "I can't rule out a sensitive field in this window."
    if HALT() or not focus(pid):
        return "I can't focus the requested window."
    # Focus can change the window; re-read and reject stale targets.
    a, w = _window(pid)
    if w is None or _title(pid, w) != title:
        return "I can't verify the same window after focusing. Inspect again."
    items, secure, complete = _snapshot(w)
    if secure or not complete:
        return "I can't rule out a sensitive field after focusing."
    if name == "desktop_click":
        if args.get("double") or args.get("right"):
            return "I can't safely perform double/right click in this version."
        e = _target(items, title, pid, args)
        if not e:
            return "I couldn't identify a unique current control. Inspect again."
        if e.role in {"AXStaticText", "AXHeading"}:
            return "I couldn't activate a read-only label."
        if _RISKY.search(e.name) or not _SAFE_BUTTON.fullmatch(e.name):
            return _confirm("click", f"I'm about to activate “{e.name}” in {title}.", pid, title,
                            {"signature": [e.role, e.name, e.ident, list(e.path)]})
        return _activate(e)
    if name == "desktop_keys":
        combo = _combo(args.get("keys", ""))
        if not combo:
            return "I can't recognize that shortcut."
        if combo in {"cmd+v", "ctrl+v", "cmd+space", "cmd+tab", "cmd+shift+3", "cmd+shift+4"}:
            return "I can't automate system switching, paste or screen capture."
        if combo not in _NAV:
            return _confirm("keys", f"I'm about to press {combo} in {title}.", pid, title, {"keys": combo})
        return f"Pressed {combo}." if _key(combo) else "I stopped."
    if name == "desktop_scroll":
        direction = args.get("direction")
        combo = {"up":"pageup", "down":"pagedown"}.get(direction)
        if not combo:
            return "I can't scroll in that direction."
        for _ in range(max(1, min(5, int(args.get("steps", 1))))):
            if not _key(combo):
                return "I stopped."
        return f"Scrolled {direction}."
    if name == "desktop_type":
        text = str(args.get("text", ""))
        if not text or len(text) > 1000 or any(ord(c) < 32 for c in text):
            return "I can't type empty, multiline, control-character or very long text."
        if args.get("id") is not None or args.get("field"):
            e = _target(items, title, pid, args)
            if not e or e.role not in _EDIT or _secret_element(e.ref, e.role):
                return "I can't verify that editable field."
            try:
                if AX.AXUIElementSetAttributeValue(e.ref, "AXFocused", True) != 0:
                    return "I couldn't focus that text field."
            except Exception:
                return "I couldn't focus that text field."
        field = _attr(a, "AXFocusedUIElement")
        role = str(_attr(field, "AXRole", ""))
        if role not in _EDIT or _secret_element(field, role):
            return "I can't verify a non-secure focused text field."
        # macOS Unicode events preserve non-ASCII text and avoid clipboard access.
        for char in text:
            if HALT() or _front() != pid or _secret_element(_attr(a, "AXFocusedUIElement")):
                return "I stopped typing because the target changed."
            if not bool(_attr(field, "AXFocused", False)):
                return "I stopped typing because focus changed."
            units = len(char.encode("utf-16-le")) // 2
            for down in (True, False):
                e = CG.CGEventCreateKeyboardEvent(None, 0, down)
                CG.CGEventKeyboardSetUnicodeString(e, units, char)
                CG.CGEventPost(CG.kCGHIDEventTap, e)
        return "Typed into the verified field. Inspect to verify."
    return "I can't perform this operation on macOS."
