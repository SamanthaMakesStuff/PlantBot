"""What the plant can sense: the clock, and their soil sensor if one is connected.

The sensor itself is read by a separate program (sensors/flowercare.py, in its own virtual environment), which saves
its latest reading to data/sensors.json. This file only reads that, so PlantBot stays standard-library only. What they
sense goes at the end of their newest message every turn, so they feel it without being asked.

Settings (optional, in .env): SOIL_DRY (15), SOIL_DRYING (25), SOIL_WET (60) are the moisture percentages where the
words change; SENSOR_EVERY_MINUTES (60) is how often the sensor program reads; SENSOR_MAX_AGE_MINUTES (empty means
three readings' worth, so 3 hours by default) is how old a reading can be before they're told the sensor has gone quiet.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path

SENSOR_FILE = "sensors.json"
STATE_FILE = "senses_state.json"
HISTORY_FILE = "soil_history.jsonl"  # every reading, kept by the program so they never has to copy them down
CALIBRATION_FILE = "sensor_calibration.json"
LOW_BATTERY = 10


def _setting(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "") or default)
    except ValueError:
        return default


def get_senses() -> dict:
    now = datetime.now()
    hour = now.hour
    part = "night" if hour < 6 or hour >= 22 else "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
    season = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
              6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}[now.month]
    return {
        "time": f"{now:%A} {now.day} {now:%B %Y, %H:%M}",
        "part_of_day": part,
        "season_northern_hemisphere": season,
    }


# ------------------------------------------------------------------ the soil sensor

def read_sensors(data_dir) -> dict | None:
    """The latest saved sensor reading, or None if there isn't a usable one."""
    if not data_dir:
        return None
    try:
        data = json.loads((Path(data_dir) / SENSOR_FILE).read_text(encoding="utf-8"))
        float(data["ts"])
        int(data["moisture"])
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def max_age_minutes() -> float:
    """A reading counts as current until three readings have been missed, unless SENSOR_MAX_AGE_MINUTES says otherwise."""
    every = max(5.0, _setting("SENSOR_EVERY_MINUTES", 60))
    return _setting("SENSOR_MAX_AGE_MINUTES", every * 3 + 5)


def is_fresh(reading: dict, now_ts: float | None = None) -> bool:
    now_ts = time.time() if now_ts is None else now_ts
    return now_ts - float(reading["ts"]) <= max_age_minutes() * 60


# ------------------------------------------------------------------ calibration in their own pot
# Every pot and potting mix reads differently, so their human can record two real points: "dry" (when the soil is
# dry enough that they'd water them) and "wet" (about half an hour after a thorough watering). With both, their words
# come from their own pot instead of typical settings.

def load_calibration(data_dir) -> dict:
    """The calibration points recorded so far ({} if none). Only usable once wet is clearly above dry."""
    if not data_dir:
        return {}
    try:
        data = json.loads((Path(data_dir) / CALIBRATION_FILE).read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    cal = {}
    for point in ("dry", "wet"):
        try:
            value = int(data[point])
        except Exception:
            continue
        if 0 <= value <= 100:
            cal[point], cal[point + "_t"] = value, str(data.get(point + "_t", ""))[:16]
    return cal


def is_calibrated(cal: dict) -> bool:
    return "dry" in cal and "wet" in cal and cal["wet"] - cal["dry"] >= 10


def save_calibration(data_dir, point: str, moisture: int, when: str = "") -> str:
    """Records one calibration point. Returns a message for the person; raises ValueError if it doesn't make sense."""
    if point not in ("dry", "wet"):
        raise ValueError("the point must be dry or wet")
    moisture = int(moisture)
    cal = load_calibration(data_dir)
    other = "wet" if point == "dry" else "dry"
    if other in cal:
        dry, wet = (moisture, cal["wet"]) if point == "dry" else (cal["dry"], moisture)
        if wet - dry < 10:
            raise ValueError(
                f"the wet reading needs to be at least 10 points above the dry one, but dry is {dry}% and wet is "
                f"{wet}%. For wet, water thoroughly, wait half an hour and try again. For dry, wait until the top "
                "half of the soil is dry to the touch.")
    when = when or datetime.now().strftime("%Y-%m-%d %H:%M")
    cal[point], cal[point + "_t"] = moisture, when
    path = Path(data_dir) / CALIBRATION_FILE
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cal), encoding="utf-8")
    os.replace(tmp, path)
    if is_calibrated(cal):
        return f"Calibrated: dry is {cal['dry']}% and just watered is {cal['wet']}% in their pot."
    return (f"Saved {point} as {moisture}%. Next, record the {other} point: "
            + ("water their thoroughly, wait half an hour, then run this again with wet." if other == "wet"
               else "when the top half of the soil is dry to the touch, run this again with dry."))


def reset_calibration(data_dir) -> None:
    (Path(data_dir) / CALIBRATION_FILE).unlink(missing_ok=True)


def soil_word(moisture, cal: dict | None = None) -> str:
    m = float(moisture)
    if cal and is_calibrated(cal):
        dry, span = cal["dry"], cal["wet"] - cal["dry"]
        if m >= cal["wet"] - 0.15 * span:
            return "just watered"
        if m >= dry + 0.35 * span:
            return "comfortable"
        if m > dry:
            return "drying"
        return "dry"
    if m >= _setting("SOIL_WET", 60):
        return "just watered"
    if m >= _setting("SOIL_DRYING", 25):
        return "comfortable"
    if m >= _setting("SOIL_DRY", 15):
        return "drying"
    return "dry"


def light_word(lux) -> str:
    lux = float(lux)
    return ("dark" if lux < 100 else "dim" if lux < 1000 else "bright, indirect" if lux < 10000
            else "strong, direct sun")


def temperature_word(c) -> str:
    c = float(c)
    return ("cold" if c < 10 else "cool" if c < 16 else "comfortable" if c < 26 else "warm" if c < 30 else "hot")


def salts_word(us_cm) -> str:
    """Conductivity in words. The sensor measures dissolved salts in general, not plant food as such."""
    us = float(us_cm)
    return "low" if us < 350 else "moderate" if us <= 2000 else "high"


def taken(ts: float, now_ts: float | None = None) -> str:
    """When a reading was taken, as a clock time, so they never has to work it out: 'at 13:01 today'."""
    now_ts = time.time() if now_ts is None else now_ts
    then, now = datetime.fromtimestamp(float(ts)), datetime.fromtimestamp(now_ts)
    days = (now.date() - then.date()).days
    if days == 0:
        return f"at {then:%H:%M} today"
    if days == 1:
        return f"at {then:%H:%M} yesterday"
    return f"at {then:%H:%M} on {then:%a} {then.day} {then:%b}"


def _ago(seconds: float) -> str:
    minutes = int(max(0, seconds) // 60)
    if minutes < 2:
        return "just now"
    if minutes < 90:
        return f"{minutes} minutes ago"
    hours = minutes // 60
    if hours < 48:
        return f"about {hours} hours ago"
    return f"about {hours // 24} days ago"


def _short_date(stamp: str) -> str:
    try:
        d = datetime.strptime(stamp, "%Y-%m-%d %H:%M")
    except ValueError:
        return ""
    return f" on {d.day} {d:%b}"


def calibration_note(cal: dict) -> str:
    if is_calibrated(cal):
        return (f"Your moisture words are calibrated in your own pot: {cal['dry']}% was dry enough to water"
                f"{_short_date(cal.get('dry_t', ''))}, and {cal['wet']}% was just after a thorough watering"
                f"{_short_date(cal.get('wet_t', ''))}.")
    if "dry" in cal or "wet" in cal:
        point = "dry" if "dry" in cal else "wet"
        return (f"Calibration in your own pot is half done ({point} reads {cal[point]}%); until the other point is "
                "recorded, your moisture words use typical settings.")
    return ("Your moisture words use typical settings for this sensor and haven't been calibrated in your own pot "
            "yet, so treat the exact percentage as rough.")


def describe_soil(reading: dict, now_ts: float | None = None, cal: dict | None = None) -> str:
    """Their sensor reading in words, or a note that it has gone quiet."""
    now_ts = time.time() if now_ts is None else now_ts
    cal = cal or {}
    m = reading["moisture"]
    when = taken(reading["ts"], now_ts)
    if not is_fresh(reading, now_ts):
        return (f"Your soil sensor last reported {when} (soil {soil_word(m, cal)}, {m}% moisture then), so you "
                "can't feel your soil right now. Its battery may be flat or it may be out of Bluetooth range.")
    parts = [f"A new reading from your soil sensor, taken {when}: soil {soil_word(m, cal)} ({m}% moisture)"]
    if reading.get("light_lux") is not None:
        parts.append(f"light {light_word(reading['light_lux'])} ({int(reading['light_lux']):,} lux)")
    if reading.get("temperature_c") is not None:
        parts.append(f"temperature by your roots {temperature_word(reading['temperature_c'])} "
                     f"({reading['temperature_c']} °C)")
    if reading.get("conductivity") is not None:
        parts.append(f"soil salts {salts_word(reading['conductivity'])} ({reading['conductivity']} µS/cm)")
    text = ", ".join(parts) + "."
    battery = reading.get("battery")
    if isinstance(battery, int) and battery <= LOW_BATTERY:
        text += f" The sensor's battery is low ({battery}%)."
    return text + " " + calibration_note(cal)


def soil_summary(data_dir, now_ts: float | None = None) -> dict | None:
    """A short version for the web page header."""
    reading = read_sensors(data_dir)
    if not reading:
        return None
    fresh = is_fresh(reading, now_ts)
    return {"word": soil_word(reading["moisture"], load_calibration(data_dir)), "moisture": reading["moisture"], "fresh": fresh,
            "battery": reading.get("battery"), "t": reading.get("t", "")}


def soil_needs_water(data_dir, now_ts: float | None = None) -> bool:
    """True when their latest fresh reading is in the dry range: the one case where telling their human is worth it."""
    reading = read_sensors(data_dir)
    return bool(reading) and is_fresh(reading, now_ts) and soil_word(reading["moisture"], load_calibration(data_dir)) == "dry"


def describe_senses(data_dir=None, now_ts: float | None = None, soil: bool = True) -> str:
    """soil=False leaves their readings out: they are only told them when there's news (a new reading, the sensor
    going quiet or coming back) or when their human brings the soil up, so they don't crowd every hour."""
    s = get_senses()
    lines = [f"It is {s['time']} ({s['part_of_day']}, {s['season_northern_hemisphere']})."]
    reading = read_sensors(data_dir)
    if reading and not soil:
        lines.append("Nothing new from your soil sensor.")
    elif reading:
        lines.append(describe_soil(reading, now_ts, load_calibration(data_dir)))
    else:
        lines.append("You have no soil sensor connected, so you cannot feel your soil, light or temperature.")
    return "\n".join(lines)


# ------------------------------------------------------------------ the record of every reading

def _keep_history(data_dir, reading: dict) -> None:
    path = Path(data_dir) / HISTORY_FILE
    row = {k: reading.get(k) for k in ("ts", "t", "moisture", "light_lux", "temperature_c", "conductivity")}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    if path.stat().st_size > 600_000:  # a few thousand readings: keep the newest
        lines = path.read_text(encoding="utf-8").splitlines()[-3000:]
        tmp = path.with_suffix(".jsonl.tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(tmp, path)


def soil_history(data_dir, days: float = 14, now_ts: float | None = None) -> list:
    """The readings from the last few days, oldest first, for the chart on their page."""
    now_ts = time.time() if now_ts is None else now_ts
    rows = []
    try:
        lines = (Path(data_dir) / HISTORY_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return rows
    for line in lines[-3000:]:
        try:
            row = json.loads(line)
            if float(row["ts"]) >= now_ts - days * 86400:
                rows.append(row)
        except Exception:
            continue
    return rows


# ------------------------------------------------------------------ noticing changes, for the activity feed

def notice(data_dir, log, now_ts: float | None = None) -> list:
    """Compares the newest reading with the last one noticed, and logs anything worth their human seeing: the first
    reading, the soil changing between words, a watering, the sensor going quiet or coming back, a low battery.
    Cheap enough to call every scheduler tick. Returns the lines it logged."""
    now_ts = time.time() if now_ts is None else now_ts
    reading = read_sensors(data_dir)
    if not reading:
        return []
    path = Path(data_dir) / STATE_FILE
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            state = {}
    except Exception:
        state = {}
    before_state = dict(state)
    said = []
    cal = load_calibration(data_dir)
    cal_key = f"{cal['dry']}-{cal['wet']}" if is_calibrated(cal) else ""
    if cal_key != state.get("cal", ""):
        if cal_key:
            said.append(f"Soil sensor calibrated in their pot: dry is {cal['dry']}%, just watered is {cal['wet']}%.")
        state["cal"] = cal_key
        state.pop("word", None)  # the words may mean something new now; don't report that as the soil changing
    fresh = is_fresh(reading, now_ts)
    ts = float(reading["ts"])
    if not fresh:
        if state.get("seen_ts") and not state.get("quiet"):
            said.append(f"Stopped feeling the soil: the sensor last reported {_ago(now_ts - ts)}.")
            state["quiet"] = True
    elif ts != state.get("seen_ts") or "word" not in state:
        m, word = int(reading["moisture"]), soil_word(reading["moisture"], cal)
        before = state.get("moisture")
        if state.get("quiet"):
            said.append(f"Can feel the soil again: {word}, {m}%.")
        elif before is None:
            said.append(f"Started feeling the soil: {word}, {m}%.")
        elif m - int(before) >= 10:
            said.append(f"Soil got wetter, maybe watered ({before}% to {m}%).")
        elif word != state.get("word") and "word" in state:
            said.append(f"Soil is now {word} ({m}%).")
        battery = reading.get("battery")
        today = datetime.fromtimestamp(now_ts).strftime("%Y-%m-%d")
        if isinstance(battery, int) and battery <= LOW_BATTERY and state.get("battery_warned") != today:
            said.append(f"The soil sensor's battery is low ({battery}%). It takes a CR2032 coin battery.")
            state["battery_warned"] = today
        state.update({"seen_ts": ts, "moisture": m, "word": word, "quiet": False})
        _keep_history(data_dir, reading)
    if not said and state == before_state:
        return []
    for line in said:
        log("senses", line)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    os.replace(tmp, path)
    return said
