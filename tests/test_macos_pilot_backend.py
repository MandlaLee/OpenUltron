"""Portable unit tests for the macOS backend safety/selection; no GUI needed."""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / "src/ultron/server/desktop_control_macos.py"
spec = importlib.util.spec_from_file_location("mac_test_backend", path)
dc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = dc
spec.loader.exec_module(dc)

class MacBackendTest(unittest.TestCase):
    def test_missing_permission(self):
        with patch.object(dc, "permission", return_value=False):
            self.assertIn("Accessibility", dc.run("desktop_elements", {}))
    def test_unique_names_and_stale_numbers(self):
        items = [dc.Element(None, "AXButton", "2", "", (0,), False),
                 dc.Element(None, "AXButton", "Send", "", (1,), False)]
        dc._SHOWN[1] = ("Calculator", tuple(e.signature for e in items))
        self.assertIs(dc._target(items, "Calculator", 1, {"id":1}), items[0])
        self.assertIsNone(dc._target(items[::-1], "Calculator", 1, {"id":1}))
        self.assertIsNone(dc._target(items + items[:1], "Calculator", 1, {"name":"2"}))
    def test_risky_click_requests_confirmation(self):
        item = dc.Element(None,"AXButton","Send","",(0,),False)
        with patch.object(dc,"_session",return_value=(1,None,None,"Mail")), \
             patch.object(dc,"_snapshot",return_value=([item],False,True)), \
             patch.object(dc,"focus",return_value=True), \
             patch.object(dc,"_window",return_value=(None,object())), \
             patch.object(dc,"_title",return_value="Mail"), \
             patch.object(dc,"_activate") as activate:
            result=dc.run("desktop_click",{"name":"Send"})
            self.assertEqual(result["action"],"click")
            activate.assert_not_called()
    def test_secure_and_incomplete(self):
        with patch.object(dc,"_session",return_value=(1,None,None,"App")), \
             patch.object(dc,"_snapshot",return_value=([],True,True)):
            self.assertIn("secure field",dc.run("desktop_elements",{}))
        with patch.object(dc,"_session",return_value=(1,None,None,"App")), \
             patch.object(dc,"_snapshot",return_value=([],False,False)):
            self.assertIn("safely inspect",dc.run("desktop_elements",{}))
    def test_shortcuts(self):
        self.assertEqual(dc._combo("command+w"),"cmd+w")
        self.assertIsNone(dc._combo("cmd+unknown"))
        self.assertIsNone(dc._combo("cmd+cmd+w"))
    def test_halt_prevents_execution(self):
        with patch.object(dc,"HALT",return_value=True):
            self.assertIn("stopped", dc.execute("click",{}))
    def test_window_rejects_application_root(self):
        fake_ax = type("AX", (), {"AXUIElementCreateApplication": staticmethod(lambda p: "app"),
                                  "AXUIElementSetMessagingTimeout": staticmethod(lambda *a: None)})
        def attr(el, key, default=None):
            return {"AXFocusedWindow":"not_window","AXMainWindow":"not_window",
                    "AXWindows":["not_window"],"AXRole":"AXApplication"}.get(key,default)
        with patch.object(dc,"AX",fake_ax), patch.object(dc,"_attr",side_effect=attr):
            self.assertEqual(dc._window(123), ("app",None))
    def test_stop_no_direct_secret(self):
        with patch.object(dc,"_attr",side_effect=lambda e,n,d=None: "AXSecureTextField" if n=="AXSubrole" else d):
            self.assertTrue(dc._secret_element(None,"AXTextField"))

if __name__ == "__main__":
    unittest.main()
