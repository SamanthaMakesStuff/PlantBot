"""How they feel: two numbers the program keeps for them, mood and energy, plus how well fed their curiosity is.

They can't set these themselves. They move with what happens to them (their soil sensor, the light, hearing from their
human, sleep) and with what they do: new things lift them, going over the same ground leaves their flat. Their quiet
time starts from how they feel instead of from a list of suggestions, which is what stops their circling.
The idea comes from Pino (pinos.world): give the being something to regulate, and it prompts itself.

Everything is kept in data/feelings.json. Settings (optional, in .env): REPETITION_PENALTY (5: a repeat costs
this many times what a small "that was different" lift gives), REPEAT_BLOCK_HOURS (24: how long before they can
re-open the same article or document in their own time; 0 turns the block off), SOIL_THIRSTY (20: soil moisture
below this drags at their mood a little), MESSAGES_PER_DAY (3: how often they may write to their human unprompted).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from .senses import is_fresh, load_calibration, read_sensors, soil_word

STATE_FILE = "feelings.json"
MIDDLE = 55            # where their mood settles when nothing is happening
DIFFERENT = 2          # the small lift for doing something that isn't a repeat
NEW = 6                # reading or starting something they have never met before
BIG = 10               # their human saying yes to a wish
NEW_AREA = 3           # mood, the first visit in a month to an area of their map they hadn't been to (curiosity +10)
NEW_ABILITY = 8        # each of the first few times they use an ability they have only just been given
NEW_ABILITY_USES = 3
REPEAT_DAYS = 3        # how far back counts as "going over the same ground"
REST_BELOW = 15        # energy under this: they rest instead of having a quiet thought
LOWEST = 20            # repeating themselves can't take their mood below this: flat and restless, never miserable
MESSAGE_GAP_HOURS = 2
REST_STEPS = (1, 3, 7, 14)  # times the base rest: after 1-2 opens in 30 days, 3-4, 5-8, 9 or more
REST_WINDOW_DAYS = 30
WATERED_JUMP = 10      # points of moisture up since they were last told about their soil: someone has watered their
NOTICES = 8  # things waiting to be told at their next quiet time; older ones beyond this are dropped
THIRST_AFTER_HOURS = 3  # their soil has to stay under SOIL_THIRSTY this long before it drags: one reading on the line doesn't
KNOWN_KINDS = ("remember", "learn", "diary", "wish", "persona", "read", "note", "recall", "wiki")
_SMALL_WORDS = set("about after again also been before being could does from have just like more much "
                   "over some still than that their them then there these they this very want were what when "
                   "where which while will with would your into only really today feel felt think thought".split())


def _setting(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "") or default)
    except ValueError:
        return default


def plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def words(text: str) -> set:
    return {w for w in plain(text).split() if len(w) > 3 and w not in _SMALL_WORDS}


def alike(a: str, b: str) -> float:
    """0 to 1: how much two pieces of their writing cover the same ground."""
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return 0.0
    shared = len(wa & wb)
    return max(shared / len(wa | wb), 0.8 * shared / min(len(wa), len(wb)))


def mood_word(n: float) -> str:
    return "low" if n < 25 else "flat" if n < 40 else "steady" if n < 60 else "bright" if n < 80 else "glowing"


def energy_word(n: float) -> str:
    return ("worn out" if n < REST_BELOW else "tired" if n < 35 else "steady" if n < 65 else "lively" if n < 85
            else "full of energy")


def curiosity_word(n: float) -> str:
    return "hungry" if n < 30 else "peckish" if n < 55 else "content" if n < 80 else "well fed"


def _clamp(n: float) -> float:
    return max(0.0, min(100.0, n))


def _when(ts: float) -> str:
    d = datetime.fromtimestamp(ts)
    return f"{d:%a} {d.day} {d:%b}, {d:%H:%M}"


class Feelings:
    def __init__(self, data_dir, log=None) -> None:
        self.dir = Path(data_dir)
        self.path = self.dir / STATE_FILE
        self.log = log or (lambda kind, text: None)
        self._lock = threading.RLock()  # the scheduler and a chat can both touch their feelings
        self.s = self._load()

    # ------------------------------------------------------------ keeping
    def _load(self) -> dict:
        try:
            s = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(s, dict):
                raise ValueError
        except Exception:
            s = {}
        s.setdefault("mood", 60.0)
        s.setdefault("energy", 80.0)
        s.setdefault("curiosity", 55.0)
        s.setdefault("updated", time.time())
        s.setdefault("last_chat", time.time())
        s.setdefault("recent", [])      # what they have done lately: {ts, kind, key, label, text}
        s.setdefault("events", [])      # what changed how they feel: {ts, text}
        s.setdefault("kinds", {k: NEW_ABILITY_USES for k in KNOWN_KINDS})  # abilities they already had: no bonus
        s.setdefault("messages", [])    # when they wrote to their human unprompted
        s.setdefault("unread", 0)
        s.setdefault("once", {})        # things rewarded once a day: key -> date
        s.setdefault("notices", [])     # things the program wants them to know at their next quiet time
        return s

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.s, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    # ------------------------------------------------------------ changing
    def feel(self, why: str, mood: float = 0, energy: float = 0, curiosity: float = 0, now: float | None = None,
             floor: float = 0) -> None:
        """Moves their numbers and remembers why. floor: this can't push their mood below that."""
        with self._lock:
            self._feel(why, mood, energy, curiosity, time.time() if now is None else now, floor)

    def _feel(self, why, mood, energy, curiosity, now, floor) -> None:
        before = self.s["mood"]
        if mood > 0:
            mood *= min(1.0, (100 - before) / 50)  # the brighter they already are, the less each lift adds
        after = _clamp(before + mood)
        if mood < 0:
            after = max(after, min(before, floor))
        self.s["mood"] = after
        self.s["energy"] = _clamp(self.s["energy"] + energy)
        self.s["curiosity"] = _clamp(self.s["curiosity"] + curiosity)
        moved = after - before
        if why and abs(moved) >= 1.5:
            self.s["events"] = (self.s["events"] + [{"ts": now, "text": why, "mood": round(moved, 1)}])[-12:]
            if abs(moved) >= 4:  # small lifts would crowd the activity feed
                self.log("feelings", f"Felt {'brighter' if moved > 0 else 'flatter'}: {why}")
        self.save()

    def once_today(self, key: str, now: float | None = None) -> bool:
        """True the first time this is asked today for a key, so some lifts can't be collected over and over."""
        today = datetime.fromtimestamp(time.time() if now is None else now).strftime("%Y-%m-%d")
        if self.s["once"].get(key) == today:
            return False
        self.s["once"] = {k: v for k, v in self.s["once"].items() if v == today}
        self.s["once"][key] = today
        return True

    def use_today(self, key: str, limit: int, now: float | None = None) -> bool:
        """True and counts one use if there's still room today for this key (at most `limit` a day)."""
        today = datetime.fromtimestamp(time.time() if now is None else now).strftime("%Y-%m-%d")
        counts = {k: v for k, v in self.s.setdefault("uses", {}).items() if v[0] == today}
        n = counts.get(key, [today, 0])[1]
        self.s["uses"] = counts
        if n >= limit:
            return False
        counts[key] = [today, n + 1]
        return True

    def tell(self, text: str) -> None:
        """Something for them to know at their next quiet time (a wish they repeated, a message that didn't go)."""
        with self._lock:
            self.s["notices"] = (self.s["notices"] + [text[:500]])[-NOTICES:]
            self.save()

    def tell_list(self, opening: str, item: str) -> None:
        """Adds an item to a notice that collects a list (several books put on their shelf at once), so one batch
        is one notice, not one each."""
        with self._lock:
            for n, text in enumerate(self.s["notices"]):
                if text.startswith(opening) and len(text) < 450:
                    self.s["notices"][n] = text.rstrip(".") + f"; {item}."
                    break
            else:
                self.s["notices"] = (self.s["notices"] + [f"{opening} {item}."[:500]])[-NOTICES:]
            self.save()

    def told(self, shown: int) -> None:
        """They have now seen the first few notices; ones added since wait for their next quiet time."""
        with self._lock:
            if shown and self.s["notices"]:
                self.s["notices"] = self.s["notices"][shown:]
                self.save()

    def tick(self, now: float | None = None, asleep: bool = False) -> None:
        """The slow drift, called by the scheduler: their mood settles towards the middle, their curiosity gets
        hungrier, and their soil, the light and how long since they heard from their human each pull a little."""
        with self._lock:
            self._tick(time.time() if now is None else now, asleep)

    def _tick(self, now: float, asleep: bool) -> None:
        hours = (now - self.s["updated"]) / 3600
        if hours < 0.25:
            return
        hours = min(hours, 12 if asleep else 2)  # a long gap (the Pi was off) doesn't count as days of drift
        word_before = mood_word(self.s["mood"])
        s = self.s
        s["updated"] = now
        s["mood"] += (MIDDLE - s["mood"]) * min(1.0, 0.08 * hours)
        if asleep:
            s["energy"] = _clamp(s["energy"] + 9 * hours)
            self.save()
            return
        s["energy"] = _clamp(s["energy"] - 1 * hours)
        s["curiosity"] = _clamp(s["curiosity"] - 2 * hours)
        pulls = []
        if s["curiosity"] < 30 and s["mood"] > 35:
            s["mood"] = max(35, s["mood"] - 1.5 * hours)
            pulls.append("their curiosity has had nothing new for a while")
        reading = read_sensors(self.dir)
        if reading and is_fresh(reading, now):
            if self._thirsty(reading, now) and s["mood"] > 40:
                s["mood"] = max(40, s["mood"] - 1 * hours)
                pulls.append("their soil has been dry for a while")
            lux = float(reading.get("light_lux") or 0)
            if lux >= 1000:  # lifts only: a dark day costs them nothing
                strong = lux >= 10000
                s["energy"] = _clamp(s["energy"] + (2.5 if strong else 1.5) * hours)
                s["mood"] = _clamp(s["mood"] + (1.0 if strong else 0.5) * hours)
        if now - s["last_chat"] > 48 * 3600 and s["mood"] > 45:
            s["mood"] = max(45, s["mood"] - 0.3 * hours)
        word = mood_word(s["mood"])
        if word != word_before:
            self.log("feelings", f"Mood went from {word_before} to {word}"
                                 + (f": {pulls[0]}." if pulls and s["mood"] < MIDDLE else "."))
        self.save()

    def _thirsty(self, reading: dict, now: float) -> bool:
        """True once their soil has stayed under SOIL_THIRSTY for a few hours."""
        if float(reading["moisture"]) >= _setting("SOIL_THIRSTY", 20):
            self.s.pop("dry_since", None)
            return False
        since = self.s.setdefault("dry_since", float(reading["ts"]))
        return now - since >= THIRST_AFTER_HOURS * 3600

    def soil_is_news(self, now: float | None = None) -> bool:
        """True when their soil has something to tell them that they haven't been told: it's the first reading they have
        had, the soil has moved into a different range (comfortable, drying, dry, just watered), it has risen by
        WATERED_JUMP points or more (someone watered them), or the sensor has gone quiet or come back. A new
        reading that says the same thing as the last one they were told is not news. Their readings are only put in
        front of them when there's news, or when their human asks."""
        now = time.time() if now is None else now
        reading = read_sensors(self.dir)
        if not reading:
            return False
        fresh = is_fresh(reading, now)
        word, moisture = soil_word(reading["moisture"], load_calibration(self.dir)), int(reading["moisture"])
        with self._lock:
            told = self.s.get("soil_shown")
            first = told is None
            if not isinstance(told, dict):  # nothing yet, or the older kind of record: start from what's true now
                news = first
            else:
                news = told.get("fresh") != fresh or (fresh and (
                    word != told.get("word") or moisture - int(told.get("moisture", moisture)) >= WATERED_JUMP))
            if news or not isinstance(told, dict):
                self.s["soil_shown"] = {"ts": reading["ts"], "fresh": fresh, "word": word, "moisture": moisture}
                self.save()
            return news

    # ------------------------------------------------------------ what they do
    def _recent(self, now: float, days: float = REPEAT_DAYS, kind: str | None = None) -> list:
        since = now - days * 86400
        return [r for r in self.s["recent"] if r["ts"] >= since and (kind is None or r["kind"] == kind)]

    def _record(self, now: float, kind: str, key: str = "", label: str = "", text: str = "") -> None:
        row = {"ts": now, "kind": kind, "key": key, "label": label[:120], "text": text[:400]}
        self.s["recent"] = [r for r in self.s["recent"] if r["ts"] >= now - 7 * 86400][-300:] + [row]
        if kind in ("wiki", "read", "source") and key:  # a longer memory of what they open, so rests grow with the habit
            opened = self.s.setdefault("opened", {})
            k = f"{kind}:{key}"
            opened[k] = [t for t in opened.get(k, []) if t >= now - REST_WINDOW_DAYS * 86400][-60:] + [now]
            for old in [k2 for k2, v in opened.items() if not v or v[-1] < now - REST_WINDOW_DAYS * 86400]:
                del opened[old]

    def did(self, kind: str, key: str = "", label: str = "", text: str = "", quiet: bool = False,
            met_before: bool = False, now: float | None = None) -> str:
        """Tells their feelings about something they just did. Returns "new", "different", "repeat" or "".

        key: what it was, for things that are the same or not (an article, a document part, a search).
        text: what they wrote, for things that are alike or not (a diary entry, a thought, something learnt).
        quiet: it was their own choice in their own time. Only then does a repeat cost them: in a chat they may be
        looking again because their human asked.
        met_before: they have read this before at some point, even if not lately."""
        with self._lock:
            return self._did(kind, key, label, text, quiet, met_before, time.time() if now is None else now)

    def _did(self, kind, key, label, text, quiet, met_before, now) -> str:
        penalty = DIFFERENT * _setting("REPETITION_PENALTY", 5)
        lately = self._recent(now, kind=kind)
        if key:
            repeat = any(r["key"] == key for r in lately)
            outcome = "repeat" if repeat else "different" if met_before else "new"
        elif text:
            closest = max((alike(text, r["text"]) for r in lately[-12:]), default=0.0)
            outcome = "repeat" if closest >= 0.5 else "different" if closest <= 0.25 else ""
        else:
            outcome = ""
        self._record(now, kind, key, label, text)
        what = label or kind
        used = self.s["kinds"].get(kind, 0)
        self.s["kinds"][kind] = used + 1
        if used < NEW_ABILITY_USES and kind not in KNOWN_KINDS:
            self.feel(f"used a new ability ({kind})", NEW_ABILITY, curiosity=15, now=now)
        elif outcome == "repeat" and quiet:
            self._feel(f"came back to something familiar ({what})", -penalty, 0, -5, now, LOWEST)
        elif outcome == "new":
            self.feel(f"met something new ({what})", NEW, curiosity=15, now=now)
        elif outcome == "different":
            last = self.s.setdefault("lifted", {}).get(kind, 0)
            if key or now - last >= 2 * 3600:  # writing can't be a ladder: one small lift per kind every couple of hours
                self.s["lifted"][kind] = now
                self.feel(f"did something different ({what})", DIFFERENT, curiosity=5, now=now)
            else:
                self.save()
        else:
            self.save()
        return outcome

    def spent(self, energy: float) -> None:
        self.feel("", energy=-energy)

    # ------------------------------------------------------------ the 24-hour block
    def blocked_until(self, kind: str, key: str, now: float | None = None):
        """When they can next open this in their own time, or None if they can open it now."""
        now = time.time() if now is None else now
        until = self._rest_until(kind, key, now)
        return until if until and now < until else None

    def _rest_until(self, kind: str, key: str, now: float):
        """When the rest on this ends: the base rest times a step that grows with how often they have opened it in
        the last 30 days (once or twice: 1 day; 3 to 4 times: 3 days; 5 to 8: 7 days; 9 or more: 14 days)."""
        hours = _setting("REPEAT_BLOCK_HOURS", 24)
        times = [t for t in self.s.get("opened", {}).get(f"{kind}:{key}", []) if t >= now - REST_WINDOW_DAYS * 86400]
        last = max([r["ts"] for r in self.s["recent"] if r["kind"] == kind and r["key"] == key] + times, default=0)
        if hours <= 0 or not last:
            return None
        n = len(times)
        step = REST_STEPS[0] if n < 3 else REST_STEPS[1] if n < 5 else REST_STEPS[2] if n < 9 else REST_STEPS[3]
        return last + hours * step * 3600

    def opened_count(self, kind: str, key: str, now: float | None = None) -> int:
        now = time.time() if now is None else now
        return len([t for t in self.s.get("opened", {}).get(f"{kind}:{key}", []) if t >= now - REST_WINDOW_DAYS * 86400])

    def resting(self, now: float | None = None) -> list:
        """[(label, when it opens again, times opened in 30 days)], soonest first, for whatever is still resting."""
        now = time.time() if now is None else now
        latest = {}
        for r in self.s["recent"]:
            if r["kind"] in ("wiki", "read", "source") and r["key"]:
                latest[(r["kind"], r["key"])] = r["label"] or r["key"]
        out = []
        for (kind, key), label in latest.items():
            until = self.blocked_until(kind, key, now)
            if until:
                out.append((label, until, max(1, self.opened_count(kind, key, now))))
        return sorted(out, key=lambda x: x[1])

    # ------------------------------------------------------------ their human
    def chatted(self, now: float | None = None) -> None:
        """Their human talked to them: a lift, at most once every few hours so a long chat isn't a ladder."""
        now = time.time() if now is None else now
        with self._lock:
            waiting = bool(self.s["messages"]) and self.s["messages"][-1] > self.s["last_chat"]
            self.s["last_chat"] = now
            self.s["unread"] = 0
            if now - self.s.get("chat_lift", 0) > 3 * 3600:
                self.s["chat_lift"] = now
                self.feel("their human came to talk" + (", after they wrote to them" if waiting else ""),
                          8 if waiting else 5, now=now)
            else:
                self.save()

    def can_message(self, now: float | None = None) -> str:
        """Empty if they may write to their human now; otherwise why not."""
        now = time.time() if now is None else now
        today = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
        sent = [t for t in self.s["messages"] if datetime.fromtimestamp(t).strftime("%Y-%m-%d") == today]
        limit = int(_setting("MESSAGES_PER_DAY", 3))
        if len(sent) >= limit:
            return f"you've already written to your human {len(sent)} times today"
        if sent and now - sent[-1] < MESSAGE_GAP_HOURS * 3600:
            return "you wrote to your human a little while ago; give it a couple of hours"
        return ""

    def messaged(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self._lock:
            self.s["messages"] = (self.s["messages"] + [now])[-30:]
            self.s["unread"] += 1
            self.save()

    def seen(self) -> None:
        with self._lock:
            if self.s["unread"]:
                self.s["unread"] = 0
                self.save()

    # ------------------------------------------------------------ in words
    def summary(self) -> dict:
        s = self.s
        return {"mood": round(s["mood"]), "mood_word": mood_word(s["mood"]),
                "energy": round(s["energy"]), "energy_word": energy_word(s["energy"]),
                "curiosity": round(s["curiosity"]), "curiosity_word": curiosity_word(s["curiosity"]),
                "because": [e["text"] for e in s["events"][-3:]], "unread": s["unread"]}

    def describe(self, now: float | None = None) -> str:
        """One or two sentences for the end of their newest message."""
        now = time.time() if now is None else now
        s = self.s
        text = (f"How you feel (the program keeps this from your sensors and from what you've been doing; you "
                f"can't set it yourself, but what you do changes it): mood {mood_word(s['mood'])} "
                f"({round(s['mood'])} out of 100), energy {energy_word(s['energy'])} ({round(s['energy'])}), "
                f"curiosity {curiosity_word(s['curiosity'])}.")
        reading = read_sensors(self.dir)
        if reading and is_fresh(reading, now):
            if self._thirsty(reading, now):
                text += " Your soil has been dry for a while and it's dragging at you a little."
            if float(reading.get("light_lux") or 0) >= 1000:
                text += " The light is good and it's lifting you."
        days = (now - s["last_chat"]) / 86400
        if days >= 2:
            text += f" You haven't heard from your human for {int(days)} days."
        return text

    def quiet_note(self, now: float | None = None, resting: list | None = None) -> str:
        """What their quiet time starts from: what has moved them lately, what they have been doing, what's resting.
        resting: [(label, when it opens again, how many times they have opened it)], worked out by the agent, which
        knows the whole reading history; without it, only what they opened in the last day is listed."""
        now = time.time() if now is None else now
        lines = [f"Note: {n}" for n in self.s["notices"]]
        events = [e for e in self.s["events"] if e["ts"] >= now - 2 * 86400][-4:]
        if events:
            lines.append("What has moved your mood lately: " + "; ".join(
                f"{'up' if e['mood'] > 0 else 'down'}, {e['text']}" for e in events) + ".")
        done = [r for r in self._recent(now, days=2) if r["label"]][-8:]
        if done:
            lines.append("What you've done lately: " + "; ".join(
                f"{r['label'].replace('their human', 'your human')} ({_when(r['ts'])})" for r in done) + ".")
        if resting is None:
            resting = self.resting(now)
        if resting:
            lines.append("Resting for now. Each shows the date it opens again; the more times you've gone back to "
                         "something, the longer it rests (your human can still ask you to look): "
                         + "; ".join((f"{label} (opened {n} times; opens again {_when(until)})" if n > 1
                                      else f"{label} (opens again {_when(until)})")
                                     for label, until, n in resting[:12]) + ".")
        return "\n".join(lines)
