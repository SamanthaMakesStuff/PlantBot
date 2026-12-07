"""Settings from the web page: a fixed list, each value checked, keys write-only, the password needs the current one."""
import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from plantagent import config, settings  # noqa: E402
from plantagent.server import make_handler  # noqa: E402
from test_web import PASSWORD, Client, build  # noqa: E402

ENV = """# Which brain
BRAIN=anthropic
ANTHROPIC_API_KEY=sk-ant-secret-one
FALLBACK_BRAIN=
# a comment that must survive
WIKIPEDIA=on
DAILY_CALL_BUDGET=150
DAILY_CALL_BUDGET=200
"""


class SettingsFileTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / ".env"
        self.path.write_text(ENV, encoding="utf-8")

    def test_current_values_with_keys_only_as_saved(self):
        now = settings.current(self.path)
        fields = {f["key"]: f for f in now["fields"]}
        self.assertEqual(fields["DAILY_CALL_BUDGET"]["value"], "200")  # the last one wins, as at start-up
        self.assertEqual(fields["AWAKE_START_HOUR"]["value"], "8")  # a default when it isn't in the file
        self.assertTrue(fields["ANTHROPIC_API_KEY"]["saved"])
        self.assertFalse(fields["GEMINI_API_KEY"]["saved"])
        self.assertNotIn("sk-ant-secret-one", json.dumps(now))

    def test_writing_keeps_comments_and_changes_the_line_that_counts(self):
        changed = settings.write({"DAILY_CALL_BUDGET": "300", "WIKIPEDIA": "off", "AWAKE_START_HOUR": "7",
                                  "ANTHROPIC_API_KEY": ""}, self.path)
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("# a comment that must survive", text)
        self.assertIn("DAILY_CALL_BUDGET=150\nDAILY_CALL_BUDGET=300", text)
        self.assertIn("WIKIPEDIA=off", text)
        self.assertTrue(text.rstrip().endswith("AWAKE_START_HOUR=7"))
        self.assertIn("ANTHROPIC_API_KEY=sk-ant-secret-one", text)  # an empty key box keeps the key
        self.assertNotIn("ANTHROPIC_API_KEY", changed)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    def test_bad_values_are_refused_and_nothing_is_written(self):
        before = self.path.read_text(encoding="utf-8")
        for bad in ({"BRAIN": "openai"}, {"DAILY_CALL_BUDGET": "5"}, {"DAILY_CALL_BUDGET": "lots"},
                    {"WEB_PASSWORD": "sneaky123"}, {"DATA_DIR": "/etc"}, {"NTFY_TOPIC": "a\nBRAIN=ollama"},
                    {"ANTHROPIC_API_KEY": "two words"}, {"AWAKE_START_HOUR": "20", "AWAKE_END_HOUR": "8"},
                    {"DAILY_CALL_BUDGET": "300", "BRAIN": "nonsense"}):
            with self.assertRaises(settings.SettingsError, msg=str(bad)):
                settings.write(bad, self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_password_rules(self):
        for bad in ("short", " padded-password ", "two\nlines!!"):
            with self.assertRaises(settings.SettingsError):
                settings.set_password(bad, self.path)
        settings.set_password("a-new-password", self.path)
        self.assertIn("WEB_PASSWORD=a-new-password", self.path.read_text(encoding="utf-8"))

    def test_a_restart_reads_the_env_file_afresh(self):
        seen = {}
        with mock.patch.dict(os.environ, {"FROM_FILE": "old", "FROM_SYSTEM": "kept"}), \
                mock.patch.object(config, "LOADED", {"FROM_FILE"}), \
                mock.patch.object(os, "execve", lambda exe, args, env: seen.update(env=env, args=args)), \
                mock.patch.object(threading, "Timer", lambda delay, fn: mock.Mock(start=fn)):
            settings.restart()
        self.assertNotIn("FROM_FILE", seen["env"])
        self.assertEqual(seen["env"]["FROM_SYSTEM"], "kept")
        self.assertEqual(seen["args"][0], sys.executable)


class CoverageTests(unittest.TestCase):
    def test_every_setting_the_program_reads_is_on_the_page_or_left_off_on_purpose(self):
        import re
        root = Path(__file__).resolve().parent.parent
        read = set()
        for path in list((root / "plantagent").glob("*.py")) + list((root / "sensors").glob("*.py")) + \
                list((root / "art").rglob("*.py")) + [root / "serve.py", root / "run.py"]:
            text = path.read_text(encoding="utf-8")
            read |= set(re.findall(r"(?:_setting|feeling_setting|environ\.get|getenv|\bg)\(\s*['\"]([A-Z][A-Z0-9_]{2,})['\"]", text))
        missing = read - set(settings.FIELDS) - settings.NOT_ON_PAGE
        self.assertEqual(missing, set(), "add these to settings.FIELDS, or to NOT_ON_PAGE with a reason")
        example = (root / ".env.example").read_text(encoding="utf-8")
        listed = set(re.findall(r"^#? ?([A-Z][A-Z0-9_]+)=", example, re.M))
        self.assertEqual(listed - set(settings.FIELDS) - settings.NOT_ON_PAGE, set())

    def test_new_kinds_of_setting_are_checked(self):
        path = Path(tempfile.mkdtemp()) / ".env"
        settings.write({"ANTHROPIC_MODEL": "claude-sonnet-5-5", "OLLAMA_URL": "http://192.168.1.5:11434",
                        "FLOWERCARE_ADDRESS": "c4:7c:8d:6a:12:34", "SENSOR_MAX_AGE_MINUTES": ""}, path)
        text = path.read_text(encoding="utf-8")
        self.assertIn("ANTHROPIC_MODEL=claude-sonnet-5-5", text)
        self.assertIn("FLOWERCARE_ADDRESS=C4:7C:8D:6A:12:34", text)
        for bad in ({"ANTHROPIC_MODEL": "a model; rm -rf"}, {"NTFY_SERVER": "http://ntfy.sh"},
                    {"OLLAMA_URL": "file:///etc/passwd"}, {"FLOWERCARE_ADDRESS": "nearby"},
                    {"SOIL_DRY": "50", "SOIL_DRYING": "40"}, {"SENSOR_MAX_AGE_MINUTES": "3"}):
            with self.assertRaises(settings.SettingsError, msg=str(bad)):
                settings.write(bad, path)

    def test_rarely_changed_groups_come_last_and_folded(self):
        groups = settings.current(Path(tempfile.mkdtemp()) / ".env")["groups"]
        self.assertEqual(groups[0]["id"], "day")
        brain = next(g for g in groups if g["id"] == "brain")
        self.assertFalse(brain["open"])
        self.assertTrue(groups[0]["open"])


class SettingsWebTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / ".env"
        self.path.write_text(ENV, encoding="utf-8")
        p = mock.patch.dict(os.environ, {"PLANT_ENV_FILE": str(self.path)})
        p.start()
        self.addCleanup(p.stop)
        self.app = build()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.c = Client(self.server.server_address[1])
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def test_everything_needs_the_password(self):
        for method, path, body in (("GET", "/api/settings", None), ("POST", "/api/settings", {"values": {}}),
                                   ("POST", "/api/settings/password", {"current": PASSWORD, "new": "x" * 9}),
                                   ("POST", "/api/restart", {}), ("POST", "/api/settings/drawing", {})):
            self.assertEqual(self.c.call(method, path, body)[0], 401, path)

    def test_reading_and_saving(self):
        self.c.login()
        status, body, _ = self.c.call("GET", "/api/settings")
        self.assertEqual(status, 200)
        self.assertNotIn("sk-ant-secret-one", json.dumps(body))
        self.assertIn("drawing", body)
        self.assertEqual(self.c.call("POST", "/api/settings", {"values": {"BRAIN": "openai"}})[0], 400)
        self.assertEqual(self.c.call("POST", "/api/settings", {"values": "nope"})[0], 400)
        status, body, _ = self.c.call("POST", "/api/settings", {"values": {"WIKIPEDIA": "off",
                                                                          "GEMINI_API_KEY": "AIza-new-key"}})
        self.assertEqual(body["changed"], ["WIKIPEDIA", "GEMINI_API_KEY"])
        self.assertIn("GEMINI_API_KEY=AIza-new-key", self.path.read_text(encoding="utf-8"))
        logged = json.dumps(self.app.mem.activity(0, 50))
        self.assertIn("Gemini key", logged)
        self.assertNotIn("AIza-new-key", logged)  # the activity feed names what changed, never a key

    def test_changing_the_password(self):
        self.c.login()
        other = Client(self.server.server_address[1])
        other.login()
        self.assertEqual(self.c.call("POST", "/api/settings/password", {"current": "wrong-one", "new": "x" * 9})[0], 403)
        self.assertEqual(self.c.call("POST", "/api/settings/password", {"current": PASSWORD, "new": "short"})[0], 400)
        status, _, _ = self.c.call("POST", "/api/settings/password", {"current": PASSWORD, "new": "brand-new-pass"})
        self.assertEqual(status, 200)
        self.assertEqual(self.app.password, "brand-new-pass")
        self.assertEqual(self.c.call("GET", "/api/settings")[0], 200)  # this browser stays logged in
        self.assertEqual(other.call("GET", "/api/settings")[0], 401)  # others log in again
        self.assertIn("WEB_PASSWORD=brand-new-pass", self.path.read_text(encoding="utf-8"))

    def test_restart_and_drawing_setup(self):
        self.c.login()
        with mock.patch.object(settings, "restart") as restart:
            self.assertEqual(self.c.call("POST", "/api/restart", {})[0], 200)
            restart.assert_called_once()
        with mock.patch("plantagent.art.available", return_value=True):
            self.assertEqual(self.c.call("POST", "/api/settings/drawing", {})[1]["state"], "done")
        with mock.patch("plantagent.art.available", return_value=False), \
                mock.patch.object(settings, "setup_drawing", return_value=True) as setup:
            self.c.call("POST", "/api/settings/drawing", {})
            setup.assert_called_once()


if __name__ == "__main__":
    unittest.main()
