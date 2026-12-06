"""A small private web server: chat with the plant and watch its life.

Standard library only. Everything except the login page needs the password.
"""
from __future__ import annotations

import base64
import binascii
import hmac
import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import art, settings
from .artist import WORKSHOP_SETS
from .brains import BrainError, BudgetExceeded
from .feelings import BIG
from .documents import check_picture, extract_document, is_picture
from .pictures import marker
from .senses import soil_history, soil_summary

WEB_DIR = Path(__file__).with_name("web")
STATIC = {"style.css": "text/css; charset=utf-8", "app.js": "application/javascript; charset=utf-8"}
MAX_BODY = 20_000
MAX_UPLOAD_BODY = 101_000_000  # a 75 MB file grows by a third when sent as base64
MAX_CHAT_CHARS = 2000
COOKIE = "session"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


class App:
    """Everything the request handlers share."""

    def __init__(self, agent, memory, router, password: str) -> None:
        self.agent, self.mem, self.router = agent, memory, router
        self.password = password
        self.lock = threading.RLock()  # anything that talks to the brain takes this
        self.sessions: set = set()
        self.fails: list = []
        self.last_chat = 0.0
        self.scheduler = None

    def check_password(self, attempt: str):
        """True/False, or None if too many wrong attempts recently."""
        now = time.time()
        self.fails = [t for t in self.fails if now - t < 300]
        if len(self.fails) >= 8:
            return None
        ok = hmac.compare_digest(attempt.encode("utf-8"), self.password.encode("utf-8"))
        if not ok:
            self.fails.append(now)
            time.sleep(0.4)
        return ok

    def about(self) -> dict:
        """Who they are: what they chose at birth, and what they have changed about themselves since."""
        p, born = self.agent.persona, self.mem.load_baseline()
        keep = ("name", "variety", "born", "personality", "voice", "why_this_plant", "likes", "fears", "first_words")
        changeable = ("mood", "interests", "goals", "voice_notes")
        grown = ("personality", "voice", "likes", "fears")  # what their nightly reflection can update
        return {**{k: p.get(k, "") for k in keep},
                "now": {k: p.get(k, "") for k in changeable},
                "at_birth": {k: born.get(k, "") for k in changeable + grown}}

    def state(self) -> dict:
        p = self.agent.persona
        u = self.router.usage.snapshot()
        sched = self.scheduler.status() if self.scheduler else {"night": False, "next_thought_in_minutes": None}
        return {
            "name": p["name"], "variety": p["variety"], "born": p["born"], "mood": p.get("mood", ""),
            "interests": p.get("interests", ""), "goals": p.get("goals", ""),
            "calls": u["calls"], "tokens": u["tokens"],
            "call_budget": self.router.call_budget, "token_budget": self.router.token_budget,
            "brain": getattr(self.router.primary, "name", "?"),
            "last_brain_error": self.router.last_error,
            "soil": soil_summary(self.mem.dir),
            "feelings": self.agent.feelings.summary(),
            **sched,
        }


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "PlantWeb"

        def log_message(self, *args):  # keep the terminal quiet
            pass

        # ---------------------------------------------------------- helpers
        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj, extra: dict | None = None) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8", extra)

        def _file(self, name: str, ctype: str) -> None:
            try:
                self._send(200, (WEB_DIR / name).read_bytes(), ctype)
            except OSError:
                self._json(404, {"message": "Not found."})

        def _token(self) -> str:
            for part in self.headers.get("Cookie", "").split(";"):
                key, _, value = part.strip().partition("=")
                if key == COOKIE:
                    return value
            return ""

        def _authed(self) -> bool:
            token = self._token()
            return bool(token) and token in app.sessions

        def _read_json(self, limit: int = MAX_BODY) -> dict:
            if "application/json" not in self.headers.get("Content-Type", ""):
                raise ValueError("Send JSON.")
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length > limit:
                raise ValueError("Request too large.")
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object.")
            return data

        def _brain_call(self, fn):
            """Runs something that uses the brain, turning failures into friendly JSON."""
            try:
                with app.lock:
                    return fn()
            except BudgetExceeded:
                self._json(429, {"message": "Resting. Today's call budget is used up and no fallback brain is set. "
                                            "Add FALLBACK_BRAIN=ollama to .env, raise DAILY_CALL_BUDGET, or try tomorrow."})
            except BrainError as e:
                app.mem.log("error", f"Brain problem: {e}")
                self._json(502, {"message": f"Couldn't reach the brain: {e}"})
            return None

        # ------------------------------------------------------------- GET
        def do_GET(self) -> None:
            url = urlparse(self.path)
            path, query = url.path, parse_qs(url.query)
            if path in ("/", "/index.html"):
                return self._file("index.html", "text/html; charset=utf-8")
            if path.startswith("/static/"):
                name = path[len("/static/"):]
                if name in STATIC:
                    return self._file(name, STATIC[name])
                return self._json(404, {"message": "Not found."})
            if not path.startswith("/api/"):
                return self._json(404, {"message": "Not found."})
            if not self._authed():
                return self._json(401, {"message": "Please log in."})
            if path == "/api/state":
                return self._json(200, app.state())
            if path == "/api/chat":
                return self._json(200, {"messages": app.mem.chat_messages(80)})
            if path == "/api/diary":
                return self._json(200, {"entries": app.mem.diary_entries()})
            if path == "/api/memory":
                return self._json(200, {"items": app.mem.memory_items()})
            if path == "/api/notebook":
                return self._json(200, {"items": app.mem.notebook_items()})
            if path == "/api/wishes":
                return self._json(200, {"items": app.mem.wishes_items()})
            if path == "/api/library":
                items = app.mem.library_items()
                for item in items:  # their own notes on each, for their human to read
                    item["notes"] = app.mem.read_notes(item["id"])[:12000]
                return self._json(200, {"items": items})
            if path == "/api/wikipedia":
                return self._json(200, {"articles": app.mem.wiki_shelf()})
            if path == "/api/soil":
                return self._json(200, {"readings": soil_history(app.mem.dir), "now": soil_summary(app.mem.dir)})
            if path == "/api/projects":
                return self._json(200, app.mem.projects())
            if path == "/api/art":
                studio = app.agent.studio
                cur = studio.current()
                return self._json(200, {"available": art.available(), "items": studio.items()[::-1],
                                        "easel": {"subject": cur["subject"], "round": cur["round"],
                                                  "rounds": cur["max_rounds"], "kind": cur["kind"]} if cur else None,
                                        "waiting": len(studio.queue()), "skills": studio.skills(),
                                        "sets": {k: v[0] for k, v in WORKSHOP_SETS.items()},
                                        "style_notes": studio.style_notes(), "style_versions": studio.style_versions(),
                                        "lessons": studio.lessons(),
                                        "techniques": [{"name": t["name"], "description": t.get("description", ""),
                                                        "uses": t.get("uses", 0), "ratings": t.get("ratings", [])}
                                                       for t in studio.techniques().values()]})
            m = re.match(r"^/api/art/([a-z0-9-]{1,80})(/thumb)?\.png$", path)
            if m:
                found = app.agent.studio.image_path(m.group(1), thumb=bool(m.group(2)))
                if found is None:
                    return self._json(404, {"message": "That drawing isn't here any more."})
                return self._send(200, found.read_bytes(), "image/png")
            if path == "/api/settings":
                out = settings.current()
                out["drawing"] = {"available": art.available(), **settings.DRAWING}
                return self._json(200, out)
            if path == "/api/timeline":
                return self._json(200, {"text": app.mem.timeline()})
            if path == "/api/about":
                return self._json(200, app.about())
            if path == "/api/activity":
                try:
                    since = int(query.get("since", ["0"])[0])
                except ValueError:
                    since = 0
                events = app.mem.activity(since, 200)
                return self._json(200, {"events": events, "last_id": events[-1]["id"] if events else since})
            return self._json(404, {"message": "Not found."})

        # ------------------------------------------------------------ POST
        def do_POST(self) -> None:
            path = urlparse(self.path).path
            big = path in ("/api/upload", "/api/shelf")
            if big and not self._authed():  # don't accept a big body from a stranger
                return self._json(401, {"message": "Please log in."})
            try:
                data = self._read_json(MAX_UPLOAD_BODY if big else MAX_BODY)
            except (ValueError, json.JSONDecodeError) as e:
                return self._json(400, {"message": str(e) or "Bad request."})

            if path == "/api/login":
                result = app.check_password(str(data.get("password", "")))
                if result is None:
                    return self._json(429, {"message": "Too many wrong passwords. Wait a few minutes."})
                if not result:
                    return self._json(401, {"message": "That password isn't right."})
                token = secrets.token_urlsafe(32)
                app.sessions.add(token)
                cookie = f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000"
                return self._json(200, {"ok": True}, {"Set-Cookie": cookie})

            if not self._authed():
                return self._json(401, {"message": "Please log in."})

            if path == "/api/logout":
                app.sessions.discard(self._token())
                return self._json(200, {"ok": True}, {"Set-Cookie": f"{COOKIE}=; Max-Age=0; Path=/"})

            if path == "/api/chat":
                text = str(data.get("text", "")).strip()
                if not text:
                    return self._json(400, {"message": "Write something first."})
                if len(text) > MAX_CHAT_CHARS:
                    return self._json(400, {"message": f"That's too long (limit {MAX_CHAT_CHARS} characters)."})

                def go():
                    reply, notes = app.agent.chat(text)
                    app.last_chat = time.time()
                    return reply, notes
                out = self._brain_call(go)
                if out is not None:
                    return self._json(200, {"reply": out[0], "notes": out[1]})
                return None

            if path == "/api/upload":
                name = str(data.get("name", "")).strip()[:120]
                note = str(data.get("text", "")).strip()[:MAX_CHAT_CHARS] or (
                    "Here's a picture for you." if is_picture(name) else "Here is a document for you to read.")
                try:
                    raw = base64.b64decode(str(data.get("data", "")), validate=True)
                    if is_picture(name):
                        mime, text, pictures = check_picture(name, raw), marker(1), None
                    else:
                        mime = ""
                        text, pictures = extract_document(name, raw)
                except (ValueError, binascii.Error) as e:
                    msg = str(e) if isinstance(e, ValueError) and not isinstance(e, binascii.Error) else "That file didn't upload properly. Try again."
                    return self._json(400, {"message": msg})

                def go_upload():
                    if mime:
                        entry = app.mem.save_document(name, text, [{"kind": "picture", "mime": mime, "data": raw}],
                                                      kind="picture")
                        sent = {"title": entry["title"], "id": entry["id"],
                                "picture": {"mime": mime, "data": base64.b64encode(raw).decode()}}
                    else:
                        entry = app.mem.save_document(name, text, pictures.pictures, pictures.skipped)
                        shown = app.mem.read_document(entry["id"], 1)[1]  # pictures they haven't seen yet are explained
                        sent = {"title": entry["title"], "text": shown, "id": entry["id"], "part": 1,
                                "parts": entry["parts"], "make_notes": not entry["pictures_todo"]}
                    parts = entry["parts"]
                    try:
                        reply, notes = app.agent.chat(note, sent)
                    except Exception:
                        app.mem.discard_document(entry["id"])  # they never saw it, so don't keep it
                        raise
                    extra = "".join(f", {entry[k]} {label}" for k, label in (
                        ("pictures", "pictures"), ("scanned_pages", "scanned pages"),
                        ("pictures_skipped", "pictures it can't open")) if entry[k])
                    size = f"about {entry['words']:,} words{extra}" if entry["words"] else extra[2:]
                    if mime:
                        app.mem.log("document", f"Was sent a picture: {entry['title']}")
                    else:
                        app.mem.log("document", f"Was given a document: {entry['title']} ({size})")
                    app.last_chat = time.time()
                    return reply, notes, {**entry, "shortened": parts > 1, "parts": parts}
                out = self._brain_call(go_upload)
                if out is not None:
                    return self._json(200, {"reply": out[0], "notes": out[1], "document": out[2]})
                return None

            if path == "/api/shelf":  # books for them to read whenever they like: stored, not read now, no brain call
                name = str(data.get("name", "")).strip()[:120]
                if is_picture(name):
                    return self._json(400, {"message": "Pictures go in the chat, so they can look at them. The shelf is for books and documents."})
                try:
                    raw = base64.b64decode(str(data.get("data", "")), validate=True)
                    text, pictures = extract_document(name, raw)
                except (ValueError, binascii.Error) as e:
                    msg = str(e) if isinstance(e, ValueError) and not isinstance(e, binascii.Error) else "That file didn't upload properly. Try again."
                    return self._json(400, {"message": msg})
                with app.lock:
                    entry = app.mem.save_document(name, text, pictures.pictures, pictures.skipped, shelved=True)
                    app.mem.log("document", f"Put a book on their shelf: {entry['title']} (about {entry['words']:,} words)")
                    app.agent.feelings.tell_list("your human put these on your shelf, to read whenever you like (open one "
                                                 "with [[read: id]], or leave them):", f"{entry['title']} ({entry['id']})")
                return self._json(200, {"document": entry})

            if path == "/api/shelf/read":  # their human asks them to read a book from their shelf, in the background
                doc_id = str(data.get("id", "")).strip().lower()
                entry = next((e for e in app.mem.library_items() if e["id"] == doc_id), None)
                if not entry:
                    return self._json(404, {"message": "That book isn't in their library any more."})
                with app.lock:
                    if not app.mem.take_off_shelf(doc_id):
                        return self._json(409, {"message": "They have already started that one."})
                    app.mem.log("document", f"Your human asked them to read: {entry['title']}")
                    app.agent.feelings.tell(f"your human asked you to read \"{entry['title']}\" ({doc_id}) from your "
                                            "shelf. You're reading it in the background now, part by part, making notes; "
                                            "you can open it yourself too.")
                return self._json(200, {"ok": True})

            if path == "/api/library/remove":
                doc_id = str(data.get("id", "")).strip().lower()
                entry = next((e for e in app.mem.library_items() if e["id"] == doc_id), None)
                if not entry:
                    return self._json(404, {"message": "That document isn't in the library any more."})
                with app.lock:
                    app.mem.discard_document(doc_id)
                    app.mem.log("document", f"Removed from the library: {entry['title']}")
                    app.agent.feelings.tell(f"your human took \"{entry['title']}\" ({doc_id}) out of your library. "
                                            "It was a spare or an old copy; nothing is wrong.")
                return self._json(200, {"items": app.mem.library_items()})

            if path == "/api/projects":
                key, action = str(data.get("key", "")), data.get("action")
                if action not in ("pause", "resume"):
                    return self._json(400, {"message": "Action must be pause or resume."})
                with app.lock:
                    project = app.mem.set_project_pause(key, action == "pause")
                    if not project:
                        return self._json(404, {"message": "That project isn't there, or it's finished."})
                    if action == "pause":
                        app.mem.log("project", f"Your human paused {project['name']} for two weeks")
                        app.agent.feelings.tell(f"your human paused your project \"{project['name']}\" for two weeks, "
                                                "so it can rest. You'll be asked about it when the time is up.")
                    else:
                        app.mem.log("project", f"Your human picked {project['name']} up again")
                        app.agent.feelings.tell(f"your human picked your project \"{project['name']}\" up again.")
                return self._json(200, app.mem.projects())

            if path == "/api/art/remove":
                with app.lock:
                    item = app.agent.studio.remove(str(data.get("id", "")).strip().lower())
                    if not item:
                        return self._json(404, {"message": "That drawing isn't here any more."})
                    app.mem.log("art", f"Removed a drawing: {item['title']}")
                    app.agent.feelings.tell(f"your human took your drawing \"{item['title']}\" out of your sketchbook. "
                                            "Nothing is wrong; it was their choice.")
                return self._json(200, {"ok": True})

            if path == "/api/art/rate":
                rating, note = data.get("rating"), str(data.get("note", ""))[:500]
                if not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5:
                    return self._json(400, {"message": "A rating is a whole number from 1 to 5."})
                with app.lock:
                    item = app.agent.studio.rate(str(data.get("id", "")).strip().lower(), rating, note)
                if not item:
                    return self._json(404, {"message": "That drawing isn't here any more."})
                app.mem.log("art", f"Your human rated \"{item['title']}\" {rating} out of 5")
                return self._json(200, {"ok": True})

            if path == "/api/art/workshop":
                if not art.available():
                    return self._json(409, {"message": "The drawing medium isn't set up yet. To set it up, close PlantBot and double-click \"Set up drawing\" in the PlantBot folder."})
                which = str(data.get("set", "basics"))
                if which not in WORKSHOP_SETS:
                    return self._json(400, {"message": "That workshop doesn't exist."})
                with app.lock:
                    added = app.agent.studio.request_workshop(by="human", set_name=which)
                    if added:
                        app.mem.log("art", f"Your human started the workshop: {WORKSHOP_SETS[which][0]} ({added} exercises)")
                        app.agent.feelings.tell("your human has started the drawing workshop for you: a few exercises "
                                                "to learn how your materials behave. You'll work through them in the "
                                                "background, and you can go back to any of them later.")
                return self._json(200, {"added": added})

            if path == "/api/settings":
                values = data.get("values")
                if not isinstance(values, dict) or len(values) > len(settings.FIELDS):
                    return self._json(400, {"message": "Send the settings as a list of names and values."})
                try:
                    changed = settings.write(values)
                except settings.SettingsError as e:
                    return self._json(400, {"message": str(e)})
                if changed:  # the names only, never the values (a key could be one of them)
                    app.mem.log("settings", "Your human changed settings: " + ", ".join(
                        settings.FIELDS[k][1] for k in changed) + ". They take effect after a restart.")
                return self._json(200, {"changed": changed})

            if path == "/api/settings/password":
                result = app.check_password(str(data.get("current", "")))
                if result is None:
                    return self._json(429, {"message": "Too many wrong passwords. Wait a few minutes."})
                if not result:
                    return self._json(403, {"message": "Your current password isn't right."})
                try:
                    settings.set_password(str(data.get("new", "")))
                except settings.SettingsError as e:
                    return self._json(400, {"message": str(e)})
                app.password = str(data.get("new", ""))
                app.sessions = {self._token()}  # other logged-in browsers have to log in again
                app.mem.log("settings", "Your human changed the web page password")
                return self._json(200, {"ok": True})

            if path == "/api/settings/drawing":
                if art.available():
                    return self._json(200, {"state": "done", "message": "The drawing tools are already set up."})
                settings.setup_drawing()
                return self._json(200, dict(settings.DRAWING))

            if path == "/api/restart":
                app.mem.log("settings", "Restarting, so new settings take effect")
                settings.restart(lock=app.lock)
                return self._json(200, {"message": "Restarting. The page will come back in a few seconds."})

            if path == "/api/seen":  # their human has read what they wrote to them
                app.agent.feelings.seen()
                return self._json(200, {"ok": True})

            if path == "/api/think":
                out = self._brain_call(lambda: app.agent.think())
                if out is not None:
                    return self._json(200, {"text": out[0], "notes": out[1]})
                return None

            if path == "/api/sleep":
                out = self._brain_call(lambda: app.agent.sleep())
                if out is not None:
                    return self._json(200, {"message": out})
                return None

            if path == "/api/wishes":
                wid, status = str(data.get("id", "")), data.get("status")
                if status not in ("yes", "not_now", "open", "ready"):
                    return self._json(400, {"message": "Status must be yes, not_now, open or ready."})
                wish = next((w for w in app.mem.wishes_items() if w["id"] == wid), None)
                if not wish:
                    return self._json(404, {"message": "That wish isn't in the list any more."})
                with app.lock:
                    if status != wish["status"]:
                        app.mem.set_wish_status(wid, status)
                        # The wish list in their instructions is the record of every answer, so no memory line is
                        # written: a line saying "yes" stayed in memory for ever and made them think they had abilities.
                        if status == "yes":
                            if app.agent.feelings.once_today("wish:" + wid):  # saying yes twice isn't two lifts
                                app.agent.feelings.feel(f"their human said yes to a wish ({wish['text'][:80]})",
                                                        BIG, curiosity=10)
                        app.mem.log("wish_" + status, wish["text"])
                return self._json(200, {"items": app.mem.wishes_items()})

            return self._json(404, {"message": "Not found."})

    return Handler
