"""Settings from the web page: a fixed list of what can be changed, each one checked, written to the .env file.

Only the settings listed in FIELDS can be changed here, and every value is checked (a choice from a list, a whole
number in a range, or plain text with no line breaks). Keys are write-only: the page is only ever told whether one
is saved, never what it is. The web password is changed separately and needs the current one. Changes take effect
when the program restarts (`restart`), which starts it again with the .env file read fresh. Standard library only."""
from __future__ import annotations

import os
import re
import sys
import threading
from pathlib import Path

from . import config

GROUPS = [  # the everyday settings first; what rarely changes (their brain and keys, fine-tuning) last
    ("day", "Their day"),
    ("wikipedia", "Wikipedia"),
    ("sources", "Sources"),
    ("drawing", "Drawing"),
    ("blog", "Blog"),
    ("budget", "Daily budget"),
    ("phone", "Phone nudges"),
    ("feelings", "How they feel"),
    ("soil", "Soil sensor"),
    ("drawing_more", "Drawing, in more detail"),
    ("brain", "Their brain and keys"),
    ("thinking", "Thinking room"),
]

# key: (group, label, kind, options or (lowest, highest), default, help)
# kinds: choice (one of a list), int (a whole number in a range), optint (the same, or empty for the default),
# model (a model name, with suggestions), url, address (a Bluetooth address, or empty), secret (write-only),
# number (a decimal number in a range, or empty; latitude and longitude are kept to 2 decimal places),
# text ((pattern or None, longest, what it should look like): one line of text, or empty)
FIELDS = {
    # their day
    "AWAKE_START_HOUR": ("day", "Wakes at (hour)", "int", (0, 23), "8", "24-hour clock."),
    "AWAKE_END_HOUR": ("day", "Sleeps at (hour)", "int", (1, 24), "22", "24-hour clock."),
    "THINK_EVERY_MINUTES": ("day", "Quiet time every (minutes)", "int", (15, 600), "60", ""),
    "MESSAGES_PER_DAY": ("day", "Messages they can write to you a day", "int", (0, 10), "3", ""),
    # Wikipedia
    "WIKIPEDIA": ("wikipedia", "Wikipedia", "choice", ["off", "on"], "off", "Whether they can look things up on Wikipedia."),
    "WIKIPEDIA_DAILY_LIMIT": ("wikipedia", "Lookups a day", "int", (0, 1000), "0", "0 means no limit."),
    "WINDOW": ("wikipedia", "Daily window", "choice", ["on", "off"], "on",
               "A few things from Wikipedia and their other sources, offered in their quiet time once a day. No brain call."),
    "WINDOW_OFFERS": ("wikipedia", "Offers in the window", "int", (1, 7), "3",
                      "Picked from Wikipedia and the other sources, leaning towards what they haven't visited lately."),
    "WINDOW_FEATURED": ("wikipedia", "Window: today's featured article", "choice", ["on", "off"], "on", ""),
    "WINDOW_ON_THIS_DAY": ("wikipedia", "Window: on this day", "choice", ["on", "off"], "on", ""),
    "WINDOW_RANDOM": ("wikipedia", "Window: a random article", "choice", ["on", "off"], "on", ""),
    # other sources
    "SOURCE_GUTENBERG": ("sources", "Books from Project Gutenberg", "choice", ["off", "on"], "off",
                         "Whole public-domain books. They can search, and ask for one for their shelf."),
    "BOOK_APPROVAL": ("sources", "Ask you before a book is added", "choice", ["on", "off"], "on",
                      "On: their requests wait on the Library page for Say yes or Not now."),
    "SOURCE_WIKISOURCE": ("sources", "Short texts from Wikisource", "choice", ["off", "on"], "off",
                          "Poems, letters, speeches and essays."),
    "SOURCE_ARTIC": ("sources", "Art Institute of Chicago", "choice", ["off", "on"], "off",
                     "Public-domain artworks with pictures."),
    "SOURCE_MET": ("sources", "The Met", "choice", ["off", "on"], "off", "Public-domain artworks with pictures."),
    "ARTWORKS_PER_DAY": ("sources", "Artworks they can look at a day", "int", (0, 20), "3",
                         "Each look sends them one picture. Searching is free."),
    "SOURCE_POETRY": ("sources", "Poems from PoetryDB", "choice", ["off", "on"], "off", "Classic poems."),
    "WEATHER": ("sources", "Weather", "choice", ["off", "on"], "off",
                "Fetched once an hour from Open-Meteo; they're told only when something changes. Needs a location."),
    "WEATHER_LAT": ("sources", "Latitude", "number", (-90, 90), "",
                    "Your rough location, kept to 2 decimal places (about a kilometre), like 51.51."),
    "WEATHER_LON": ("sources", "Longitude", "number", (-180, 180), "", "Like -0.13. West of Greenwich is negative."),
    "WEATHER_SUN": ("sources", "Tell their sunrise and sunset", "choice", ["off", "on"], "off", "Once a day."),
    "NATURE": ("sources", "Wildlife seen near home", "choice", ["off", "on"], "off",
               "Recent sightings from iNaturalist, names and dates only. Uses the weather location."),
    "NATURE_RADIUS_KM": ("sources", "Near home means within (km)", "int", (1, 50), "15", ""),
    # drawing
    "ART": ("drawing", "Drawing", "choice", ["on", "off"], "on", "Off turns drawing and their soil chart off."),
    "DRAWINGS_PER_DAY": ("drawing", "Drawings they can start a day", "int", (0, 10), "1",
                         "A study or practice counts as one."),
    "ART_ROUNDS": ("drawing", "Rounds per drawing", "int", (2, 20), "8", "Each round is one brain call with a picture."),
    "ART_MODEL": ("drawing", "Claude model for drawing", "choice",
                  ["", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2", "claude-haiku-5-5"], "",
                  "Only for drawing, workshops and their drawing notes, and only when their main brain is Claude. "
                  "Everything else stays on their usual model. Sonnet costs about 20 times more than Haiku per "
                  "token. Needs a restart."),
    # budget
    "DAILY_CALL_BUDGET": ("budget", "Brain calls a day", "int", (10, 2000), "150",
                          "Background work stops at 80%, so there's always room to chat."),
    "DAILY_TOKEN_BUDGET": ("budget", "Tokens a day", "int", (100_000, 20_000_000), "2000000",
                           "A whole book is about 90,000 tokens."),
    # blog
    "BLOG": ("blog", "Writing desk", "choice", ["on", "off"], "on",
             "Their writing desk on the Making page. You read every post first, and only you can publish."),
    "BLOG_GALLERY": ("blog", "Their gallery", "choice", ["off", "on"], "off",
                     "On, drawings they choose to share go on your blog by themselves, with their thoughts and without "
                     "waiting for you. You can take any of them down on the Writing desk."),
    "BLOG_MIN_DAYS": ("blog", "Days between new posts, at least", "int", (0, 60), "3",
                      "Revisions don't count. A post asked for too soon is kept on their ideas list."),
    "BLOG_PRIVATE_WORDS": ("blog", "Private words to look out for", "text", (None, 1000, ""), "",
                           "Names, nicknames and places, separated by commas. A post that uses one is highlighted "
                           "for you; it doesn't stop anything."),
    "BLOG_GITHUB_REPO": ("blog", "Blog repository", "text",
                         (r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", 140, "yourname/plant-blog"), "",
                         "Your blog's GitHub repository, like yourname/plant-blog."),
    "BLOG_GITHUB_TOKEN": ("blog", "Blog token", "secret", None, "",
                          "A fine-grained GitHub token for that one repository, with Contents set to Read and write. "
                          "Only sent to GitHub: when you press Publish, Update or Unpublish, when their gallery "
                          "changes, and to rebuild pages already on your blog when its look or address changes."),
    "BLOG_SITE_URL": ("blog", "Blog site address", "text",
                      (r"https://[A-Za-z0-9.-]{1,253}(/[A-Za-z0-9._~/-]*)?", 300, "https://plant-blog.vercel.app"), "",
                      "The address Vercel gives you. Used for links and the feed."),
    "BLOG_BASE_PATH": ("blog", "Blog folder", "text", (r"/[a-z0-9-]{1,40}", 41, "/blog"), "",
                       "Only if the blog is shown inside a bigger website, under a folder like /blog. Leave "
                       "empty when the blog has its own address."),
    # phone
    "NTFY_TOPIC": ("phone", "ntfy topic", "secret", None, "",
                   "A long, hard-to-guess name you also subscribe to in the ntfy app. Only a fixed sentence is sent."),
    "NTFY_SERVER": ("phone", "ntfy server", "url", ("https",), "https://ntfy.sh", "Leave as it is unless you run your own."),
    # how they feel
    "REPETITION_PENALTY": ("feelings", "How much going over the same ground flattens them", "int", (0, 20), "5",
                           "Times the small lift something different gives. 0 turns it off."),
    "REPEAT_BLOCK_HOURS": ("feelings", "Rest before they reopen the same thing (hours)", "int", (0, 336), "24",
                           "In their own time only; it grows for things they keep going back to. 0 turns it off."),
    "SOIL_THIRSTY": ("feelings", "Soil moisture that makes them thirsty (%)", "int", (0, 100), "20",
                     "Only after it has stayed below this for a few hours."),
    # soil sensor
    "FLOWERCARE_ADDRESS": ("soil", "Sensor address", "address", None, "",
                           "From flowercare.py --scan. Empty uses the first sensor found. Read by the sensor program, "
                           "which needs its own restart: sudo systemctl restart plant-sensor."),
    "SENSOR_EVERY_MINUTES": ("soil", "Read the sensor every (minutes)", "int", (5, 1440), "60",
                             "Also read by the sensor program (see above). More often drains its battery faster."),
    "SENSOR_MAX_AGE_MINUTES": ("soil", "Sensor counts as quiet after (minutes)", "optint", (10, 10_000), "",
                               "Empty means three missed readings."),
    "SOIL_DRY": ("soil", "Dry below (%)", "int", (0, 100), "15", "Used until you calibrate the sensor in their pot."),
    "SOIL_DRYING": ("soil", "Drying below (%)", "int", (0, 100), "25", "Used until you calibrate."),
    "SOIL_WET": ("soil", "Just watered above (%)", "int", (0, 100), "60", "Used until you calibrate."),
    # drawing, in more detail
    "ART_WORKSHOP_ROUNDS": ("drawing_more", "Rounds per workshop attempt", "int", (2, 10), "4", ""),
    "ART_MAX_STROKES": ("drawing_more", "Most strokes in one drawing", "int", (100, 2500), "1500", ""),
    "ART_RESOLUTION": ("drawing_more", "Drawing size (pixels on the longer side)", "int", (384, 2048), "1024",
                       "Bigger is slower on the Pi."),
    "ART_STUDY_SIZE": ("drawing_more", "Drawings in a variation study", "int", (2, 5), "3", ""),
    "ART_PRACTICE_ATTEMPTS": ("drawing_more", "Tries in a practice series", "int", (2, 5), "3", ""),
    "ART_STYLE_REVIEW_EVERY": ("drawing_more", "Rewrite their style notes every (drawings)", "int", (1, 50), "6", ""),
    "ART_LESSONS_EVERY": ("drawing_more", "Fold their notes into lessons every (notes)", "int", (1, 50), "8", ""),
    "ART_SUGGEST_EVERY": ("drawing_more", "Offer an idea for something new every (drawings)", "int", (0, 50), "5",
                          "0 turns it off."),
    "ART_BLIND": ("drawing_more", "Describe the canvas in words instead of showing it", "choice", ["off", "on"], "off",
                  "Only for a brain that can't see pictures."),
    "ART_MOOD_LOGISTICS": ("drawing_more", "Let their energy change how many rounds they get", "choice", ["off", "on"],
                           "off", "A couple more or fewer rounds. It never changes how they draw."),
    # their brain and keys
    "BRAIN": ("brain", "Main brain", "choice", ["anthropic", "gemini", "ollama"], "anthropic",
              "Which company's brain they use."),
    "ANTHROPIC_MODEL": ("brain", "Claude model", "model",
                        ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2"],
                        "claude-haiku-5-5", "Haiku is the default and the cheapest. Bigger models cost several "
                        "times more per message; set a spending limit with Anthropic before you change it."),
    "ANTHROPIC_API_KEY": ("brain", "Claude key", "secret", None, "", "From platform.claude.com, starting sk-ant-."),
    "ANTHROPIC_EFFORT": ("brain", "Claude effort", "choice", ["", "low", "medium", "high"], "",
                         "How hard Claude thinks before answering. None means the model's own normal amount."),
    "GEMINI_MODEL": ("brain", "Gemini model", "model", ["gemini-3.1-flash-lite"], "gemini-3.1-flash-lite", ""),
    "GEMINI_API_KEY": ("brain", "Gemini key", "secret", None, "", "From aistudio.google.com."),
    "GEMINI_THINKING": ("brain", "Gemini thinking", "choice", ["", "minimal", "low", "medium", "high"], "",
                        "None means the model's own normal amount."),
    "OLLAMA_MODEL": ("brain", "Ollama model", "model", ["gemma3:4b"], "gemma3:4b",
                     "The model has to be downloaded first: ollama pull followed by its name."),
    "OLLAMA_URL": ("brain", "Ollama address", "url", ("http", "https"), "http://localhost:11434",
                   "Leave as it is if Ollama runs on the Pi itself."),
    "FALLBACK_BRAIN": ("brain", "Backup brain", "choice", ["", "ollama", "anthropic", "gemini"], "",
                       "Used if the main brain fails or the day's budget runs out."),
    # thinking room
    "THINKING_ALLOWANCE": ("thinking", "Thinking room (tokens)", "int", (0, 32_000), "8000",
                           "Extra room for thinking before they answer. If the Activity tab says \"stopped "
                           "because: max_tokens\", raise this."),
    "MAX_REPLY_TOKENS": ("thinking", "Longest reply (tokens)", "int", (200, 4000), "700", ""),
}
# Not on the page, on purpose: the password has its own form (needing the current one); moving the data folder would
# lose their memories; a wrong web address or port locks you out of the page; the last two are for testing.
NOT_ON_PAGE = {"WEB_PASSWORD", "DATA_DIR", "WEB_HOST", "WEB_PORT", "ART_PYTHON", "PLANT_ENV_FILE",
               "PLANTBOT_LAUNCHER"}  # the last is set by the double-click start files, so a restart starts again
EVERYDAY = 7  # the first seven groups are shown open; the rest are folded away until you open them
PASSWORD_KEY = "WEB_PASSWORD"
NAMES = {"anthropic": "Claude (Anthropic)", "gemini": "Gemini (Google)", "ollama": "Ollama (on this computer)",
         "on": "On", "off": "Off", "": "None", "low": "Low", "medium": "Medium", "high": "High", "minimal": "Minimal",
         "claude-haiku-5-5": "Haiku 5.5", "claude-sonnet-5-5": "Sonnet 5.5", "claude-opus-5-5": "Opus 5.5",
         "claude-fable-5-2": "Fable 5.2", ("ART_MODEL", ""): "Same as everything else"}


class SettingsError(ValueError):
    pass


def env_path() -> Path:
    return Path(os.environ.get("PLANT_ENV_FILE", "") or config.ROOT / ".env")


def _read(path: Path) -> dict:
    found = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return found
    for line in lines:
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            key, value = s.split("=", 1)
            found[key.strip()] = value.strip().strip('"').strip("'")  # the last one wins, as when they start
    return found


def current(path: Path | None = None) -> dict:
    """What the page shows: each setting's value in the .env file (or its default), with keys only as saved or not."""
    have = _read(path or env_path())
    out = []
    for key, (group, label, kind, opts, default, help_) in FIELDS.items():
        item = {"key": key, "group": group, "label": label, "kind": kind, "help": help_}
        if kind == "secret":
            item["saved"] = bool(have.get(key))
        else:
            item["value"] = have.get(key, default) or default
            if kind == "choice":
                item["options"] = [{"value": o, "label": NAMES.get((key, o)) or NAMES.get(o, o)} for o in opts]
            elif kind == "model":
                item["suggestions"] = opts
            elif kind in ("int", "optint", "number"):
                item["min"], item["max"] = opts
            if kind in ("optint", "number"):
                item["value"] = have.get(key, default)  # empty means the program's own default
        out.append(item)
    return {"groups": [{"id": g, "label": l, "open": n < EVERYDAY} for n, (g, l) in enumerate(GROUPS)], "fields": out}


def check(key: str, value) -> str:
    if key not in FIELDS:
        raise SettingsError(f"{key} can't be changed from the page.")
    group, label, kind, opts, default, _ = FIELDS[key]
    value = str(value if value is not None else "").strip()
    if any(c in value for c in "\r\n\x00"):
        raise SettingsError(f"{label} can't contain a line break.")
    if kind == "choice":
        if value not in opts:
            raise SettingsError(f"{label} should be one of: {', '.join(o or '(none)' for o in opts)}.")
    elif kind in ("int", "optint"):
        if kind == "optint" and value == "":
            return value
        if not re.fullmatch(r"\d{1,9}", value) or not opts[0] <= int(value) <= opts[1]:
            raise SettingsError(f"{label} should be a whole number from {opts[0]:,} to {opts[1]:,}"
                                + (", or empty." if kind == "optint" else "."))
        value = str(int(value))
    elif kind == "number":
        if value == "":
            return value
        if not re.fullmatch(r"-?\d{1,3}(\.\d{1,12})?", value) or not opts[0] <= float(value) <= opts[1]:
            raise SettingsError(f"{label} should be a number from {opts[0]} to {opts[1]}, like "
                                f"{'51.51' if opts[1] == 90 else '-0.13'}, or empty.")
        value = f"{round(float(value), 2):.2f}".rstrip("0").rstrip(".")
        value = "0" if value in ("-0", "") else value
    elif kind == "model":
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,79}", value):
            raise SettingsError(f"{label} should be a model name, like {opts[0]}.")
    elif kind == "url":
        m = re.fullmatch(r"(https?)://[A-Za-z0-9.-]{1,253}(:\d{1,5})?(/[A-Za-z0-9._~/-]*)?", value)
        if not m or m.group(1) not in opts:
            raise SettingsError(f"{label} should be a web address starting " + " or ".join(f"{o}://" for o in opts) + ".")
    elif kind == "address":
        if value and not re.fullmatch(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", value):
            raise SettingsError(f"{label} should look like C4:7C:8D:6A:12:34 (from flowercare.py --scan), or be empty.")
        value = value.upper()
    elif kind == "text":
        pattern, longest, example = opts
        if len(value) > longest:
            raise SettingsError(f"{label} can be up to {longest} characters.")
        if value and pattern and not re.fullmatch(pattern, value):
            raise SettingsError(f"{label} should look like {example}, or be empty.")
    elif kind == "secret":
        if len(value) > 300 or " " in value:
            raise SettingsError(f"{label} doesn't look right. Copy it again, with no spaces.")
    return value


def write(updates: dict, path: Path | None = None) -> list:
    """Checks every value first, then writes them all at once. A secret left empty is kept as it is.
    Returns the keys that changed."""
    path = path or env_path()
    clean = {}
    for key, value in updates.items():
        if FIELDS.get(key, ("",) * 3)[2] == "secret" and not str(value or "").strip():
            continue  # an empty key box means "leave it as it is"
        clean[key] = check(key, value)
    if "AWAKE_START_HOUR" in clean or "AWAKE_END_HOUR" in clean:
        have = _read(path)
        start = int(clean.get("AWAKE_START_HOUR", have.get("AWAKE_START_HOUR", "8")))
        end = int(clean.get("AWAKE_END_HOUR", have.get("AWAKE_END_HOUR", "22")))
        if end <= start:
            raise SettingsError("They have to wake before they sleep: the waking hour must be earlier.")
    soil = [k for k in ("SOIL_DRY", "SOIL_DRYING", "SOIL_WET") if k in clean]
    if soil:
        have = _read(path)
        dry, drying, wet = (int(clean.get(k, have.get(k, FIELDS[k][4])) or FIELDS[k][4])
                            for k in ("SOIL_DRY", "SOIL_DRYING", "SOIL_WET"))
        if not dry < drying < wet:
            raise SettingsError("The soil levels have to go up in order: dry, then drying, then just watered.")
    _set(path, clean)
    return list(clean)


def set_password(new: str, path: Path | None = None) -> None:
    new = str(new or "")
    if len(new) < 8:
        raise SettingsError("The password needs at least 8 characters.")
    if any(c in new for c in "\r\n\x00") or new != new.strip():
        raise SettingsError("The password can't start or end with a space, or contain a line break.")
    _set(path or env_path(), {PASSWORD_KEY: new})


_write_lock = threading.Lock()


def _set(path: Path, values: dict) -> None:
    """Updates the last line for each key (the one that counts) or adds it at the end, keeping every comment."""
    if not values:
        return
    with _write_lock:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            lines = []
        for key, value in values.items():
            pattern = re.compile(rf"^\s*{re.escape(key)}\s*=")
            at = [n for n, line in enumerate(lines) if pattern.match(line)]
            if at:
                lines[at[-1]] = f"{key}={value}"
            else:
                lines.append(f"{key}={value}")
        tmp = path.with_name(path.name + ".writing")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)  # it holds keys: only their owner can read it
        except OSError:
            pass
        os.replace(tmp, path)


def restart(delay: float = 1.0, lock=None) -> None:
    """Starts the program again, the same way it was started, with the .env file read fresh: settings that came from
    the old file are dropped first, or they'd win over the new ones. Under systemd this is the same service."""
    def go():
        if lock is not None:  # let anything they're in the middle of (a reply, a drawing round) finish first
            lock.acquire(timeout=180)
        sys.stdout.flush()
        if os.environ.get("PLANTBOT_LAUNCHER") == "1" or os.name == "nt":
            # Started by a double-click file (or on Windows, which can't swap a program for a fresh copy of itself):
            # stop with code 3, and the start file starts PlantBot again.
            print("Restarting...", flush=True)
            os._exit(3)
            return  # never reached: os._exit doesn't return
        env = {k: v for k, v in os.environ.items() if k not in config.LOADED}
        os.execve(sys.executable, [sys.executable] + [a for a in sys.argv if a != "--open"], env)
    threading.Timer(delay, go).start()


# ------------------------------------------------------------------ setting up drawing from the page
DRAWING = {"state": "idle", "message": ""}  # idle, running, done, failed


def setup_drawing() -> bool:
    """Makes the drawing medium's own environment (art/.venv with numpy and Pillow) in the background, the same as
    art/setup.sh. Returns False if it's already running."""
    import subprocess
    if DRAWING["state"] == "running":
        return False
    DRAWING.update(state="running", message="Setting up the drawing tools. This takes a few minutes.")

    def go():
        root = config.ROOT
        venv = root / "art" / ".venv"
        py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        steps = [[sys.executable, "-m", "venv", str(venv)],
                 [str(py), "-m", "pip", "install", "--quiet", "--upgrade", "pip"],
                 [str(py), "-m", "pip", "install", "--quiet", "numpy>=1.24", "pillow>=10.1"],
                 [str(py), str(root / "art" / "medium_cli.py"), "--check"]]
        for step in steps:
            try:
                r = subprocess.run(step, capture_output=True, text=True, timeout=1800)
            except (OSError, subprocess.SubprocessError) as e:
                DRAWING.update(state="failed", message=f"It didn't work: {e}. Check the internet connection and try again.")
                return
            if r.returncode != 0:
                last = (r.stderr.strip().splitlines() or ["no message"])[-1][:200]
                DRAWING.update(state="failed", message=f"It didn't work ({last}). Check the internet connection and try again.")
                return
        from . import art
        art._checked[0] = 0.0  # check again straight away rather than in two minutes
        DRAWING.update(state="done", message="The drawing tools are ready. They can draw now.")
    threading.Thread(target=go, daemon=True).start()
    return True
