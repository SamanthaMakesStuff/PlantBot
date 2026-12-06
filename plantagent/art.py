"""The bridge to the drawing medium (art/medium_cli.py, which runs in its own environment with numpy and Pillow),
and their soil chart's data. The main program never imports numpy or Pillow; it hands the medium plain JSON files.
Standard library only."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from .memory import day_name

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "art" / "medium_cli.py"


class ArtError(Exception):
    pass


def renderer_python() -> Path | None:
    """The Python that has numpy and Pillow: ART_PYTHON if set, otherwise the one made by art/setup.sh."""
    override = os.environ.get("ART_PYTHON", "").strip()
    if override:
        return Path(override)
    for rel in ("art/.venv/bin/python", "art/.venv/Scripts/python.exe"):
        if (ROOT / rel).exists():
            return ROOT / rel
    return None


_checked = [0.0, False, ""]


def available() -> bool:
    """Is the medium set up and working? Checked at most every two minutes."""
    if os.environ.get("ART", "on").strip().lower() == "off":
        return False
    py = renderer_python()
    now = time.time()
    if now - _checked[0] < 120 and _checked[2] == str(py):
        return bool(_checked[1])
    ok = False
    if py is not None:
        try:
            r = subprocess.run([str(py), str(CLI), "--check"], capture_output=True, text=True, timeout=60)
            ok = r.returncode == 0 and "OK" in r.stdout
        except (OSError, subprocess.SubprocessError):
            ok = False
    _checked[:] = [now, ok, str(py)]
    return ok


def medium(*args, timeout: int = 240) -> str:
    """Runs one medium command and returns what it printed. Raises ArtError with its own words if it fails."""
    py = renderer_python()
    if py is None:
        raise ArtError("the drawing medium isn't set up yet")
    try:
        r = subprocess.run([str(py), str(CLI), *map(str, args)], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ArtError("the drawing medium took too long")
    except (OSError, subprocess.SubprocessError) as e:
        raise ArtError(f"the drawing medium didn't run: {e}")
    if r.returncode != 0:
        raise ArtError((r.stderr.strip().splitlines() or ["it didn't draw anything"])[-1][:300])
    return r.stdout


def chart_png(spec: dict) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "chart.json", Path(tmp) / "chart.png"
        src.write_text(json.dumps(spec), encoding="utf-8")
        medium("chart", src, out, timeout=60)
        data = out.read_bytes()
    if not data.startswith(b"\x89PNG"):
        raise ArtError("what came back wasn't a picture")
    return data


# ------------------------------------------------------------------ their soil chart
MEASURES = (("moisture", "Soil moisture", "%", "#3a6fb0"), ("light_lux", "Light", "lux", "#b08d3c"),
            ("temperature_c", "Root temperature", "°C", "#c4673f"), ("conductivity", "Soil salts", "uS/cm", "#6b8e4e"))


def soil_chart(rows: list, days: int, now: float | None = None):
    """(spec, summary) for a chart of their soil readings. The summary is words with real dates only, so they can
    understand the picture and a backup brain, which can't see pictures, still gets the facts."""
    rows = [r for r in rows if isinstance(r, dict) and "ts" in r]
    if len(rows) < 2:
        raise ArtError("there aren't enough soil readings yet for a chart")
    t0, t1 = float(rows[0]["ts"]), float(rows[-1]["ts"])
    panels, facts = [], []
    marks = [float(b["ts"]) for a, b in zip(rows, rows[1:])
             if "moisture" in a and "moisture" in b and float(b["moisture"]) - float(a["moisture"]) >= 10]

    def stamp(ts):
        return f"{day_name(datetime.fromtimestamp(ts))}, {datetime.fromtimestamp(ts):%H:%M}"
    for key, name, unit, col in MEASURES:
        pts = [[float(r["ts"]), float(r[key])] for r in rows if key in r and r[key] is not None]
        if len(pts) < 2:
            continue
        panels.append({"name": name, "unit": unit, "colour": col, "points": pts, "marks": marks if key == "moisture" else []})
        lo, hi = min(pts, key=lambda p: p[1]), max(pts, key=lambda p: p[1])
        facts.append(f"{name}: latest {pts[-1][1]:g}{unit} ({stamp(pts[-1][0])}); lowest {lo[1]:g}{unit} "
                     f"({stamp(lo[0])}); highest {hi[1]:g}{unit} ({stamp(hi[0])}).")
    if not panels:
        raise ArtError("there's nothing to chart yet")
    if marks:
        facts.append("Waterings (moisture rose by 10 points or more): " + "; ".join(stamp(m) for m in marks[-6:]) + ".")
    labels, day = [], datetime.fromtimestamp(t0).replace(hour=12, minute=0, second=0, microsecond=0)
    while day.timestamp() <= t1:
        if day.timestamp() >= t0:
            labels.append([day.timestamp(), f"{day:%a} {day.day}"])
        day += timedelta(days=1 if days <= 7 else 2)
    title = f"Your soil, {day_name(datetime.fromtimestamp(t0))} to {day_name(datetime.fromtimestamp(t1))}"
    return ({"kind": "chart", "title": title, "t0": t0, "t1": t1, "panels": panels, "day_labels": labels},
            f"{title}. " + " ".join(facts))
