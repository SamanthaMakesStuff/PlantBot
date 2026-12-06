"""The first-time setup page: only from this computer, checked, and it never exposes the plant's page."""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from plantagent import settings, setup_page  # noqa: E402


class NeedsSetupTests(unittest.TestCase):
    def cfg(self, **kw):
        base = dict(web_password="long-enough", brain="anthropic", anthropic_key="sk-ant-x", gemini_key="")
        return SimpleNamespace(**{**base, **kw})

    def test_when_setup_is_needed(self):
        self.assertFalse(setup_page.needs_setup(self.cfg()))
        self.assertTrue(setup_page.needs_setup(self.cfg(web_password="")))
        self.assertTrue(setup_page.needs_setup(self.cfg(web_password="short")))
        self.assertTrue(setup_page.needs_setup(self.cfg(anthropic_key="")))
        self.assertTrue(setup_page.needs_setup(self.cfg(brain="gemini")))
        self.assertFalse(setup_page.needs_setup(self.cfg(brain="ollama", anthropic_key="")))

    def test_restarting_from_a_start_file_stops_with_code_3(self):
        with mock.patch.dict(os.environ, {"PLANTBOT_LAUNCHER": "1"}), \
                mock.patch.object(os, "_exit") as stop, mock.patch.object(os, "execve") as again, \
                mock.patch.object(threading, "Timer", lambda delay, fn: mock.Mock(start=fn)):
            settings.restart()
        self.assertEqual(stop.call_args.args, (3,))
        self.assertFalse(again.called)  # (checked this way so a failure never prints the environment)


class SetupPageTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.env = self.dir / ".env"
        p = mock.patch.dict(os.environ, {"PLANT_ENV_FILE": str(self.env)})
        p.start()
        self.addCleanup(p.stop)
        setup_page.start_env_file()
        self.saved = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0),
                                          setup_page.make_setup_handler("", lambda: self.saved.append(True)))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]

    def call(self, method, path, body=None, host=None, ctype="application/json"):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Host": host or f"localhost:{self.port}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode() if ctype == "application/json" else body
            headers["Content-Type"] = ctype
        conn.request(method, path, body=data, headers=headers)
        res = conn.getresponse()
        raw = res.read()
        conn.close()
        try:
            return res.status, json.loads(raw)
        except ValueError:
            return res.status, raw

    def test_it_starts_from_the_example_settings(self):
        self.assertIn("WIKIPEDIA=off", self.env.read_text(encoding="utf-8"))

    def test_the_page_and_its_questions(self):
        status, page = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Set up your plant", page)
        status, data = self.call("GET", "/api/setup")
        self.assertEqual((status, data["setup"], data["keys"]["anthropic"]), (200, True, False))
        self.assertEqual(self.call("GET", "/static/setup.js")[0], 200)
        self.assertEqual(self.call("GET", "/api/state")[0], 503)

    def test_only_from_this_computer_by_its_own_name(self):
        for host in ("evil.example", "evil.example:80", "192.168.1.5:8000"):
            self.assertEqual(self.call("GET", "/api/setup", host=host)[0], 403, host)
            self.assertEqual(self.call("POST", "/api/setup", {"brain": "ollama", "password": "x" * 9}, host=host)[0], 403)
        self.assertEqual(self.call("GET", "/api/setup", host=f"127.0.0.1:{self.port}")[0], 200)

    def test_the_plant_page_is_not_reachable_while_setting_up(self):
        for path in ("/api/settings", "/api/chat", "/api/memory", "/static/app.js"):
            self.assertEqual(self.call("GET", path)[0], 404, path)

    def test_bad_answers_are_refused_and_nothing_restarts(self):
        for body in ({"brain": "anthropic", "key": "", "password": "long-enough"},
                     {"brain": "anthropic", "key": "sk-ant-ok", "password": "short"},
                     {"brain": "skynet", "key": "x", "password": "long-enough"},
                     {"brain": "anthropic", "key": "two words", "password": "long-enough"},
                     "not an object"):
            self.assertEqual(self.call("POST", "/api/setup", body)[0], 400, str(body))
        self.assertEqual(self.call("POST", "/api/setup", b"brain=ollama", ctype="text/plain")[0], 400)
        self.assertEqual(self.saved, [])

    def test_a_good_answer_is_saved_and_restarts(self):
        status, _ = self.call("POST", "/api/setup", {"brain": "anthropic", "key": "sk-ant-abc123",
                                                     "password": "my-plant-pass", "wikipedia": True})
        self.assertEqual(status, 200)
        text = self.env.read_text(encoding="utf-8")
        for line in ("BRAIN=anthropic", "ANTHROPIC_API_KEY=sk-ant-abc123", "WEB_PASSWORD=my-plant-pass", "WIKIPEDIA=on"):
            self.assertIn(line, text)
        self.assertEqual(self.saved, [True])
        self.assertNotIn("sk-ant-abc123", json.dumps(self.call("GET", "/api/setup")[1]))  # never shown back
        self.assertTrue(self.call("GET", "/api/setup")[1]["keys"]["anthropic"])

    def test_ollama_needs_no_key(self):
        self.assertEqual(self.call("POST", "/api/setup", {"brain": "ollama", "password": "my-plant-pass"})[0], 200)
        self.assertIn("BRAIN=ollama", self.env.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
