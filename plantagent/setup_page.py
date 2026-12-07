"""The first-time setup page: shown instead of the plant's page when PlantBot has no key or password yet.

A beginner never has to open the .env file: they choose a brain, paste its key and choose a password here, and
PlantBot restarts with them (the plant is born on that first real start). For safety the page only works from the
computer PlantBot is running on: the server listens only on 127.0.0.1 while setting up, and every request must come
from there and name localhost as its host (so a web page elsewhere can't reach it by pointing a name at this
computer). It can only set the brain, the matching key, the password and Wikipedia. Standard library only."""
from __future__ import annotations

import json
import shutil
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse

from . import config, settings
from .server import CSP, MAX_BODY, WEB_DIR

LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}
FILES = {"/": ("setup.html", "text/html; charset=utf-8"), "/index.html": ("setup.html", "text/html; charset=utf-8"),
         "/static/setup.js": ("setup.js", "application/javascript; charset=utf-8"),
         "/static/style.css": ("style.css", "text/css; charset=utf-8")}


def needs_setup(cfg) -> bool:
    """True when PlantBot can't start properly yet: no password, or no key for the brain it's set to use."""
    if not cfg.web_password or len(cfg.web_password) < 8:
        return True
    return (cfg.brain == "anthropic" and not cfg.anthropic_key) or (cfg.brain == "gemini" and not cfg.gemini_key)


def start_env_file() -> None:
    """A first setup starts from the example file, so every other setting keeps its sensible default and comment."""
    path = settings.env_path()
    example = config.ROOT / ".env.example"
    if not path.exists() and example.exists():
        shutil.copyfile(example, path)


def save(data: dict) -> None:
    """Checks and saves what the setup page sent. Raises settings.SettingsError with a message for the page."""
    if not isinstance(data, dict):
        raise settings.SettingsError("Fill in the form and try again.")
    brain = str(data.get("brain", ""))
    settings.check("BRAIN", brain)
    key = str(data.get("key", "")).strip()
    values = {"BRAIN": brain, "WIKIPEDIA": "on" if data.get("wikipedia") else "off"}
    if brain in ("anthropic", "gemini"):
        name = "ANTHROPIC_API_KEY" if brain == "anthropic" else "GEMINI_API_KEY"
        saved = {f["key"]: f.get("saved") for f in settings.current()["fields"]}
        if not key and not saved.get(name):
            raise settings.SettingsError("Paste your key first. Step 4 of the instructions shows where to get one.")
        if key:
            values[name] = key
    settings.write(values)  # every value is checked before anything is written
    settings.set_password(str(data.get("password", "")))


def make_setup_handler(problem: str, on_saved):
    """problem: why setup is showing (shown on the page). on_saved(): called after a good save (restarts)."""

    class Handler(BaseHTTPRequestHandler):
        server_version = "PlantBot"
        sys_version = ""

        def log_message(self, *args):
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj) -> None:
            self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

        def _local(self) -> bool:
            host = (self.headers.get("Host", "") or "").strip().lower()
            host = host[:host.find("]") + 1] if host.startswith("[") else host.split(":")[0]
            return self.client_address[0] in ("127.0.0.1", "::1") and host.lower() in LOCAL_HOSTS

        def do_GET(self) -> None:
            if not self._local():
                return self._json(403, {"message": "Finish setting up on the computer PlantBot runs on."})
            path = urlparse(self.path).path
            if path in FILES:
                name, ctype = FILES[path]
                try:
                    return self._send(200, (WEB_DIR / name).read_bytes(), ctype)
                except OSError:
                    return self._json(404, {"message": "Not found."})
            if path == "/api/setup":
                fields = {f["key"]: f for f in settings.current()["fields"]}
                return self._json(200, {"setup": True, "problem": problem,
                                        "keys": {"anthropic": fields["ANTHROPIC_API_KEY"]["saved"],
                                                 "gemini": fields["GEMINI_API_KEY"]["saved"]},
                                        "brain": fields["BRAIN"]["value"]})
            if path == "/api/state":  # what the page polls while restarting
                return self._json(503, {"message": "PlantBot is still being set up."})
            return self._json(404, {"message": "Not found."})

        def do_POST(self) -> None:
            if not self._local():
                return self._json(403, {"message": "Finish setting up on the computer PlantBot runs on."})
            if urlparse(self.path).path != "/api/setup":
                return self._json(404, {"message": "Not found."})
            if "application/json" not in self.headers.get("Content-Type", ""):
                return self._json(400, {"message": "Send JSON."})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length > MAX_BODY:
                return self._json(400, {"message": "Request too large."})
            try:
                save(json.loads(self.rfile.read(length) or b"{}"))
            except (ValueError, json.JSONDecodeError) as e:
                return self._json(400, {"message": str(e) or "Fill in the form and try again."})
            self._json(200, {"message": "Saved. Your plant is waking up."})
            on_saved()

    return Handler
