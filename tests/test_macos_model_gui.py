"""Unit and loopback integration checks for the Intel GUI model adapter."""
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from macos_model import ModelConfig,ModelError,chat,list_models,parse_step,plan,safe_automatic_step

class MockServer(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path=="/v1/models":
            self.send_response(200);self.end_headers();self.wfile.write(b'{"data":[{"id":"test-model"}]}')
        else:
            self.send_response(404);self.end_headers()
    def do_POST(self):
        n=int(self.headers["Content-Length"])
        payload=json.loads(self.rfile.read(n))
        self.server.last=payload
        if self.path=="/redirect/chat/completions":
            self.send_response(302);self.send_header("Location","http://example.invalid/");self.end_headers();return
        if "Pilot planner" in payload["messages"][0]["content"]:
            obs=json.loads(payload["messages"][-1]["content"])
            content=json.dumps({"action":"done","args":{"message":"Verified 2."}} if obs["previous_actions"]
                               else {"action":"desktop_click","args":{"id":2}})
        else:content="Local test reply."
        self.send_response(200);self.end_headers()
        self.wfile.write(json.dumps({"choices":[{"message":{"content":content}}]}).encode())

class ModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http=ThreadingHTTPServer(("127.0.0.1",0),MockServer)
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
        cls.base="http://127.0.0.1:"+str(cls.http.server_port)
        cls.cfg=ModelConfig(cls.base+"/v1/chat/completions","test-model")
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close()
    def test_local_list(self):
        self.assertEqual(list_models(self.cfg),["test-model"])
    def test_chat(self):
        self.assertEqual(chat(self.cfg,[],"Hello"),"Local test reply.")
    def test_plan(self):
        self.assertEqual(plan(self.cfg,"click two",{"page":{"elements":["#2 Button 2"]}},[]),("desktop_click",{"id":2}))
    def test_bad_url(self):
        for u in ["http://example.org/v1/chat/completions","file:///etc/passwd","https://user:pass@provider.com/v1/chat/completions","https://provider.test/v1/chat/completions?token=secret"]:
            with self.assertRaises(ModelError):ModelConfig(u,"model").validate()
    def test_redirect(self):
        with self.assertRaises(ModelError):
            chat(ModelConfig(self.base+"/redirect/chat/completions","test-model"),[],"Hello")
    def test_invalid_actions(self):
        for a in [{"action":"shell","args":{"cmd":"ls"}},{"action":"desktop_click","args":{"name":"Send","app":"Mail"}},{"action":"desktop_click","args":{"id":True}},{"action":"desktop_type","args":{"text":"a"*1001}}]:
            with self.assertRaises(ModelError):parse_step(json.dumps(a))
    def test_valid_done(self):
        self.assertEqual(parse_step('{"action":"done","args":{"message":"Verified"}}'),("done",{"message":"Verified"}))
    def test_no_model(self):
        with self.assertRaises(ModelError):ModelConfig(self.base+"/v1/chat/completions","").validate()
    def test_automatic_requires_verified_calculator_button(self):
        page={"page":{"window":"Calculator","elements":["#2 Button 2","#3 Button Send"]}}
        self.assertTrue(safe_automatic_step("Calculator","desktop_click",{"id":2},page))
        self.assertFalse(safe_automatic_step("Calculator","desktop_click",{"id":3},page))
        self.assertFalse(safe_automatic_step("Mail","desktop_click",{"id":2},page))
        self.assertFalse(safe_automatic_step("Calculator","desktop_type",{"text":"2"},page))
    def test_read_only_planner(self):
        with self.assertRaises(ModelError):parse_step('{"action":"open_website","args":{"url":"https://example.com"}}')

if __name__=="__main__":unittest.main()
