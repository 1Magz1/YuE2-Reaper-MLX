"""Contract tests: synthetic HTTP responses only, no model or music generation."""
import contextlib
import http.server
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import bridge
import localization

ID = "a" * 32

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, data, code=200):
        b = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))) or b"{}")

    def do_GET(self):
        s = self.server
        if self.path == "/api/status":
            self.respond({"engine":{}, "memory":{"min_memory_budget_gib":6,"max_memory_budget_gib":12,"memory_budget_gib":8,"low_memory_effective":True}, "models":{"present":True}, "queue":{"running":None,"queued":0},"presets":[],"version":"mock"})
        elif self.path == f"/api/jobs/{ID}":
            self.respond({"job":{"id":ID,"status":"cancelled" if s.cancelled else "done","timing":{"audio_seconds":1},"seed":42}})
        elif self.path == f"/api/songs/{ID}/audio.flac":
            # A header sentinel, not an audio recording; validates download path only.
            b = b"fLaC"+bytes(40)
            self.send_response(200)
            self.send_header("Content-Type","audio/flac")
            self.send_header("Content-Length",str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        else:
            self.respond({"error":{"message":"missing"}},404)

    def do_PUT(self):
        self.server.settings = self.body()
        self.respond(dict(self.server.settings,low_memory_effective=self.server.effective))

    def do_POST(self):
        if self.path == "/api/jobs":
            self.server.payload=self.body()
            self.respond({"job":{"id":ID,"status":"queued"}},201)
        elif self.path == f"/api/jobs/{ID}/cancel":
            self.server.cancelled=True
            self.respond({"job":{"id":ID,"status":"cancelled"}},202)
        else:
            self.respond({"error":{"message":"missing"}},404)

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.folder=Path(self.temp.name)/"req"
        self.folder.mkdir()
        self.server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.server.cancelled=False
        self.server.effective=True
        self.server.payload=None
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.stack=contextlib.ExitStack()
        self.stack.enter_context(patch.object(bridge,"BASE",f"http://127.0.0.1:{self.server.server_port}"))
        self.stack.enter_context(patch.object(bridge,"MEDIA",Path(self.temp.name)/"media"))
        self.stack.enter_context(patch.object(bridge.time,"sleep",lambda _:None))
        for k,v in dict(style="darksynth",lyrics="[Intro]",title="Test",preset="fast",cot="full",budget="8",low="on",seed="42",job=ID).items():
            (self.folder/(k+".txt")).write_text(v)

    def tearDown(self):
        self.stack.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def state(self):
        return (self.folder/"state.txt").read_text()

    def test_check(self):
        bridge.run(self.folder,"check")
        self.assertIn("state=checked",self.state())

    def test_generate_poll_download(self):
        bridge.run(self.folder,"generate")
        self.assertIn("state=done",self.state())
        self.assertTrue((bridge.MEDIA/f"YuE2_{ID}.flac").exists())
        self.assertEqual(self.server.settings,{"memory_budget_gib":8.0,"low_memory":"on"})
        self.assertEqual(self.server.payload["preset"],"fast")
        self.assertEqual(self.server.payload["params"]["seed"],42)

    def test_recover(self):
        bridge.run(self.folder,"recover")
        self.assertIn("state=done",self.state())

    def test_cancel_before_submission(self):
        (self.folder/"cancel").touch()
        bridge.run(self.folder,"generate")
        self.assertIn("state=cancelled",self.state())
        self.assertIsNone(self.server.payload)

    def test_cancel_queued(self):
        # Recover an already queued job, then exercise the cancel endpoint.
        original = bridge.request
        first=True
        def get_queued(path,*args,**kwargs):
            nonlocal first
            if path==f"/api/jobs/{ID}" and first:
                first=False
                return {"job":{"id":ID,"status":"queued"}}
            return original(path,*args,**kwargs)
        (self.folder/"cancel").touch()
        with patch.object(bridge,"request",get_queued):
            bridge.run(self.folder,"recover")
        self.assertTrue(self.server.cancelled)
        self.assertIn("state=cancelled",self.state())

    def test_low_memory_confirmation(self):
        self.server.effective=False
        with self.assertRaisesRegex(RuntimeError,"Low Memory not effective"):
            bridge.run(self.folder,"generate")
        self.assertIsNone(self.server.payload)

    def test_budget_cap(self):
        (self.folder/"budget.txt").write_text("16")
        with self.assertRaisesRegex(RuntimeError,"outside"):
            bridge.run(self.folder,"generate")
        self.assertIsNone(self.server.payload)

    def test_russian_check_message(self):
        self.addCleanup(localization.set_language,"en")
        (self.folder/"lang.txt").write_text("ru",encoding="utf-8")
        bridge.run(self.folder,"check")
        state=self.state()
        self.assertIn("state=checked",state)
        self.assertIn("message=API Studio доступно; модели на месте",state)

    def test_russian_error_from_request_language(self):
        self.addCleanup(localization.set_language,"en")
        (self.folder/"lang.txt").write_text("ru",encoding="utf-8")
        self.server.effective=False
        with self.assertRaisesRegex(RuntimeError,"Low Memory не действует"):
            bridge.run(self.folder,"generate")
        self.assertIsNone(self.server.payload)

    def test_language_switch_while_job_active(self):
        self.addCleanup(localization.set_language,"en")
        (self.folder/"lang.txt").write_text("en",encoding="utf-8")
        original=bridge.request
        polls={"n":0}
        def poll(path,*args,**kwargs):
            if path==f"/api/jobs/{ID}":
                polls["n"]+=1
                if polls["n"]==1:
                    return {"job":{"id":ID,"status":"queued"}}
                if polls["n"]==2:
                    (self.folder/"lang.txt").write_text("ru",encoding="utf-8")
                    return {"job":{"id":ID,"status":"running","progress":{"label":"Planning score"}}}
                return {"job":{"id":ID,"status":"done","timing":{"audio_seconds":1}}}
            return original(path,*args,**kwargs)
        writes=[]
        real_write=bridge.write_state
        def recording(folder,state,message="",**fields):
            writes.append((state,message))
            return real_write(folder,state,message,**fields)
        with patch.object(bridge,"request",poll), patch.object(bridge,"write_state",recording):
            bridge.run(self.folder,"recover")
        self.assertIn(("queued","queued"),writes)
        self.assertIn(("running","Планирование партитуры"),writes)
        self.assertIn(("done","Экспорт готов"),writes)
        self.assertIn("state=done",self.state())

if __name__=="__main__":
    unittest.main(verbosity=2)
