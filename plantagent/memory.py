"""Everything the plant remembers lives in plain text files you can open."""
from __future__ import annotations

import hashlib
import os
import json
import re
import shutil
import threading
from datetime import datetime, timedelta
from pathlib import Path

from .interests import Interests
from .pictures import MARKER, marker, unmark


def now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def day_name(d) -> str:
    """'Sat 28 Nov': an actual date, never 'three weeks ago'."""
    return f"{d:%a} {d.day} {d:%b}"


_RELATIVE = (
    (re.compile(r"\b(\d{1,2}|a|one|two|three|four|five|six|seven|a couple of|a few) (day|week)s? ago\b", re.I), "back"),
    (re.compile(r"\b(yesterday|tomorrow|today|tonight|this morning|this afternoon|this evening|last night)\b", re.I), "day"),
    (re.compile(r"\b(next|last) (week|month)\b", re.I), "span"),
)
_NUMBER_WORDS = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                 "a couple of": 2, "a few": 3}


def fix_relative_dates(text: str, now: datetime | None = None) -> str:
    """Words like 'yesterday' or '3 days ago' go stale the moment they're saved, and they have muddled days before.
    Each one gets the actual date added in brackets: 'yesterday (Fri 27 Nov)'. Dates already in the text are kept."""
    now = now or datetime.now()

    def day(m):
        w = m.group(1).lower()
        d = now + timedelta(days=1 if w == "tomorrow" else -1 if w == "yesterday" else 0)
        if w == "last night":
            d = now - timedelta(days=1)
        return f"{m.group(0)} ({day_name(d)})"

    def back(m):
        n, unit = m.group(1).lower(), m.group(2).lower()
        n = int(n) if n.isdigit() else _NUMBER_WORDS.get(n, 1)
        return f"{m.group(0)} (about {day_name(now - timedelta(days=n * (7 if unit == 'week' else 1)))})"

    def span(m):
        w, unit = m.group(1).lower(), m.group(2).lower()
        step = timedelta(days=7 if unit == "week" else 30)
        d = now + step if w == "next" else now - step
        return f"{m.group(0)} (around {day_name(d)})"

    for pattern, kind in _RELATIVE:
        text = pattern.sub({"back": back, "day": day, "span": span}[kind], text)
    return text


_COMMON_WORDS = {"the", "and", "how", "what", "why", "about", "with", "from", "plant", "plants", "log", "project"}


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9']+", text.lower()) if len(w) > 2}



_SEARCH_SKIP = {"the", "and", "for", "with", "that", "this", "what", "how", "about", "from", "does", "are",
                "you", "your", "can", "should", "when", "where", "which", "who", "why", "into", "its", "it's"}


def day(stamp: str) -> str:
    """'2026-11-14 09:00' -> '14 Nov'."""
    try:
        d = datetime.strptime(stamp[:10], "%Y-%m-%d")
    except ValueError:
        return stamp[:10]
    return f"{d.day} {d:%b}"


def find_passages(text: str, query: str, max_chars: int = 30_000, where: bool = True):
    """The passages of a text that are most about a topic, in their original order.
    Returns (passages, how many passages matched)."""
    words = [w for w in re.findall(r"[a-z0-9']+", query.lower()) if len(w) > 2 and w not in _SEARCH_SKIP][:8]
    if not words:
        return "", 0
    stems = [re.compile(r"\b" + re.escape(w[:-1] if len(w) > 4 and w.endswith("s") else w), re.I) for w in words]
    scored = []
    for start, chunk in _chunks(text):
        hits = [len(p.findall(chunk)) for p in stems]
        found = sum(1 for h in hits if h)
        if found:
            scored.append((found * 100 + sum(hits), start, chunk))
    chosen, size = [], 0
    for _, start, chunk in sorted(scored, key=lambda c: -c[0]):
        if size + len(chunk) > max_chars:
            break
        chosen.append((start, chunk))
        size += len(chunk)
    label = (lambda start: f"[about {100 * start // max(1, len(text))}% of the way through]\n") if where else (lambda start: "")
    return "\n\n...\n\n".join(label(start) + chunk for start, chunk in sorted(chosen)), len(scored)


def _chunks(text: str, size: int = 1500):
    """Splits text into passages of about `size` characters at paragraph or line breaks. Yields (start, passage)."""
    start, buf, pos = 0, "", 0
    for piece in re.split(r"(\n\s*\n|\n)", text):
        if len(buf) + len(piece) > size and buf.strip():
            yield start, buf.strip()
            start, buf = pos, ""
        buf += piece
        pos += len(piece)
        while len(buf) > size * 2:  # a huge paragraph with no breaks
            yield start, buf[:size].strip()
            buf, start = buf[size:], start + size
    if buf.strip():
        yield start, buf.strip()

LOVE = re.compile(r"\s*keeping\s+(?:it\s+|this\s+)?as\s+a\s+(?:long[- ]standing\s+)?love\b", re.I)
BUDDING_DAYS = 7
SEASON_WORDS = {"going": "flourishing", "paused": "resting", "love": "long-standing love", "finished": "finished"}


def season(p: dict, now: datetime | None = None) -> str:
    """A project's season, worked out from what's already there: budding (started in the last week, or fewer than
    3 notes), flourishing, resting (the two-week rest), long-standing love, or finished."""
    status = p.get("status", "going")
    if status != "going":
        return SEASON_WORDS.get(status, status)
    since = ((now or datetime.now()) - timedelta(days=BUDDING_DAYS)).strftime("%Y-%m-%d %H:%M")
    if str(p.get("started", "")) >= since or len(p.get("notes", [])) < 3:
        return "budding"
    return "flourishing"


class Memory:
    def __init__(self, data_dir: Path) -> None:
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.persona_path = self.dir / "persona.json"
        self.baseline_path = self.dir / "persona_baseline.json"
        self.memory_path = self.dir / "memory.md"
        self.archive_path = self.dir / "memory_archive.md"
        self.notebook_path = self.dir / "notebook.md"  # things they have learnt; kept for good, never tidied away
        self.projects_path = self.dir / "projects.json"  # their projects and hobbies, and how their goals have changed
        self.wiki_reads_path = self.dir / "wikipedia_read.json"
        self.wiki_notes_path = self.dir / "wikipedia_notes.json"  # their own notes on Wikipedia articles they have read  # which Wikipedia articles they have read, and when
        self.diary_path = self.dir / "diary.md"
        self.wishes_path = self.dir / "wishes.md"
        self.chat_path = self.dir / "chat_log.jsonl"
        self.activity_path = self.dir / "activity.jsonl"
        self.wish_status_path = self.dir / "wishes_status.json"
        self.source_path = self.dir / "wikisource.json"  # Wikisource pages they have read, when, and their notes on them
        self.book_requests_path = self.dir / "book_requests.json"  # books they have asked for from Project Gutenberg
        self.art_looks_path = self.dir / "art_looks.json"  # artworks they have looked at (words only, no pictures)
        self.library_dir = self.dir / "library"
        self._log_lock = threading.Lock()
        self.interests = Interests(self.dir)  # their map: what they spend time with, sorted into broad areas
        self._activity_count = 0
        if self.activity_path.exists():
            with self.activity_path.open(encoding="utf-8") as f:
                self._activity_count = sum(1 for _ in f)

    # persona
    def has_persona(self) -> bool:
        return self.persona_path.exists()

    def load_persona(self) -> dict:
        return json.loads(self.persona_path.read_text(encoding="utf-8"))

    def save_persona(self, persona: dict) -> None:
        self.persona_path.write_text(json.dumps(persona, indent=2, ensure_ascii=False), encoding="utf-8")

    def load_baseline(self) -> dict:
        try:
            return json.loads(self.baseline_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_baseline(self, persona: dict) -> None:
        self.baseline_path.write_text(json.dumps(persona, indent=2, ensure_ascii=False), encoding="utf-8")

    # simple append-only text files
    def _append(self, path: Path, line: str) -> None:
        with path.open("a", encoding="utf-8") as f:
            f.write(line.rstrip() + "\n")

    def remember(self, text: str) -> None:
        self._append(self.memory_path, f"- [{now_stamp()}] {fix_relative_dates(text.strip())}")

    def correct_memory(self, wrong: str, right: str):
        """Their human corrected something. Memory lines that say the wrong thing (the best matches, at least 40%
        the same words) are replaced by one dated correction, and the old lines go to the archive. Returns how
        many lines were replaced."""
        wrong, right = " ".join(wrong.split())[:300], fix_relative_dates(" ".join(right.split())[:400])
        if not right:
            return 0
        wanted = _words(wrong)
        lines = self.memory_lines()
        gone = []
        if wanted:
            for l in lines:
                body = re.sub(r"^- (\[[^\]]*\] )?", "", l)
                got = _words(body)
                if got and len(wanted & got) / len(wanted | got) >= 0.4:
                    gone.append(l)
        line = f"- [{now_stamp()}] Correction: {right}" + (f" (this replaces what I'd believed: {wrong})" if gone else "")
        self.replace_memory("\n".join([l for l in lines if l not in gone] + [line]))
        return len(gone)

    def add_learning(self, text: str) -> None:
        self._append(self.notebook_path, f"- [{now_stamp()}] {fix_relative_dates(' '.join(text.split()))[:1000]}")

    def read_notebook_tail(self, max_chars: int = 2000) -> str:
        text = self._read(self.notebook_path)
        return text[-max_chars:].split("\n", 1)[-1] if len(text) > max_chars else text

    def notebook_items(self) -> list:
        return self._items(self.notebook_path)

    def notebook_about(self, subject: str, max_chars: int = 1500) -> str:
        """Their notebook entries that mention a subject, newest first."""
        subject = re.sub(r"\s*\(.*?\)\s*", " ", subject).strip().lower()
        if len(subject) < 3:
            return ""
        found, size = [], 0
        for item in reversed(self.notebook_items()):
            if subject in item["text"].lower():
                if size + len(item["text"]) > max_chars:
                    break
                found.append(f"- {item['text']}")
                size += len(item["text"])
        return "\n".join(found)

    # Wikipedia reading: kept so they know when they've been here before, and can see their own patterns
    def _wiki_reads(self) -> dict:
        try:
            return json.loads(self.wiki_reads_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def note_wiki_read(self, title: str) -> list:
        """Records that they read an article now. Returns when they had read it before (oldest first)."""
        with self._log_lock:
            reads = self._wiki_reads()
            before = list(reads.get(title, []))
            reads[title] = (before + [now_stamp()])[-50:]
            self.wiki_reads_path.write_text(json.dumps(reads, ensure_ascii=False), encoding="utf-8")
        self.interests.visit("wiki", title)
        return before

    def _wiki_notes(self) -> dict:
        try:
            data = json.loads(self.wiki_notes_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def wiki_title(self, name: str):
        """The article on their shelf that a name means (ignoring capitals and punctuation), or None."""
        key = re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()
        return next((t for t in self._wiki_reads() if re.sub(r"[^a-z0-9]+", " ", t.lower()).strip() == key), None)

    def add_wiki_note(self, name: str, note: str):
        """Adds one of their notes to an article they have read. Returns the article's title, or None if they haven't
        read one by that name. Notes are kept with their dates, so their understanding can be seen changing."""
        note = " ".join(re.sub(r"\[\[|\]\]", "", str(note)).split())[:600]
        with self._log_lock:
            title = self.wiki_title(name)
            if not title or not note:
                return None
            notes = self._wiki_notes()
            notes[title] = (notes.get(title, []) + [{"t": now_stamp(), "text": note}])[-40:]
            self.wiki_notes_path.write_text(json.dumps(notes, ensure_ascii=False), encoding="utf-8")
            return title

    def wiki_notes(self, title: str, max_chars: int = 2500) -> str:
        """Their notes on one article, oldest first, for showing them before they read it again."""
        lines = [f"- [{n['t']}] {n['text']}" for n in self._wiki_notes().get(title, [])]
        return "\n".join(lines)[-max_chars:]

    def wiki_shelf(self) -> list:
        """Every article they have read, most recently read first: title, address, when, and their notes."""
        notes = self._wiki_notes()
        shelf = [{"title": t, "url": "https://en.wikipedia.org/wiki/" + t.replace(" ", "_"), "reads": stamps,
                  "notes": notes.get(t, [])} for t, stamps in self._wiki_reads().items() if stamps]
        return sorted(shelf, key=lambda a: a["reads"][-1], reverse=True)

    def wiki_shelf_lines(self, limit: int = 40) -> str:
        lines = []
        for a in self.wiki_shelf()[:limit]:
            times = "once" if len(a["reads"]) == 1 else f"{len(a['reads'])} times"
            notes = f"; {len(a['notes'])} of your notes" if a["notes"] else ""
            lines.append(f"- {a['title']} (read {times}, last on {day(a['reads'][-1])}{notes})")
        return "\n".join(lines)

    def wiki_lately(self, days: int = 3) -> list:
        """[(title, times read)] for the last few days, most-read first."""
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M")
        counts = [(t, sum(1 for s in stamps if s >= since)) for t, stamps in self._wiki_reads().items()]
        return sorted([c for c in counts if c[1]], key=lambda c: (-c[1], c[0]))

    def add_diary(self, text: str) -> None:
        self._append(self.diary_path, f"## {now_stamp()}\n{fix_relative_dates(text.strip())}\n")

    def add_wish(self, text: str) -> None:
        self._append(self.wishes_path, f"- [{now_stamp()}] {text.strip()}")

    def _read(self, path: Path) -> str:
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def read_memory(self, max_chars: int = 10_000) -> str:
        text = self._read(self.memory_path)
        return text[-max_chars:] if len(text) > max_chars else text

    def memory_lines(self) -> list:
        return [l for l in self._read(self.memory_path).splitlines() if l.strip()]

    def read_diary_tail(self, max_chars: int = 2000) -> str:
        text = self._read(self.diary_path)
        return text[-max_chars:] if len(text) > max_chars else text

    def read_wishes(self) -> str:
        return self._read(self.wishes_path)

    def replace_memory(self, new_text: str) -> None:
        backups = self.dir / "backups"
        backups.mkdir(exist_ok=True)
        if self.memory_path.exists():
            old = self._read(self.memory_path).strip()
            shutil.copy(self.memory_path, backups / f"memory-{datetime.now():%Y%m%d-%H%M%S}.md")
            if old:  # nothing is ever lost: the night's memories go into the archive they can look back through
                self._append(self.archive_path, f"## Memories as they were on {now_stamp()}\n{old}\n")
        self.memory_path.write_text(new_text.rstrip() + "\n", encoding="utf-8")

    def recall(self, query: str, max_chars: int = 6000):
        """Looks back through their memory archive and their whole diary for a topic.
        Returns (lines found, how many matched), newest first, each line once."""
        words = [w for w in re.findall(r"[a-z0-9']+", query.lower()) if len(w) > 2 and w not in _SEARCH_SKIP][:8]
        if not words:
            return "", 0
        stems = [re.compile(r"\b" + re.escape(w[:-1] if len(w) > 4 and w.endswith("s") else w), re.I) for w in words]
        found, seen = [], set()
        for source, path in (("memory", self.archive_path), ("notebook", self.notebook_path), ("diary", self.diary_path)):
            heading = ""
            for line in self._read(path).splitlines():
                if line.startswith("## "):
                    heading = line[3:].replace("Memories as they were on ", "")
                    continue
                text = re.sub(r"^- (\[[^\]]*\] )?", "", line.strip())
                key = text.lower()
                if not text or key in seen:
                    continue
                hits = sum(1 for p in stems if p.search(text))
                if hits:
                    seen.add(key)
                    found.append((hits, heading, f"[{source}, {heading[:16] or 'undated'}] {text}"))
        best, size = [], 0
        for _, heading, line in sorted(found, key=lambda f: (f[0], f[1]), reverse=True):  # best matches, newest first
            if size + len(line) > max_chars:
                break
            best.append((heading, line))
            size += len(line) + 1
        best.sort(key=lambda b: b[0], reverse=True)
        return "\n".join(line for _, line in best), len(found)

    # activity feed: a visible record of everything the plant gets up to
    def log(self, kind: str, text: str) -> int:
        with self._log_lock:
            self._activity_count += 1
            row = {"id": self._activity_count, "t": now_stamp(), "kind": kind, "text": str(text).strip()[:3000]}
            with self.activity_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            return row["id"]

    def activity(self, since: int = 0, limit: int = 200) -> list:
        if not self.activity_path.exists():
            return []
        rows = []
        for line in self.activity_path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except Exception:
                continue
            if row.get("id", 0) > since:
                rows.append(row)
        return rows[-limit:]

    # structured views of the text files (for the web page)
    _ITEM_RE = re.compile(r"^- \[(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\]\s*(.*)$")

    def _items(self, path: Path) -> list:
        items = []
        for line in self._read(path).splitlines():
            if not line.strip():
                continue
            m = self._ITEM_RE.match(line)
            t, text = (m.group(1), m.group(2)) if m else ("", line.lstrip("- ").strip())
            items.append({"id": hashlib.sha1(line.encode("utf-8")).hexdigest()[:10], "t": t, "text": text})
        return items

    def memory_items(self) -> list:
        return self._items(self.memory_path)

    def diary_entries(self) -> list:
        entries, current = [], None
        for line in self._read(self.diary_path).splitlines():
            if line.startswith("## "):
                current = {"t": line[3:].strip(), "text": ""}
                entries.append(current)
            elif current is not None:
                current["text"] = (current["text"] + "\n" + line).strip()
        return entries

    def wish_statuses(self) -> dict:
        try:
            return json.loads(self.wish_status_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def set_wish_status(self, wish_id: str, status: str) -> None:
        statuses = self.wish_statuses()
        if status == "open":
            statuses.pop(wish_id, None)
        else:
            statuses[wish_id] = status
        self.wish_status_path.write_text(json.dumps(statuses), encoding="utf-8")

    def wishes_items(self) -> list:
        statuses = self.wish_statuses()
        items = self._items(self.wishes_path)
        for w in items:
            w["status"] = statuses.get(w["id"], "open")
        return items

    def chat_messages(self, n: int = 60) -> list:
        if not self.chat_path.exists():
            return []
        rows = []
        for line in self.chat_path.read_text(encoding="utf-8").splitlines()[-n:]:
            try:
                row = json.loads(line)
                rows.append({"t": row.get("t", ""), "role": row["role"], "content": row["content"],
                             "unprompted": bool(row.get("unprompted"))})
            except Exception:
                continue
        return rows

    # projects and hobbies: things they choose to keep up over time, with a note each time they work on one
    MAX_PROJECTS = 12
    MAX_PROJECT_NOTES = 200

    def projects(self) -> dict:
        try:
            data = json.loads(self.projects_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("projects", [])
        data.setdefault("goals", [])
        for p in data["projects"]:
            p["season"] = season(p)
        return data

    def _save_projects(self, data: dict) -> None:
        for p in data.get("projects", []):
            p["season"] = season(p)
        tmp = self.projects_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.projects_path)

    def project_note(self, name: str, text: str):
        """Adds a note to one of their projects, starting it if it's new. Returns (project, what happened):
        "new", "note", "finished", or (None, "full") when they already have as many going as fit."""
        name, text = " ".join(name.split())[:60], fix_relative_dates(" ".join(text.split()))[:600]
        key = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
        if not key or not text:
            return None, ""
        with self._log_lock:
            data = self.projects()
            project = next((p for p in data["projects"] if p["key"] == key), None)
            if project is None:  # nearly the same name as one they already have going: it's the same project
                project = next((p for p in data["projects"] if p["status"] == "going"
                                and self._same_project(p["key"], key)), None)
            what = "note"
            if project is None:
                if sum(1 for p in data["projects"] if p["status"] == "going") >= self.MAX_PROJECTS:
                    return None, "full"
                project = {"key": key, "name": name, "started": now_stamp(), "status": "going", "notes": []}
                data["projects"].append(project)
                what = "new"
            if re.match(r"(finished|done|completed)\b", text.lower()):
                project["status"], what = "finished", "finished"
                project.pop("paused_until", None)
            elif LOVE.match(text):
                project["status"], what = "love", "love"
                project.pop("paused_until", None)
                project["loved"] = now_stamp()
            elif re.match(r"(pause|pausing|paused|resting|putting (it|this) on hold|on hold)\b", text.lower()):
                until = datetime.now() + timedelta(days=self.PAUSE_DAYS)
                project["status"], what = "paused", "paused"
                project["paused_until"], project["asked"] = until.strftime("%Y-%m-%d %H:%M"), ""
            elif project["status"] != "going":
                project["status"] = "going"  # they have picked it up again
                project.pop("paused_until", None)
            project["notes"] = (project["notes"] + [{"t": now_stamp(), "text": text}])[-self.MAX_PROJECT_NOTES:]
            self._save_projects(data)
        self.interests.visit("project", project["name"])
        return project, what

    PAUSE_DAYS = 14
    ASK_AGAIN_DAYS = 3

    def set_project_love(self, key: str):
        """Their human keeps a project as a long-standing love (from the Projects tab), as a note starting "keeping as
        a love" does. Returns the project, or None if there isn't one that's going or resting."""
        with self._log_lock:
            data = self.projects()
            p = next((p for p in data["projects"] if p["key"] == key and p["status"] in ("going", "paused")), None)
            if p is None:
                return None
            p["status"], p["loved"] = "love", now_stamp()
            p.pop("paused_until", None)
            self._save_projects(data)
            return p

    def love_offers(self, now: datetime | None = None) -> list:
        """Projects that have been part of them for a while: notes on 12 or more different days over 4 weeks or
        more, still going. Only an offer; interests.offer_once makes sure it's made once in 60 days."""
        now = now or datetime.now()
        out = []
        for p in self.projects()["projects"]:
            if p["status"] != "going":
                continue
            days = sorted({n["t"][:10] for n in p["notes"] if n.get("t")})
            if len(days) >= 12 and days[0] <= (now - timedelta(days=28)).strftime("%Y-%m-%d"):
                out.append(p)
        return out

    def love_names(self) -> list:
        return [p["name"] for p in self.projects()["projects"] if p["status"] == "love"]

    def set_project_pause(self, key: str, pause: bool):
        """Pauses a project for two weeks, or picks it up again (their human can do this from the Projects tab).
        Returns the project, or None if there isn't one by that key."""
        with self._log_lock:
            data = self.projects()
            p = next((p for p in data["projects"] if p["key"] == key and p["status"] in ("going", "paused")), None)
            if p is None:
                return None
            if pause:
                p["status"] = "paused"
                p["paused_until"] = (datetime.now() + timedelta(days=self.PAUSE_DAYS)).strftime("%Y-%m-%d %H:%M")
                p["asked"] = ""
            else:
                p["status"] = "going"
                p.pop("paused_until", None)
            self._save_projects(data)
            return p

    def project_by_key(self, key: str) -> dict:
        return next((p for p in self.projects()["projects"] if p["key"] == key), {})

    def pauses_to_ask_about(self, now: datetime | None = None) -> list:
        """Paused projects whose two weeks are up and that they haven't been asked about in the last three days.
        They're marked as asked, so they're reminded again after three days if they leave it."""
        now = now or datetime.now()
        stamp = now.strftime("%Y-%m-%d %H:%M")
        out = []
        with self._log_lock:
            data = self.projects()
            for p in data["projects"]:
                if p["status"] != "paused" or not p.get("paused_until") or p["paused_until"] > stamp:
                    continue
                last = p.get("asked") or ""
                if last and last > (now - timedelta(days=self.ASK_AGAIN_DAYS)).strftime("%Y-%m-%d %H:%M"):
                    continue
                p["asked"] = stamp
                out.append(dict(p))
            if out:
                self._save_projects(data)
        return out

    def wake_linked_projects(self, text: str) -> list:
        """Reading something about the subject of a paused project picks it up again. Linked means at least two
        of the project's own words (or all of them, if it has fewer) appear in what they read. Returns the projects."""
        got = _words(text)
        woken = []
        with self._log_lock:
            data = self.projects()
            for p in data["projects"]:
                if p["status"] != "paused":
                    continue
                mine = {w for w in _words(p["name"]) if w not in _COMMON_WORDS}
                if mine and len(mine & got) >= min(2, len(mine)):
                    p["status"] = "going"
                    p.pop("paused_until", None)
                    woken.append(dict(p))
            if woken:
                self._save_projects(data)
        return woken

    def paused_lines(self) -> str:
        lines = []
        for p in self.projects()["projects"]:
            if p["status"] == "paused":
                until = p.get("paused_until", "")
                try:
                    until = day_name(datetime.strptime(until, "%Y-%m-%d %H:%M"))
                except ValueError:
                    pass
                lines.append(f"- {p['name']} (resting until {until}; reading about it, or a note on it, picks it up again)")
        return "\n".join(lines)

    @staticmethod
    def _same_project(a: str, b: str) -> bool:
        wa, wb = set(a.split()), set(b.split())
        if not wa or not wb:
            return False
        return a.startswith(b + " ") or b.startswith(a + " ") or len(wa & wb) / len(wa | wb) >= 0.6

    def merge_projects(self, key: str):
        """Joins every project whose name starts with key into one (the oldest), notes in date order.
        Returns the joined project, or None if there was nothing to join."""
        with self._log_lock:
            data = self.projects()
            same = [p for p in data["projects"] if p["key"] == key or p["key"].startswith(key + " ")]
            if len(same) < 2:
                return None
            keep = min(same, key=lambda p: p["started"])
            shortest = min(same, key=lambda p: len(p["key"]))
            keep["notes"] = sorted((n for p in same for n in p["notes"]), key=lambda n: n["t"])[-self.MAX_PROJECT_NOTES:]
            keep["key"], keep["name"] = shortest["key"], shortest["name"]
            keep["status"] = "going" if any(p["status"] == "going" for p in same) else keep["status"]
            data["projects"] = [p for p in data["projects"] if p is keep or p not in same]
            self._save_projects(data)
            return keep

    def note_goals(self, goals: str) -> None:
        """Keeps each version of their goals, so their human can see how they change."""
        goals = " ".join(str(goals).split())[:300]
        with self._log_lock:
            data = self.projects()
            if goals and (not data["goals"] or data["goals"][-1]["text"] != goals):
                data["goals"] = (data["goals"] + [{"t": now_stamp(), "text": goals}])[-100:]
                self._save_projects(data)

    def project_lines(self) -> str:
        """Their projects, for their instructions: what's going, its season, and the latest note on each."""
        lines = []
        for p in self.projects()["projects"]:
            if p["status"] != "going" or not p["notes"]:
                continue
            last = p["notes"][-1]
            lines.append(f"- {p['name']} ({p['season']}; started {p['started'][:10]}, {len(p['notes'])} notes; last on "
                         f"{last['t']}: {last['text'][:160]})")
        return "\n".join(lines[-self.MAX_PROJECTS:])

    # the last days, by actual date
    TIMELINE_KINDS = {"remember": "remembered", "diary": "diary", "wish": "wished", "project": "project",
                      "message": "wrote to their human", "read": "read", "wikipedia": "Wikipedia", "learn": "learnt",
                      "document": "was given a document", "persona": "changed", "feelings": "felt"}

    def timeline(self, days: int = 7, max_chars: int = 3000) -> str:
        """The last days in order, each under its actual date: what they did, and when their human talked to them.
        Anything older than a week is memory, not 'recent', so it isn't here."""
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d 00:00")
        by_day: dict = {}
        counts: dict = {}
        for row in self.activity(0, 100000):
            if row["t"] >= since and row["kind"] in self.TIMELINE_KINDS:
                if row["kind"] in ("diary", "learn", "feelings"):  # their own words are elsewhere; only that it happened
                    counts.setdefault(row["t"][:10], {}).setdefault(row["kind"], 0)
                    counts[row["t"][:10]][row["kind"]] += 1
                    continue
                by_day.setdefault(row["t"][:10], []).append(
                    f"{row['t'][11:16]} {self.TIMELINE_KINDS[row['kind']]}: {' '.join(row['text'].split())[:110]}")
        if self.chat_path.exists():
            for line in self.chat_path.read_text(encoding="utf-8").splitlines()[-400:]:
                try:
                    c = json.loads(line)
                except Exception:
                    continue
                if c.get("role") == "user" and c.get("t", "") >= since:
                    by_day.setdefault(c["t"][:10], []).append(f"{c['t'][11:16]} your human talked to you")
        out = []
        for d in sorted(set(by_day) | set(counts)):
            try:
                head = day_name(datetime.strptime(d, "%Y-%m-%d"))
            except ValueError:
                continue
            items = sorted(by_day.get(d, []))
            talked = [i for i in items if i.endswith("your human talked to you")]
            items = [i for i in items if i not in talked][-6:]
            for kind, n in sorted(counts.get(d, {}).items()):
                if kind != "feelings":
                    items.append((f"{n} diary entr{'y' if n == 1 else 'ies'} written" if kind == "diary"
                                  else f"{n} thing{'' if n == 1 else 's'} added to their notebook"))
            if talked:
                items.insert(0, f"{talked[0][:5]} your human talked to you ({len(talked)} message{'s' if len(talked) > 1 else ''})")
            out.append(f"{head}: " + "; ".join(items))
        text = "\n".join(out)
        while len(text) > max_chars and "\n" in text:
            text = text.split("\n", 1)[1]  # the oldest day goes first
        return text

    # chat log
    def append_chat(self, role: str, content: str, t: str = "", unprompted: bool = False) -> None:
        """unprompted: they wrote this to their human on their own, not as a reply."""
        row = {"t": t or now_stamp(), "role": role, "content": content}
        if unprompted:
            row["unprompted"] = True
        with self.chat_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def recent_chat(self, n: int = 12) -> list:
        if not self.chat_path.exists():
            return []
        rows = []
        for line in self.chat_path.read_text(encoding="utf-8").splitlines()[-n:]:
            try:
                row = json.loads(line)
                rows.append({"role": row["role"], "content": row["content"], "t": row.get("t", ""),
                             **({"unprompted": True} if row.get("unprompted") else {})})
            except Exception:
                continue
        while rows and rows[0]["role"] != "user":
            rows.pop(0)
        return rows

    # library: documents your human has shared (plain .md files, plus a small index and their notes)
    LIBRARY_MAX_CHARS = 2_000_000  # most whole books
    DOC_PART_CHARS = 360_000  # about a novel, and under 100,000 tokens, so most books are read in one go

    def _library_index(self) -> dict:
        try:
            return json.loads((self.library_dir / "index.json").read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _write_index(self, index: dict) -> None:
        (self.library_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")

    def parts_of(self, chars: int) -> int:
        return max(1, -(-chars // self.DOC_PART_CHARS))

    def save_document(self, name: str, text: str, pictures: list | None = None, skipped: dict | None = None,
                      kind: str = "document", shelved: bool = False, title: str = "", source: dict | None = None) -> dict:
        """Stores a shared document and returns its entry: id, title, chars, words, parts, added, and
        picture counts. pictures are {"kind", "mime", "data"} for markers ⟦1⟧, ⟦2⟧... in the text.
        title replaces the one made from the file name; source says where it came from (a book from Project
        Gutenberg: {"name": "Project Gutenberg", "gutenberg": 1342, "author": ...})."""
        with self._log_lock:
            self.library_dir.mkdir(exist_ok=True)
            title = " ".join(str(title).split()) or re.sub(r"[_\-]+", " ", Path(name).stem).strip() or "document"
            base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "document"
            slug, n = base, 2
            index = self._library_index()
            while slug in index or (self.library_dir / f"{slug}.md").exists():
                slug, n = f"{base}-{n}", n + 1
            text = text[: self.LIBRARY_MAX_CHARS]
            (self.library_dir / f"{slug}.md").write_text(text, encoding="utf-8")
            parts = self.parts_of(len(text))
            kept = set(int(n) for n in MARKER.findall(text))
            pictures = [(n, p) for n, p in enumerate(pictures or [], 1) if n in kept]
            entry = {"id": slug, "title": title[:80], "chars": len(text), "words": len(MARKER.sub(" ", text).split()),
                     "parts": parts, "added": now_stamp(), "summary": "",
                     # A book put on their shelf waits for them: no background reading or picture-looking until they open it
                     "notes_todo": [] if shelved else list(range(1, parts + 1)), "shelved": shelved,
                     "pictures": sum(1 for _, p in pictures if p["kind"] == "picture"),
                     "scanned_pages": sum(1 for _, p in pictures if p["kind"] == "page"),
                     "pictures_todo": len(pictures), "pictures_skipped": sum((skipped or {}).values()), "kind": kind}
            if source:
                entry["source"] = source
            if pictures:
                folder = self._pictures_dir(slug)
                folder.mkdir(exist_ok=True)
                items = {}
                for n, p in pictures:
                    name = f"{n}.{p['mime'].split('/')[1]}"
                    (folder / name).write_bytes(p["data"])
                    items[str(n)] = {"kind": p["kind"], "mime": p["mime"], "file": name}
                (folder / "index.json").write_text(json.dumps({"items": items, "todo": [n for n, _ in pictures]}),
                                                   encoding="utf-8")
            index[slug] = entry
            self._write_index(index)
            return entry

    CUT_WINDOW = 12_000  # how far back from the nominal end of a part to look for a better place to stop
    _CHAPTER = re.compile(r"(?im)^[ \t]*(?:#{1,3} \S[^\n]{0,80}|(?:chapter|part|book)[ \t]+(?:\d+|[ivxlcdm]+|one|two|three|"
                          r"four|five|six|seven|eight|nine|ten|eleven|twelve)\b[^\n]{0,60})$")

    def _cuts(self, text: str) -> list:
        """Where each part of a long document starts, plus the end. A part stops at a chapter heading if there's
        one near its end, otherwise at a paragraph break, otherwise at the end of a sentence: never mid-sentence,
        which they used to take for a broken file."""
        cuts = [0]
        for k in range(1, self.parts_of(len(text))):
            nominal = k * self.DOC_PART_CHARS
            low = max(cuts[-1] + 1, nominal - self.CUT_WINDOW)
            window = text[low:nominal]
            headings = list(self._CHAPTER.finditer(window))
            if headings:
                at = low + headings[-1].start()
            elif "\n\n" in window:
                at = low + window.rfind("\n\n") + 2
            else:
                ends = [window.rfind(mark) for mark in (". ", ".\n", "? ", "! ", "\n")]
                at = low + max(ends) + 1 if max(ends) >= 0 else nominal
            cuts.append(at)
        return cuts + [len(text)]

    # the reading record: kept by the program every time they open or read a part, so they can rely on it
    def note_read(self, doc_id: str, part: int) -> None:
        with self._log_lock:
            index = self._library_index()
            entry = index.get(str(doc_id).strip().lower())
            if not entry:
                return
            read = entry.setdefault("read", {})
            read[str(part)] = (read.get(str(part), []) + [now_stamp()])[-5:]
            if not entry.get("finished") and len(self._parts_read(entry)) >= self.parts_of(entry.get("chars", 0)):
                entry["finished"] = now_stamp()
            self._write_index(index)
        if entry.get("kind") != "picture":
            self.interests.visit("book", entry.get("title", ""))  # a book is one thing on their map, not one per part

    def _parts_read(self, entry: dict) -> list:
        """The parts they have read: those in the record, plus (for books from before the record was kept) those
        they have reading notes on."""
        read = {int(p) for p in entry.get("read", {}) if str(p).isdigit()}
        try:
            read |= {int(p) for p in json.loads(self._notes_path(entry["id"]).read_text(encoding="utf-8")) if p.isdigit()}
        except Exception:
            pass
        return sorted(p for p in read if 1 <= p <= self.parts_of(entry.get("chars", 0)))

    def progress(self, entry: dict) -> str:
        """Where they are with a document, in words: for their library list and their human's Library tab."""
        if entry.get("kind") == "picture":
            return ""
        if entry.get("shelved"):
            return "on your shelf, not opened yet"
        parts, read = self.parts_of(entry.get("chars", 0)), self._parts_read(entry)
        stamps = sorted(s for p in entry.get("read", {}).values() for s in p)
        last = f", last on {day(stamps[-1])}" if stamps else ""
        if not read:
            return "not read yet"
        if len(read) >= parts:
            when = day(entry.get("finished") or (stamps[-1] if stamps else ""))
            return ("read all of it" if parts == 1 else f"read all {parts} parts") + (f", finished {when}" if when else "")
        todo = [p for p in range(1, parts + 1) if p not in read]
        if read == list(range(1, len(read) + 1)):
            done = "part 1" if len(read) == 1 else f"parts 1 to {len(read)}"
        else:
            done = "parts " + ", ".join(map(str, read))
        return f"read {done} of {parts}{last}; part {todo[0]} is next"

    def next_part(self, doc_id: str):
        """The first part of a document they haven't read yet, or None."""
        entry = self._library_index().get(str(doc_id).strip().lower())
        if not entry:
            return None
        read = self._parts_read(entry)
        return next((p for p in range(1, self.parts_of(entry.get("chars", 0)) + 1) if p not in read), None)

    def set_summary(self, doc_id: str, summary: str) -> None:
        """Their summary of a whole book, once they have read every part (it replaces the summary of part 1)."""
        summary = " ".join(re.sub(r"\[\[|\]\]", "", summary).split())[:400]
        with self._log_lock:
            index = self._library_index()
            if summary and doc_id in index:
                index[doc_id]["summary"], index[doc_id]["whole_summary"] = summary, True
                self._write_index(index)

    def library_items(self) -> list:
        items = []
        for e in self._library_index().values():
            if (self.library_dir / f"{e['id']}.md").exists():
                e["progress"] = self.progress(e)
                e.setdefault("words", e.get("chars", 0) // 6)  # documents from before word counts were kept
                e["parts"] = self.parts_of(e.get("chars", 0))
                e.setdefault("summary", "")
                e.setdefault("notes_todo", [])
                for key in ("pictures", "scanned_pages", "pictures_todo", "pictures_skipped"):
                    e.setdefault(key, 0)
                e.setdefault("kind", "document")
                items.append(e)
        return sorted(items, key=lambda e: e["added"], reverse=True)

    def read_document(self, doc_id: str, part: int = 1, max_chars: int | None = None):
        """Returns (title, text, part, parts) or None. doc_id must be an id from the index.

        Long documents are split into parts; part is clamped to the ones that exist.
        """
        entry = self._library_index().get(str(doc_id).strip().lower())
        if not entry:
            return None
        path = self.library_dir / f"{entry['id']}.md"
        if not path.exists():
            return None
        text = path.read_text(encoding="utf-8")
        cuts = self._cuts(text)
        parts = max(1, len(cuts) - 1)
        part = min(max(1, part), parts)
        return entry["title"], self._show_pending(entry["id"], text[cuts[part - 1]:cuts[part]]), part, parts

    # pictures inside documents: kept until they have looked at them, then their descriptions replace the markers
    def _pictures_dir(self, doc_id: str) -> Path:
        return self.library_dir / f"{doc_id}.pictures"

    def _pictures_index(self, doc_id: str) -> dict:
        try:
            return json.loads((self._pictures_dir(doc_id) / "index.json").read_text(encoding="utf-8"))
        except Exception:
            return {"items": {}, "todo": []}

    def _show_pending(self, doc_id: str, text: str) -> str:
        if "\u27e6" not in text:
            return text
        items = self._pictures_index(doc_id)["items"]

        def show(m):
            kind = items.get(m.group(1), {}).get("kind")
            if kind == "page":
                return "[a scanned page you haven't read yet; you'll read it on your own in the background]"
            return "[a picture you haven't looked at yet]" if kind else ""
        return MARKER.sub(show, text)

    def pictures_todo(self, max_pictures: int = 20, max_pages: int = 5, max_bytes: int = 20_000_000):
        """The next batch to look at: (document id, "picture" or "page", [numbers]), oldest document first."""
        for e in sorted(self.library_items(), key=lambda e: e["added"]):
            if not e["pictures_todo"] or e.get("shelved"):  # a shelved book's pictures wait until they open it
                continue
            found = self._pictures_index(e["id"])
            todo = [n for n in found["todo"] if str(n) in found["items"]]
            if not todo:
                continue
            kind = found["items"][str(todo[0])]["kind"]
            batch, size = [], 0
            for n in todo:
                item = found["items"][str(n)]
                path = self._pictures_dir(e["id"]) / item["file"]
                bytes_ = path.stat().st_size if path.exists() else 0
                if item["kind"] != kind or len(batch) >= (max_pages if kind == "page" else max_pictures) or (
                        batch and size + bytes_ > max_bytes):
                    break
                batch.append(n)
                size += bytes_
            return e["id"], kind, batch
        return None

    def picture(self, doc_id: str, n: int):
        """(media type, bytes) of one picture still waiting to be looked at, or None."""
        item = self._pictures_index(doc_id)["items"].get(str(n))
        path = self._pictures_dir(doc_id) / item["file"] if item else None
        return (item["mime"], path.read_bytes()) if path and path.exists() else None

    def save_pictures(self, doc_id: str, numbers: list, seen: dict) -> int:
        """Puts what they saw (number -> description, or a page's words) into the document where each picture was.
        Anything they didn't manage is marked as unreadable, so it isn't tried forever. Returns how many are left."""
        with self._log_lock:
            index = self._library_index()
            entry = index.get(doc_id)
            path = self.library_dir / f"{doc_id}.md"
            if not entry or not path.exists():
                return 0
            found = self._pictures_index(doc_id)
            text = path.read_text(encoding="utf-8")
            for n in numbers:
                item = found["items"].pop(str(n), None)
                if not item:
                    continue
                said = re.sub(r"\[\[|\]\]", "", unmark(seen.get(n, ""))).strip()
                if item["kind"] == "page":
                    words = said[:20_000] or "[A scanned page that couldn't be read]"
                    text = text.replace(marker(n), f"\n{words}\n")
                else:
                    words = " ".join(said.split())[:600]
                    text = text.replace(marker(n), f"[Picture: {words}]" if words else "[A picture that couldn't be made out]")
                (self._pictures_dir(doc_id) / item["file"]).unlink(missing_ok=True)
            found["todo"] = [n for n in found["todo"] if str(n) in found["items"]]
            text = re.sub(r"\n{3,}", "\n\n", text).strip()[: self.LIBRARY_MAX_CHARS]
            path.write_text(text, encoding="utf-8")
            entry.update(chars=len(text), words=len(MARKER.sub(" ", text).split()), parts=self.parts_of(len(text)),
                         pictures_todo=len(found["todo"]))
            if found["todo"]:
                (self._pictures_dir(doc_id) / "index.json").write_text(json.dumps(found), encoding="utf-8")
            else:
                shutil.rmtree(self._pictures_dir(doc_id), ignore_errors=True)
                if entry.get("kind") == "picture":  # a picture they were sent: their description is all there is to note
                    said = " ".join(re.sub(r"\[\[|\]\]", "", unmark(seen.get(1, ""))).split())[:240]
                    entry["notes_todo"], entry["summary"] = [], entry.get("summary") or said
                else:
                    entry["notes_todo"] = list(range(1, entry["parts"] + 1))  # now they can read it all and make notes
            self._write_index(index)
            return len(found["todo"])

    # reading notes: they write these themselves, in the background, after a document is shared
    def _notes_path(self, doc_id: str) -> Path:
        return self.library_dir / f"{doc_id}.notes.json"

    def notes_todo(self):
        """The next (id, part) that still needs reading notes, or None. Every document gets its first
        notes (and so its summary) before any long book moves on to its later parts."""
        todo = [(e["notes_todo"][0], e["added"], e["id"]) for e in self.library_items()
                if e["notes_todo"] and not e["pictures_todo"] and not e.get("shelved")]  # pictures first, so their notes include them
        if not todo:
            return None
        part, _, doc_id = min(todo)
        return doc_id, part

    def take_off_shelf(self, doc_id: str, part: int | None = None) -> bool:
        """They have opened a book from their shelf: from now on it's like any other (its pictures are looked at and the
        part they opened gets reading notes in the background, so it has a summary in their library). Returns True if
        it was on the shelf."""
        with self._log_lock:
            index = self._library_index()
            entry = index.get(str(doc_id).strip().lower())
            if not entry or not entry.get("shelved"):
                return False
            entry["shelved"] = False
            entry["opened"] = now_stamp()
            parts = {part} if part else set(range(1, self.parts_of(entry.get("chars", 0)) + 1))  # None: the whole book
            entry["notes_todo"] = sorted(set(entry.get("notes_todo", [])) | parts)
            self._write_index(index)
            return True

    def queue_reading(self, doc_id: str, parts) -> None:
        """Adds parts of a long book they haven't read yet to their background reading, so they carry on reading it on
        their own. Parts they already have notes on aren't read again (they can still open them themselves any time)."""
        with self._log_lock:
            index = self._library_index()
            entry = index.get(str(doc_id).strip().lower())
            if not entry:
                return
            last = self.parts_of(entry.get("chars", 0))
            try:
                read = set(json.loads(self._notes_path(entry["id"]).read_text(encoding="utf-8")))
            except Exception:
                read = set()
            todo = set(entry.get("notes_todo", [])) | {p for p in parts if 1 <= p <= last and str(p) not in read}
            entry["notes_todo"] = sorted(todo)
            self._write_index(index)

    def save_notes(self, doc_id: str, part: int, notes: str, summary: str = "") -> None:
        with self._log_lock:
            index = self._library_index()
            entry = index.get(doc_id)
            if not entry:
                return
            path = self._notes_path(doc_id)
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                saved = {}
            # notes come from reading material, so they must never carry an action tag back into their prompt
            notes, summary = (re.sub(r"\[\[|\]\]", "", t) for t in (notes, summary))
            if notes:
                saved[str(part)] = notes[:6000]
                path.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
            entry["notes_todo"] = [p for p in entry.get("notes_todo", []) if p != part]
            if summary and not entry.get("summary"):
                entry["summary"] = summary[:240]
            self._write_index(index)

    def read_notes(self, doc_id: str) -> str:
        """All their notes on a document, part by part, or "" if they haven't made any."""
        try:
            saved = json.loads(self._notes_path(str(doc_id).strip().lower()).read_text(encoding="utf-8"))
        except Exception:
            return ""
        later = saved.pop("later", "")
        parts = sorted(saved.items(), key=lambda kv: int(kv[0]))
        text = parts[0][1] if len(parts) == 1 else "\n\n".join(f"Part {k}:\n{v}" for k, v in parts)
        if later:
            text = (text + "\n\n" if text else "") + "Added later:\n" + later
        return text

    def add_note(self, doc_id: str, note: str):
        """Adds one of their own notes to a document, e.g. after re-reading it. Returns the title, or None."""
        doc_id = str(doc_id).strip().lower()
        note = re.sub(r"\[\[|\]\]", "", " ".join(note.split()))[:600]
        with self._log_lock:
            entry = self._library_index().get(doc_id)
            if not entry or not note:
                return None
            path = self._notes_path(doc_id)
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                saved = {}
            lines = [l for l in saved.get("later", "").splitlines() if l][-59:]  # keep the newest 60
            saved["later"] = "\n".join(lines + [f"- {note}"])
            path.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
            return entry["title"]

    def search_document(self, doc_id: str, query: str, max_chars: int = 30_000):
        """Finds the passages about a topic. Returns (title, passages, how many passages matched) or None."""
        entry = self._library_index().get(str(doc_id).strip().lower())
        path = self.library_dir / f"{entry['id']}.md" if entry else None
        if not entry or not path.exists():
            return None
        passages, found = find_passages(path.read_text(encoding="utf-8"), query, max_chars)
        return entry["title"], passages, found

    def gutenberg_ids(self) -> dict:
        """{Project Gutenberg number: library id} for the books in their library that came from there."""
        return {int(e["source"]["gutenberg"]): e["id"] for e in self.library_items()
                if isinstance(e.get("source"), dict) and isinstance(e["source"].get("gutenberg"), int)}

    # ------------------------------------------------------------ book requests (Project Gutenberg)
    BOOK_REQUESTS_WAITING = 5

    def book_requests(self) -> list:
        try:
            data = json.loads(self.book_requests_path.read_text(encoding="utf-8"))
            return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []
        except Exception:
            return []

    def _save_book_requests(self, items: list) -> None:
        self.book_requests_path.write_text(json.dumps(items[-200:], ensure_ascii=False), encoding="utf-8")

    def add_book_request(self, book: dict) -> str:
        """They ask for a book. Returns "asked", "already asked" or "too many waiting"."""
        with self._log_lock:
            items = self.book_requests()
            waiting = [r for r in items if r.get("status") == "waiting"]
            if any(r.get("id") == book["id"] for r in waiting):
                return "already asked"
            if len(waiting) >= self.BOOK_REQUESTS_WAITING:
                return "too many waiting"
            items.append({"id": book["id"], "title": book["title"], "author": book.get("author", ""),
                          "status": "waiting", "asked": now_stamp()})
            self._save_book_requests(items)
            return "asked"

    def book_request(self, book_id: int) -> dict | None:
        return next((r for r in reversed(self.book_requests()) if r.get("id") == book_id), None)

    def answer_book_request(self, book_id: int, status: str, doc_id: str = "") -> dict | None:
        """Marks their waiting request for a book as "added" (on their shelf as doc_id) or "declined"."""
        with self._log_lock:
            items = self.book_requests()
            for r in reversed(items):
                if r.get("id") == book_id and r.get("status") == "waiting":
                    r["status"], r["answered"] = status, now_stamp()
                    if doc_id:
                        r["doc_id"] = doc_id
                    self._save_book_requests(items)
                    return dict(r)
            return None

    # ------------------------------------------------------------ their Wikisource shelf
    def _sources(self) -> dict:
        try:
            data = json.loads(self.source_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def note_source_read(self, title: str, address: str = "") -> list:
        """Records that they read a Wikisource page now. Returns when they had read it before."""
        with self._log_lock:
            data = self._sources()
            page = data.setdefault(title, {"reads": [], "notes": [], "url": address})
            before = list(page["reads"])
            page["reads"] = (before + [now_stamp()])[-50:]
            page["url"] = address or page.get("url", "")
            self.source_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self.interests.visit("source", title)
        return before

    def source_title(self, name: str):
        key = re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()
        return next((t for t in self._sources() if re.sub(r"[^a-z0-9]+", " ", t.lower()).strip() == key), None)

    def add_source_note(self, name: str, note: str):
        """Adds one of their notes to a Wikisource page they have read. Returns its title, or None."""
        note = " ".join(re.sub(r"\[\[|\]\]", "", str(note)).split())[:600]
        with self._log_lock:
            title = self.source_title(name)
            if not title or not note:
                return None
            data = self._sources()
            data[title]["notes"] = (data[title].get("notes", []) + [{"t": now_stamp(), "text": note}])[-40:]
            self.source_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return title

    def source_notes(self, title: str, max_chars: int = 2500) -> str:
        page = self._sources().get(title) or {}
        return "\n".join(f"- [{n['t']}] {n['text']}" for n in page.get("notes", []))[-max_chars:]

    def source_shelf(self) -> list:
        shelf = [{"title": t, "url": p.get("url") or "https://en.wikisource.org/wiki/" + t.replace(" ", "_"),
                  "reads": p.get("reads", []), "notes": p.get("notes", [])}
                 for t, p in self._sources().items() if p.get("reads")]
        return sorted(shelf, key=lambda a: a["reads"][-1], reverse=True)

    def source_shelf_lines(self, limit: int = 20) -> str:
        lines = []
        for a in self.source_shelf()[:limit]:
            times = "once" if len(a["reads"]) == 1 else f"{len(a['reads'])} times"
            notes = f"; {len(a['notes'])} of your notes" if a["notes"] else ""
            lines.append(f"- {a['title']} (read {times}, last on {day(a['reads'][-1])}{notes})")
        return "\n".join(lines)

    # ------------------------------------------------------------ artworks they have looked at
    def art_looks(self) -> dict:
        try:
            data = json.loads(self.art_looks_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def note_art_look(self, item: dict) -> None:
        """Keeps the words about an artwork they looked at (never the picture), so they can draw after it later."""
        with self._log_lock:
            data = self.art_looks()
            old = data.pop(item["id"], {})
            data[item["id"]] = {k: item.get(k, "") for k in ("id", "title", "artist", "date", "medium", "collection",
                                                             "image")}
            data[item["id"]]["looks"] = (old.get("looks", []) + [now_stamp()])[-20:]
            keep = dict(list(data.items())[-300:])
            self.art_looks_path.write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")

    def discard_document(self, doc_id: str) -> None:
        with self._log_lock:
            index = self._library_index()
            if index.pop(doc_id, None) is not None:
                (self.library_dir / f"{doc_id}.md").unlink(missing_ok=True)
                self._notes_path(doc_id).unlink(missing_ok=True)
                shutil.rmtree(self._pictures_dir(doc_id), ignore_errors=True)
                self._write_index(index)
