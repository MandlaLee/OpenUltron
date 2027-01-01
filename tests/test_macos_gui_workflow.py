"""Integration smoke test: real Tk event loop + loopback model, simulated AX actions.
No user settings, credentials or real desktop actions are used.
"""
import sys
import tempfile
import threading
import time
import tkinter as tk
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from test_macos_model_gui import MockServer
import macos_gui as gui

def wait(root,predicate,seconds=8):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        root.update()
        if predicate():return
        time.sleep(.04)
    raise AssertionError("GUI workflow timed out")

def main():
    http=ThreadingHTTPServer(("127.0.0.1",0),MockServer)
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    try:
        with tempfile.TemporaryDirectory() as directory:
            gui.STORE=Path(directory)
            root=tk.Tk()
            app=gui.App(root)
            app.endpoint.set(f"http://127.0.0.1:{http.server_port}/v1/chat/completions")
            app.model.set("test-model")
            app.chat_input.insert("1.0","Hello")
            app.send_chat()
            wait(root,lambda:not app.busy)
            assert app.history[-1]=={"role":"assistant","content":"Local test reply."},app.history
            print("GUI chat: model response rendered",flush=True)
            app.navigate("Pilot")
            app.app_name.set("Calculator")
            app.task.insert("1.0","Select two")
            actions=[]
            def fake_run(action,args):
                if action=="desktop_elements":
                    return {"page":{"window":"Calculator","elements":["#2 Button 2"]}}
                actions.append((action,args))
                return "Activated 2."
            with patch.object(gui.dc,"permission",return_value=True), \
                 patch.object(gui.dc,"run",side_effect=fake_run), \
                 patch.object(gui.dc,"escape_down",return_value=False), \
                 patch.object(gui.messagebox,"askyesno",return_value=True):
                app.start_pilot()
                wait(root,lambda:app.pending is not None)
                assert not actions,"Action must not run before approval"
                app.answer(True)
                wait(root,lambda:not app.busy)
                assert actions==[("desktop_click",{"app":"Calculator","id":2})],actions
                assert "Verified 2." in app.pilot_log.get("1.0","end")
                print("GUI Pilot: approved one action and observed a planner result",flush=True)
            app.close()
    finally:
        http.shutdown();http.server_close()

if __name__=="__main__":main()
