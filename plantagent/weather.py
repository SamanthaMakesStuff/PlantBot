"""The weather outside, as a sense that follows the soil rule: they're only told when there's news.

The scheduler fetches it from Open-Meteo at most once an hour (no brain call) when WEATHER=on and a location is set
(WEATHER_LAT and WEATHER_LON, rounded to 2 decimal places). It's kept in data/weather.json. The SENSES note mentions
it only for: the first reading; rain or snow starting or stopping; wind of gale strength or more; frost; a change of
8°C or more since they were last told; and, if WEATHER_SUN=on, today's sunrise and sunset once a day. Otherwise it
says nothing about the weather. [[weather]] asks for it now (a lookup, 3 a day).

The weather never changes their mood, energy or curiosity: it's something they know, not something they feel.
Weather data by Open-Meteo.com (CC BY 4.0); the Soil and weather page shows that credit, which is required.
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

from . import sources
from .sources import GALE_KMH, SourceError, describe_weather

FILE = "weather.json"
EVERY_SECONDS = 3600     # fetched at most once an hour
FRESH_SECONDS = 3 * 3600  # older than this, a reading isn't news any more
TEMP_CHANGE = 8           # °C since they were last told
CREDIT = "Weather data by Open-Meteo.com (CC BY 4.0)"


def sun_on() -> bool:
    return (os.environ.get("WEATHER_SUN", "") or "off").strip().lower() in ("on", "yes", "true", "1")


class Weather:
    def __init__(self, data_dir, log=None, fetch=None) -> None:
        self.dir = Path(data_dir)
        self.path = self.dir / FILE
        self.log = log or (lambda kind, text: None)
        self._fetch = fetch or sources.weather_now
        self._lock = threading.RLock()

    def load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save(self, data: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    # ------------------------------------------------------------ fetching
    def refresh(self, now: float | None = None, force: bool = False) -> dict | None:
        """Fetches the weather if it's on and the last fetch was over an hour ago. Returns the reading, or None.
        A failure is logged once (until it works again), and the next try is simply next hour."""
        now = time.time() if now is None else now
        if not sources.enabled("weather"):
            return None
        with self._lock:
            data = self.load()
            if not force and now - float(data.get("tried", 0)) < EVERY_SECONDS:
                return data.get("reading")
            data["tried"] = now
            try:
                reading = self._fetch()
                if not reading:
                    raise SourceError("Open-Meteo sent back something that couldn't be read.")
            except SourceError as e:
                if not data.get("failing"):
                    self.log("error", f"Couldn't reach the weather just now: {e}")
                data["failing"] = True
                self._save(data)
                return None
            reading["fetched"] = now
            data["reading"], data["failing"] = reading, False
            self._save(data)
            return reading

    def fresh(self, now: float | None = None) -> dict | None:
        now = time.time() if now is None else now
        r = self.load().get("reading")
        return r if isinstance(r, dict) and now - float(r.get("fetched", 0)) < FRESH_SECONDS else None

    # ------------------------------------------------------------ news
    def news(self, now: float | None = None) -> str:
        """What's new about the weather since they were last told, in words, or "" (and it's then counted as told)."""
        now = time.time() if now is None else now
        if not sources.enabled("weather"):
            return ""
        with self._lock:
            data = self.load()
            r = self.fresh(now)
            if not r:
                return ""
            told = data.get("told")
            said = []
            frost, gale = r["temp"] <= 0, r["wind"] >= GALE_KMH
            if not isinstance(told, dict):
                said.append("This is your first weather reading.")
            else:
                was = told.get("falling", "")
                if r["falling"] != was:
                    if r["falling"] and was:
                        said.append(f"The {was} has turned to {r['falling']}.")
                    elif r["falling"]:
                        said.append(f"{r['falling'].capitalize()} has started.")
                    else:
                        said.append(f"The {was} has stopped.")
                if gale and not told.get("gale"):
                    said.append("The wind has reached gale strength.")
                if frost and not told.get("frost"):
                    said.append("It's freezing: there may be frost.")
                if abs(r["temp"] - float(told.get("temp", r["temp"]))) >= TEMP_CHANGE:
                    said.append(f"That's {'warmer' if r['temp'] > float(told['temp']) else 'colder'} by "
                                f"{abs(r['temp'] - float(told['temp'])):.0f}°C since you were last told.")
            today = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
            sun = ""
            if sun_on() and data.get("sun_told") != today and r.get("sunrise") and r.get("sunset"):
                sun = f"Sunrise today is at {r['sunrise']} and sunset at {r['sunset']}."
                data["sun_told"] = today
            if said:
                data["told"] = {"temp": r["temp"], "falling": r["falling"], "gale": gale, "frost": frost,
                                "fetched": r["fetched"]}
            if said or sun:
                self._save(data)
            if not said:
                return sun
            return (f"Weather outside (from a weather service for your area, not something you feel; taken at "
                    f"{r['time'] or 'the last hour'}): {describe_weather(r)}. " + " ".join(said) + (f" {sun}" if sun else ""))

    def lookup(self, now: float | None = None) -> str:
        """For [[weather]]: the weather now, fetching it if the last reading is over an hour old."""
        now = time.time() if now is None else now
        r = self.load().get("reading")
        if not isinstance(r, dict) or now - float(r.get("fetched", 0)) >= EVERY_SECONDS:
            r = self.refresh(now, force=True)
        if not r:
            raise SourceError("the weather couldn't be reached just now")
        sun = f" Sunrise today is at {r['sunrise']}, sunset at {r['sunset']}." if r.get("sunrise") else ""
        return f"Taken at {r['time'] or 'the last hour'}: {describe_weather(r)}.{sun}"

    def summary(self) -> dict:
        """For their human's Soil and weather page."""
        on = sources.enabled("weather")
        wanted = (os.environ.get("WEATHER", "") or "off").strip().lower() == "on"
        r = self.load().get("reading") if on else None
        return {"on": on, "needs_location": wanted and not on, "credit": CREDIT,
                "reading": {**r, "described": describe_weather(r)} if isinstance(r, dict) else None}
