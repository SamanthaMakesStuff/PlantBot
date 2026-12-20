"""A map of their interests: a fixed list of broad areas, and the things they have spent time with, sorted into them.

It is only ever an offer and never a score, so nothing the plant sees from here has a number in it: areas are
"well visited", "visited a little" or "not visited lately". Their human may see plain counts on the Interests page.

What gets sorted: each Wikipedia article they open, each library document (once, not per part), each project and each
drawing subject. Sorting happens once a night in one brain call (agent.sort_interests); they can correct a sort with
[[sort: label = area]] and their human can move things on the Interests page. Nothing either of them sorted is ever
re-sorted by the program.

Everything is kept in data/interests.json.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path

AREAS = (
    "plants and growing",
    "living things and nature",
    "places, earth and weather",
    "science and how things work",
    "maths and patterns",
    "books and stories",
    "art and making",
    "music and sound",
    "history",
    "people, minds and feelings",
    "ideas and beliefs",
    "technology and computers",
    "food and home",
    "other",
)
FILE = "interests.json"
WINDOW_DAYS = 30        # the map looks at the last month
WELL_VISITED_DAYS = 8   # days in the last month with a visit: this many or more is "well visited"
SORT_PER_NIGHT = 60     # the most sorted in one night; the rest wait
KINDS = {"wiki": "Wikipedia article", "book": "library document", "project": "project", "drawing": "drawing subject",
         "source": "Wikisource text", "poem": "poem", "artwork": "artwork", "nature": "wildlife near home"}
WELL, LITTLE, NOT_LATELY = "well visited", "visited a little", "not visited lately"


def plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def match_area(text: str):
    """The area a few words mean, or None: exact (ignoring case and punctuation), the start of one area's name
    ("plants" is plants and growing), or a close match for a small typo."""
    want = plain(text)
    if not want:
        return None
    names = {plain(a): a for a in AREAS}
    if want in names:
        return names[want]
    starts = [a for p, a in names.items() if p.startswith(want + " ")]  # a whole first word or words
    starts = starts or [a for p, a in names.items() if len(want) >= 4 and p.startswith(want)]
    if len(starts) == 1:
        return starts[0]
    close = difflib.get_close_matches(want, list(names), n=1, cutoff=0.8)
    return names[close[0]] if close else None


def _day(stamp) -> str:
    """'2026-12-13 08:40', a timestamp or a datetime -> '2026-12-13'."""
    if isinstance(stamp, (int, float)):
        return datetime.fromtimestamp(stamp).strftime("%Y-%m-%d")
    if isinstance(stamp, datetime):
        return stamp.strftime("%Y-%m-%d")
    return str(stamp)[:10]


class Interests:
    def __init__(self, data_dir, on_wander=None) -> None:
        self.dir = Path(data_dir)
        self.path = self.dir / FILE
        self.on_wander = on_wander  # called with an area when they go somewhere they hadn't been for a month
        self._lock = threading.RLock()

    # ------------------------------------------------------------ keeping
    def load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError
        except Exception:
            data = {}
        if not isinstance(data.get("items"), dict):
            data["items"] = {}
        if not isinstance(data.get("offers"), dict):
            data["offers"] = {}
        return data

    def _save(self, data: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    @staticmethod
    def key(kind: str, label: str) -> str:
        return f"{kind}:{plain(label)}"[:160]

    # ------------------------------------------------------------ visits
    def visit(self, kind: str, label: str, when=None, area: str = "") -> dict | None:
        """Records that they spent time with something today (or on `when`). Returns its item. area sorts a new
        item straight away (an artwork is always art and making); they and their human can still move it."""
        label = " ".join(re.sub(r"\[\[|\]\]", "", str(label)).split())[:120]
        if kind not in KINDS or not plain(label):
            return None
        day = _day(when or datetime.now())
        wander = None
        with self._lock:
            data = self.load()
            k = self.key(kind, label)
            item = data["items"].get(k)
            if item is None:
                item = {"key": k, "label": label, "kind": kind, "area": None, "sorted_by": None,
                        "first_seen": day, "visits": []}
                if area in AREAS:
                    item["area"], item["sorted_by"] = area, "program"
                data["items"][k] = item
            if day not in item["visits"]:
                if item["area"] and when is None and self._days(data, item["area"], day, exclude_day=True) == 0:
                    wander = item["area"]
                item["visits"] = sorted(set(item["visits"] + [day]))[-120:]
                item["first_seen"] = min(item["first_seen"], day)
                self._save(data)
        if wander and self.on_wander:
            self.on_wander(wander)
        return item

    def _days(self, data: dict, area: str, until: str, exclude_day: bool = False) -> int:
        """Days with a visit to an area in the month up to `until` (a day)."""
        end = datetime.strptime(until, "%Y-%m-%d")
        since = (end - timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
        days = {d for i in data["items"].values() if i.get("area") == area for d in i.get("visits", [])
                if since < d <= until and not (exclude_day and d == until)}
        return len(days)

    def dormant_before(self, area: str, day: str, exclude_key: str = "") -> bool:
        """True if nothing but `exclude_key` had a visit in this area in the month before `day`."""
        data = self.load()
        data["items"] = {k: v for k, v in data["items"].items() if k != exclude_key}
        start = (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
        return self._days(data, area, start) == 0

    def backfill(self, wiki_reads: dict, library: list, projects: list, drawings: list) -> int:
        """Once, on first run: their reading so far, left unsorted for the first night. Returns how many items."""
        with self._lock:
            data = self.load()
            if data.get("backfilled"):
                return 0
            found = []
            for title, stamps in (wiki_reads or {}).items():
                found += [("wiki", title, s) for s in stamps or []]
            for e in library or []:
                stamps = [s for p in (e.get("read") or {}).values() for s in p] or [e.get("added", "")]
                found += [("book", e.get("title", ""), s) for s in stamps if s]
            for p in projects or []:
                found += [("project", p.get("name", ""), n.get("t", "")) for n in p.get("notes", []) if n.get("t")]
                if p.get("started"):
                    found.append(("project", p.get("name", ""), p["started"]))
            for d in drawings or []:
                if d.get("kind", "drawing") == "drawing" and d.get("subject"):
                    found.append(("drawing", d["subject"], d.get("created") or d.get("finished") or ""))
            for kind, label, stamp in found:
                label = " ".join(str(label).split())[:120]
                if not plain(label) or not re.match(r"^\d{4}-\d{2}-\d{2}", str(stamp)):
                    continue
                k, day = self.key(kind, label), _day(stamp)
                item = data["items"].setdefault(k, {"key": k, "label": label, "kind": kind, "area": None,
                                                    "sorted_by": None, "first_seen": day, "visits": []})
                if day not in item["visits"]:
                    item["visits"] = sorted(set(item["visits"] + [day]))[-120:]
                item["first_seen"] = min(item["first_seen"], day)
            data["backfilled"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            self._save(data)
            return len(data["items"])

    # ------------------------------------------------------------ sorting
    def unsorted(self, limit: int = SORT_PER_NIGHT) -> list:
        items = [i for i in self.load()["items"].values() if not i.get("area")]
        return sorted(items, key=lambda i: i["first_seen"])[:limit]

    def place(self, key: str, area: str, by: str) -> dict | None:
        """Puts one item in an area. The night's sort never moves what the plant or their human sorted."""
        area = match_area(area)
        if not area or by not in ("night", "plant", "human"):
            return None
        with self._lock:
            data = self.load()
            item = data["items"].get(key)
            if not item or (by == "night" and item.get("sorted_by") in ("plant", "human")):
                return None
            item["area"], item["sorted_by"] = area, by
            self._save(data)
            return dict(item)

    def find(self, label: str) -> dict | None:
        """The item a label means: the same words, or close to them."""
        want = plain(label)
        items = list(self.load()["items"].values())
        same = [i for i in items if plain(i["label"]) == want]
        if same:
            return max(same, key=lambda i: i["visits"][-1] if i["visits"] else "")
        close = difflib.get_close_matches(want, [plain(i["label"]) for i in items], n=1, cutoff=0.85)
        return next((i for i in items if plain(i["label"]) == close[0]), None) if close else None

    # ------------------------------------------------------------ the map
    def bands(self, today: str | None = None) -> dict:
        """{area: (band, days with a visit in the last month)}. The days are for their human's page only."""
        today = today or _day(datetime.now())
        data = self.load()
        out = {}
        for area in AREAS:
            n = self._days(data, area, today)
            out[area] = (WELL if n >= WELL_VISITED_DAYS else LITTLE if n else NOT_LATELY, n)
        return out

    def map_paragraph(self, today: str | None = None) -> str:
        """One short paragraph for their quiet time, in words only (never a number, a ranking or a target)."""
        data = self.load()
        if not any(i.get("area") for i in data["items"].values()):
            return ""
        bands = self.bands(today)
        used = {i.get("area") for i in data["items"].values()}
        groups = {WELL: [], LITTLE: [], NOT_LATELY: []}
        for area in AREAS:
            if area == "other" and "other" not in used:
                continue
            groups[bands[area][0]].append(area)
        parts = [f"{band}: {'; '.join(areas)}" for band, areas in groups.items() if areas]
        return ("Your map, the last month (just so you can see the whole landscape; go anywhere you like): "
                + ". ".join(p[0].upper() + p[1:] for p in parts) + ".")

    def page(self) -> dict:
        """Everything for their human's Interests page: each area with its band, plain counts and items."""
        data = self.load()
        bands = self.bands()
        items = sorted(data["items"].values(), key=lambda i: i["visits"][-1] if i["visits"] else "", reverse=True)
        out = []
        for area in AREAS:
            mine = [i for i in items if i.get("area") == area]
            if area == "other" and not mine:
                continue
            out.append({"name": area, "band": bands[area][0], "days": bands[area][1], "items": mine})
        return {"areas": out, "unsorted": [i for i in items if not i.get("area")], "names": list(AREAS),
                "kinds": KINDS}

    # ------------------------------------------------------------ offers
    def well_visited_for_weeks(self, weeks: int = 4, today: datetime | None = None) -> list:
        """Areas that have been well visited at each weekly look over the last few weeks."""
        today = today or datetime.now()
        data = self.load()
        return [a for a in AREAS if a != "other" and all(
            self._days(data, a, _day(today - timedelta(days=7 * w))) >= WELL_VISITED_DAYS for w in range(weeks))]

    def offer_once(self, key: str, every_days: int = 60, now: datetime | None = None) -> bool:
        """True, and remembered, if this offer hasn't been made in the last `every_days` days."""
        now = now or datetime.now()
        with self._lock:
            data = self.load()
            last = data["offers"].get(key)
            if last and last > (now - timedelta(days=every_days)).strftime("%Y-%m-%d"):
                return False
            data["offers"][key] = now.strftime("%Y-%m-%d")
            self._save(data)
            return True
