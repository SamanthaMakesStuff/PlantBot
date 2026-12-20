"""The plant's studio: the artist layer between its brain and the drawing medium.

A drawing is a session of rounds, run one round per scheduler tick so they can always stop to talk to their human:
plan and mark, look at the canvas, say what they see and mark again, until they finish or the rounds run out.
Then they reflect, and the drawing goes into their sketchbook (data/art/sketchbook/<id>/) with every round logged.

The workshop is a set of exercises with references made by code. Each gets an attempt, feedback (plain-words
measurements of placement and tone, and their own comparison), one more attempt, and a reflection, and they keep a
coarse record of their skills. Nothing here tells them what a drawing should look like, scores their style, or turns
their mood into marks. Standard library only: the medium runs in its own environment (see art.py)."""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import time
from datetime import datetime
from pathlib import Path

from . import art, drawspec, techniques
from .memory import day_name, now_stamp

GUIDE = (Path(__file__).resolve().parent / "artist_guide.md").read_text(encoding="utf-8")
SKILL_LEVELS = ("not_started", "shaky", "okay", "confident")
EXERCISES = {
    # the basics
    "control": ("Control", "Practise control: straight and curved lines, a pressure ramp from light to heavy, hatching "
                "and crosshatching at different densities, and a tone ramp in about seven steps."),
    "form": ("Form", "A sphere, a cube and a cylinder, all lit by one light from the top left."),
    "placement": ("Placement and proportion", "Reproduce a layout of a few overlapping shapes: where each one sits, "
                  "how big it is and how they overlap."),
    "texture": ("Texture", "Four patches side by side: rough, smooth, soft and woven. There's no reference for this "
                "one; make each texture in your own way."),
    "observation": ("Observation", "A simple still life: three shaded objects on a table, with their shadows."),
    "own": ("Own subject", "Draw anything you choose."),
    # the tools
    "grades": ("Pencil grades", "Make a tone ramp from light to dark with different pencil grades (the H grades are "
               "hard and light, HB in the middle, the B grades soft and dark), then shade a sphere."),
    "ink": ("Ink", "A line that swells from thin to thick and back with pressure, a patch of hatching, and a patch of "
            "dots that gets denser from left to right."),
    "brush": ("Brush and paint", "Broad bands of colour with the brush, a light colour laid over a dark one, and some "
              "dry-brush streaks where the paint runs out."),
    "watercolour": ("Watercolour", "A flat wash, a wash graded from pale to strong, and two transparent colours "
                    "overlapping so the overlap shows both."),
    "smudge": ("Blending", "A smooth gradient from light to dark and a softly shaded sphere, using charcoal or pencil "
               "and the smudge tool."),
    "colour": ("Colour", "A ring of colours going all the way round the hues, and one colour stepped from light to dark."),
    # ways of working (no reference: they compare their own two tries)
    "contour": ("Contour drawing", "Draw an object of your choice with long, continuous lines that follow its edges "
                "and folds, with no shading."),
    "gesture": ("Gesture", "Capture something alive or moving (a plant in a draught, a cat stretching) with quick, "
                "loose strokes, in very few rounds. Speed matters more than accuracy."),
    "stippling": ("Stippling", "Make light and shade using only dots (very short strokes), of any subject you like."),
    "massing": ("Light and dark shapes", "Draw a subject as big shapes of tone, with no outlines at all."),
    # leaves: stalk joins, veins and how light falls across a leaf
    "anatomy": ("Parts of a leaf", "Draw a leaf on its stem, with each part clearly there: the stem and the node "
                "where the leaf grows from it, the stalk (petiole), the blade with its edge, base and tip, the midrib, "
                "the side veins and a few of the small veins between them."),
    "venation": ("Vein patterns", "Four leaves, one for each way veins are arranged: pinnate (side veins from a "
                 "midrib, like a feather), palmate (main veins spreading from where the stalk joins, into lobes), "
                 "parallel (long veins running side by side, like a grass or lily) and peltate (a round leaf with the "
                 "stalk joined underneath, inside the edge, and the veins spreading out from that point)."),
    "shapes": ("Leaf shapes", "Six leaf shapes as solid silhouettes, no veins: oval with the widest part nearer the "
               "base (ovate), long and narrow (lanceolate), heart-shaped (cordate), round (orbicular), lobed, and one "
               "with a toothed edge (serrate)."),
    "leaflight": ("Light on a leaf", "One leaf lit from the top left, folded a little along its midrib, so one half "
                  "faces the light and the other turns away into shade, with its shadow cast on the surface below."),
    "greens": ("Leaf colour", "A leaf in greens, warmer yellow-green where the light falls and cooler blue-green in "
               "the shade, with veins paler than the blade; then a row of greens from yellow-green to blue-green and "
               "light to dark, and a row of the same leaf's autumn colours: green, yellow, orange, red and brown."),
    "leafpaint": ("Painting a leaf", "Paint a leaf in layers: a pale wash over the whole blade, a stronger glaze over "
                  "the side in shade, the veins left pale, and a second leaf in a warmer colour overlapping it, so the "
                  "overlap shows both."),
    "sprig": ("A sprig", "A stem with leaves in turn up its length, at different angles: some facing you, some turned "
              "so they look narrow, one seen almost edge-on, and a bud at the top."),
    "varieties": ("Leaves you know", "Draw leaves from four different plants you know, side by side, with whatever "
                  "tools suit each one: for example a Chinese money plant leaf, a Monstera leaf with its "
                  "splits, a fern frond and a ginkgo fan. There's no reference; show what makes each one itself."),
}
# A few facts and ways of working for each leaf exercise, given with the exercise as information they can use as
# they like. Structure and process only: how a leaf is built, and how artists commonly go about drawing one.
LESSONS = {
    "anatomy": ("A leaf grows from a node on the stem; a bud often sits in the angle above it. The stalk (petiole) "
                "joins the blade at its base and carries on through it as the midrib, which is thickest at the base "
                "and thins to the tip. Side veins leave the midrib in pairs or alternately, angled towards the tip, "
                "and usually fade before they reach the edge; finer veins net between them. One common way to draw "
                "it: a light line for the midrib first, then the outline around it, then the stalk joining the stem, "
                "then side veins, firmer near the midrib and lighter towards the edge."),
    "venation": ("Pinnate veins come off a single midrib (beech, oak). Palmate veins spread from one point where the "
                 "stalk joins, often one into each lobe (maple, ivy). Parallel veins run the length of a long leaf "
                 "and meet at the tip (grasses, lilies). A peltate leaf has its stalk joined to the underside, inside "
                 "the edge rather than at it, and its main veins spread out from that point in every direction; a "
                 "Chinese money plant's leaf is peltate, with the stalk point a little off centre. Drawing the veins "
                 "from where they start outwards, each in one stroke, keeps them joined to the leaf."),
    "shapes": ("Leaf shapes are named by outline: ovate is egg-shaped, widest nearer the stalk; elliptic is widest "
               "in the middle; lanceolate is long and narrow; cordate is heart-shaped, with two lobes either side of "
               "the stalk; orbicular is round. The edge (margin) can be smooth (entire), toothed (serrate), wavy or "
               "lobed. Looking at a shape as a solid silhouette first, before any veins, shows its proportions: how "
               "long against how wide, and where the widest part sits."),
    "leaflight": ("A leaf is rarely flat: it often folds a little along the midrib, so the two halves catch the light "
                  "differently, one lighter and one darker, with the change along the midrib. The edges curl, and a "
                  "turned edge shows the paler underside. A cast shadow sits on the side away from the light, a "
                  "little apart from the leaf where it lifts off the surface. A common order: light shapes first, "
                  "then the shade half in one even layer, then the darkest accents near the midrib and under the "
                  "edges, keeping the lit half mostly paper."),
    "greens": ("Leaves are rarely one green. Where light falls on them, or shines through them, they look warmer and "
               "yellower; in shade they look cooler and bluer, and darker. Veins are often paler than the blade. "
               "Mixing a green from a yellow and a blue gives a range of greens; adding a little red or brown dulls "
               "a green that's too bright. In autumn, green fades first, showing the yellows and oranges underneath, "
               "and some leaves turn red before they go brown."),
    "leafpaint": ("Watercolour works light to dark: a pale wash over the whole leaf first, let it settle, then a "
                  "stronger glaze only where it's in shade. Light veins are usually left as unpainted lines rather "
                  "than painted on top, so it helps to plan where they go before the first wash. Each glaze shows "
                  "the layers below it, so where two colours overlap you see a mix of both. Lower wetness keeps "
                  "edges crisper; more wetness softens them."),
    "sprig": ("Leaves come off a stem in a pattern: alternate (one at each node, taking turns), opposite (in pairs), "
              "or whorled. Leaves turned away from you look narrower (foreshortening), and one seen edge-on can look "
              "like a single line. The stem is thicker at the bottom and thinner towards the top, often with a "
              "slight bend at each node. A common way in: the stem's line first, marks for each node, then each "
              "leaf's midrib angle, then the shapes around them."),
    "varieties": ("Each plant's leaf has a few things that make it itself: how the stalk joins (at the edge, or "
                  "underneath like a Chinese money plant), the overall shape, the vein pattern, and features such "
                  "as a Monstera's splits and holes, a fern frond divided into many small leaflets along one stalk, "
                  "or a ginkgo's fan with veins that fork again and again. Finding those first, and drawing them "
                  "clearly, matters more than detail."),
}
WORKSHOP_SETS = {
    "basics": ("The basics", ["control", "form", "placement", "texture", "observation", "own"]),
    "tools": ("The tools", ["grades", "ink", "brush", "watercolour", "smudge", "colour"]),
    "ways": ("Ways of working", ["contour", "gesture", "stippling", "massing"]),
    "leaves": ("Leaves", ["anatomy", "venation", "shapes", "leaflight", "greens", "leafpaint", "sprig", "varieties"]),
}
SINGLE_ATTEMPT = ("own",)
STARTING_CONSTRAINTS = ["one tool only", "no outlines", "no more than ten strokes", "only the side of the charcoal",
                        "only one colour", "work from dark to light, lifting the lights with the eraser",
                        "only the brush", "only dots"]
VARIATIONS = ("the tool", "the pressure range", "how loose or tight", "how much tone", "how many marks",
              "the composition", "the colours")
MAX_CONTINUATIONS = 3
LOOK_NOTE = ("Recreate this in your own way. The aim is to capture what matters (position, proportion, tonal "
             "relationships, form), not to copy it pixel for pixel.")


def _setting(name: str, default: int) -> int:
    try:
        return int(float(os.environ.get(name, "") or default))
    except ValueError:
        return default


def _png_part(path: Path) -> dict:
    return {"type": "image", "mime": "image/png", "data": base64.b64encode(path.read_bytes()).decode()}


def _clean(text: str, limit: int) -> str:
    return " ".join(re.sub(r"\[\[|\]\]", "", text or "").split())[:limit]


def parse_reply(text: str):
    """Their words, and the JSON object they sent this round (or None and a message saying what was wrong)."""
    text = text or ""
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    raw = m.group(1) if m else None
    if raw is None:
        a, b = text.find("{"), text.rfind("}")
        raw = text[a:b + 1] if 0 <= a < b else None
    words = (text.replace(m.group(0), " ") if m else (text.replace(raw, " ") if raw else text))
    if raw is None:
        return _clean(words, 1500), None, "There was no JSON object in your reply, so nothing was drawn."
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as e:
        return _clean(words, 1500), None, (f"Your JSON couldn't be read ({e.msg} at character {e.pos}), so nothing "
                                           "was drawn. Check for a missing comma or bracket.")
    if not isinstance(obj, dict):
        return _clean(words, 1500), None, "Send one JSON object (in curly brackets), not a list."
    return _clean(words, 1500), obj, ""


def logistics(feelings) -> dict:
    """OPTIONAL, OFF BY DEFAULT (set ART_MOOD_LOGISTICS=on to use). The only place their feelings touch a drawing
    session, and only its logistics: how many rounds they have. Never tools, colour, pressure or anything about how
    a drawing looks; they decide what their feelings mean for that themselves."""
    if os.environ.get("ART_MOOD_LOGISTICS", "off").strip().lower() != "on":
        return {"extra_rounds": 0, "practice_pick": "least"}
    energy, curiosity = feelings.s.get("energy", 50), feelings.s.get("curiosity", 50)
    return {"extra_rounds": 2 if energy >= 70 else -2 if energy < 30 else 0,
            "practice_pick": "least" if curiosity >= 50 else "familiar"}


class Studio:
    def __init__(self, agent) -> None:
        self.agent = agent
        self.dir = Path(agent.mem.dir) / "art"
        self.book = self.dir / "sketchbook"
        self.queue_path = self.dir / "queue.json"
        self.current_path = self.dir / "current.json"
        self.index_path = self.dir / "sketchbook.json"
        self.skills_path = self.dir / "skills.json"
        self.techniques_path = self.dir / "techniques.json"
        self.constraints_path = self.dir / "constraints.json"
        self.style_path = self.dir / "style_notes.md"  # starts empty: theirs to write
        self.style_dir = self.dir / "style_notes"       # every version, kept
        self.lessons_path = self.dir / "lessons.md"
        self.state_path = self.dir / "state.json"

    # ------------------------------------------------------------ small files
    def _load(self, path: Path, default):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default

    def _save(self, path: Path, data) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)

    def available(self) -> bool:
        return art.available()

    def blind(self) -> bool:
        """Blind mode: no pictures, a description of the canvas instead. For a brain that can't see."""
        return os.environ.get("ART_BLIND", "off").strip().lower() == "on"

    def items(self) -> list:
        data = self._load(self.index_path, [])
        return data if isinstance(data, list) else []

    def get(self, art_id: str) -> dict | None:
        return next((i for i in self.items() if i["id"] == art_id), None)

    def queue(self) -> list:
        q = self._load(self.queue_path, [])
        return q if isinstance(q, list) else []

    def current(self) -> dict | None:
        c = self._load(self.current_path, None)
        return c if isinstance(c, dict) else None

    def skills(self) -> dict:
        s = self._load(self.skills_path, {})
        return s if isinstance(s, dict) else {}

    def techniques(self) -> dict:
        t = self._load(self.techniques_path, {})
        return t if isinstance(t, dict) else {}

    def constraints(self) -> list:
        c = self._load(self.constraints_path, None)
        return c if isinstance(c, list) else list(STARTING_CONSTRAINTS)

    def style_notes(self) -> str:
        try:
            return self.style_path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def style_versions(self) -> list:
        out = []
        for p in sorted(self.style_dir.glob("*.md"))[-30:]:
            try:
                out.append({"t": p.stem, "text": p.read_text(encoding="utf-8")})
            except OSError:
                continue
        return out

    def lessons(self) -> str:
        try:
            return self.lessons_path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def state(self) -> dict:
        st = self._load(self.state_path, {})
        if not isinstance(st, dict):
            st = {}
        st.setdefault("since_review", 0)
        st.setdefault("summarised", [])
        return st

    def image_path(self, art_id: str, thumb: bool = False, after: bool = False) -> Path | None:
        if not re.match(r"^[a-z0-9-]{1,80}$", art_id or "") or not self.get(art_id):
            return None
        p = self.book / art_id / ("after.png" if after else "thumb.png" if thumb else "final.png")
        return p if p.exists() else None

    def _after_thumb(self, after: dict, folder: Path) -> dict:
        """Keeps a small copy (320 pixels) of the artwork they're drawing after, so their human can see what inspired
        it. The full picture is fetched again from the museum, made small, and not kept."""
        from . import sources
        after = dict(after, thumb=False)
        tmp = folder / "after-full.img"
        try:
            item = {"id": after["id"], "image": after["image"]}
            _, data = sources.art_picture(item)
            tmp.write_bytes(data)
            art.medium("thumb", tmp, folder / "after.png", timeout=60)
            after["thumb"] = (folder / "after.png").exists()
        except (sources.SourceError, art.ArtError, OSError, KeyError) as e:
            self.agent.mem.log("error", f"Couldn't keep a small copy of the artwork they're drawing after: {e}")
        finally:
            tmp.unlink(missing_ok=True)
        return after

    # ------------------------------------------------------------ asking for a drawing
    def _room_today(self, by: str) -> bool:
        """They can start DRAWINGS_PER_DAY things a day (a drawing, a study or a practice). Their human isn't limited."""
        return by != "plant" or self.agent.feelings.use_today("draw-request", _setting("DRAWINGS_PER_DAY", 1))

    def request(self, subject: str, by: str = "plant", try_: str = "", continue_from: str = "",
                after: dict | None = None) -> str:
        """They (or their human) ask to draw. Returns "queued", "full" or a reason it can't."""
        subject = _clean(subject, 160) or "anything you like"
        if continue_from:
            item = self.get(continue_from)
            if not item or item.get("kind") != "drawing":
                return "no such drawing"
            if item.get("generation", 1) > MAX_CONTINUATIONS:
                return "worked on enough"
            subject = item["subject"]
        if not self._room_today(by):
            return "full"
        job = {"kind": "drawing", "subject": subject, "by": by, "queued": now_stamp()}
        if try_:
            job["try"] = _clean(try_, 160)
        if continue_from:
            job["continue_from"] = continue_from
        if after:  # an artwork they looked at, to draw after: only something they saw, never a style imposed
            job["after"] = {k: str(after.get(k, ""))[:300] for k in ("id", "title", "artist", "date", "medium",
                                                                    "collection", "image")}
        self._save(self.queue_path, self.queue() + [job])
        return "queued"

    def request_series(self, kind: str, subject: str, vary: str = "", by: str = "plant") -> str:
        """A variation study (the same subject, one thing changed each time) or practice (the same subject again,
        comparing each try with the last). One request, several drawings, then a comparison."""
        if not self._room_today(by):
            return "full"
        subject = _clean(subject, 160)
        if kind == "practice" and not subject:
            subject = self.practice_subject()
        size = _setting("ART_STUDY_SIZE" if kind == "study" else "ART_PRACTICE_ATTEMPTS", 3)
        sid = f"{kind}-{datetime.now():%y%m%d%H%M%S}"
        jobs = [{"kind": "drawing", "subject": subject or "anything you like", "by": by, "queued": now_stamp(),
                 "series": {"id": sid, "kind": kind, "index": n + 1, "size": size, "vary": _clean(vary, 80)}}
                for n in range(max(2, min(5, size)))]
        self._save(self.queue_path, self.queue() + jobs)
        return "queued"

    def practice_subject(self) -> str:
        """What to practise when they don't say. Neutral by default (the skill they have practised least); the
        optional logistics switch may let curiosity choose instead."""
        skills = self.skills()
        order = sorted(EXERCISES, key=lambda k: SKILL_LEVELS.index(skills.get(k, {}).get("level", "not_started")))
        pick = logistics(self.agent.feelings).get("practice_pick", "least")
        if pick == "familiar":
            order = order[::-1]
        return EXERCISES[order[0]][1]

    def request_workshop(self, exercises=None, by: str = "human", set_name: str = "") -> int:
        """Queues a workshop set (or the exercises named). Returns how many were added."""
        if set_name:
            if set_name not in WORKSHOP_SETS:
                return 0
            exercises = WORKSHOP_SETS[set_name][1]
        names = [e for e in (exercises or WORKSHOP_SETS["basics"][1]) if e in EXERCISES]
        q = self.queue()
        cur = self.current()
        busy = {(j.get("exercise"), j.get("attempt", 1)) for j in q if j["kind"] == "workshop"}
        if cur and cur["kind"] == "workshop":
            busy.add((cur["exercise"], cur["attempt"]))
        added = [{"kind": "workshop", "exercise": e, "attempt": 1, "by": by, "queued": now_stamp()}
                 for e in names if (e, 1) not in busy and (e, 2) not in busy]
        self._save(self.queue_path, q + added)
        return len(added)

    # ------------------------------------------------------------ one round at a time
    def due(self) -> bool:
        return bool(self.current() or self.queue())

    def step(self) -> str:
        """Runs one round of the drawing on their easel, starting the next one if none is going. Brain and budget
        errors are left for the scheduler (the round simply runs again later); a medium that keeps failing ends
        the session."""
        cur = self.current()
        if cur is None:
            q = self.queue()
            if not q:
                return ""
            job, rest = q[0], q[1:]
            if job["kind"] in ("review", "lessons", "compare"):
                try:
                    done = self._task(job)  # a brain error leaves it waiting, to run again later
                except art.ArtError as e:
                    self.agent.mem.log("error", f"The drawing medium had a problem: {e}")
                    done = "medium problem"
                self._save(self.queue_path, [j for j in self.queue() if j != job])
                return done
            cur = self._start(job)
            self._save(self.queue_path, rest)
            self._save(self.current_path, cur)
        try:
            return self._round(cur)
        except art.ArtError as e:
            cur["failures"] = cur.get("failures", 0) + 1
            self.agent.mem.log("error", f"The drawing medium had a problem: {e}")
            if cur["failures"] >= 3:
                self.current_path.unlink(missing_ok=True)
                self.agent.mem.log("art", f"Gave up on the drawing \"{cur['subject']}\" after the medium failed three times")
                return "gave up"
            self._save(self.current_path, cur)
            return "medium problem"

    def _start(self, job: dict) -> dict:
        feel = self.agent.feelings.s
        kind = job["kind"]
        subject = job.get("subject") or EXERCISES.get(job.get("exercise", ""), ("", ""))[0]
        slug = re.sub(r"[^a-z0-9]+", "-", subject.lower()).strip("-")[:30] or "drawing"
        art_id = f"{slug}-{datetime.now():%y%m%d%H%M%S}"
        folder = self.book / art_id
        (folder / "rounds").mkdir(parents=True, exist_ok=True)
        extra = logistics(self.agent.feelings)["extra_rounds"] if kind == "drawing" else 0
        rounds = _setting("ART_WORKSHOP_ROUNDS", 4) if kind == "workshop" else _setting("ART_ROUNDS", 8) + extra
        cur = {"id": art_id, "kind": kind, "subject": subject, "exercise": job.get("exercise"),
               "attempt": job.get("attempt", 1), "previous": job.get("previous"), "feedback": job.get("feedback", ""),
               "by": job.get("by", "plant"), "started": now_stamp(), "round": 0, "max_rounds": max(2, rounds),
               "max_strokes": _setting("ART_MAX_STROKES", 1500), "canvas": None, "strokes": [], "history": [],
               "notes": [], "look": {}, "mode": "blind" if self.blind() else "sight",
               "feelings": {k: round(float(feel.get(k, 0))) for k in ("mood", "energy", "curiosity")},
               "reference": False, "try": job.get("try", ""), "series": job.get("series"),
               "continue_from": job.get("continue_from"), "generation": 1, "after": None}
        if job.get("continue_from"):  # carrying on with a finished drawing: its paper and strokes come back
            old = self.get(job["continue_from"])
            try:
                prev = json.loads((self.book / job["continue_from"] / "drawing.json").read_text(encoding="utf-8"))
                done = drawspec.drawing(prev)
                cur["canvas"], cur["strokes"] = done["canvas"], done["strokes"]
                cur["generation"] = (old or {}).get("generation", 1) + 1
            except (OSError, ValueError, drawspec.SpecError):
                cur["continue_from"] = None
        if job.get("after"):
            cur["after"] = self._after_thumb(job["after"], folder)
        if kind == "workshop":
            out = art.medium("reference", job["exercise"], folder / "reference.png", timeout=60).strip()
            cur["reference"] = out == '"ok"'
        self.agent.mem.log("art", f"Started {'a workshop exercise: ' if kind == 'workshop' else 'a drawing: '}{subject}"
                           + (f" (attempt {cur['attempt']})" if kind == "workshop" else ""))
        return cur

    def _render(self, cur: dict, look: bool = True) -> dict:
        folder = self.book / cur["id"]
        (folder / "drawing.json").write_text(json.dumps({"canvas": cur["canvas"] or {}, "strokes": cur["strokes"]}),
                                             encoding="utf-8")
        args = ["render", folder / "drawing.json", folder / "final.png"]
        if look:
            args += ["--look", folder / "look.png"]
            region = cur["look"].get("region")
            if region:
                args += ["--region", ",".join(str(v) for v in region)]
            if cur["look"].get("grid"):
                args.append("--grid")
        return json.loads(art.medium(*args))

    def _context(self, cur: dict) -> str:
        f = cur["feelings"]
        now = datetime.now()
        lines = [f"(Today is {day_name(now)} {now.year}. Your current mood is {f['mood']}, energy {f['energy']} and "
                 f"curiosity {f['curiosity']}, each out of 100.)"]
        if cur["kind"] == "drawing":
            lines.append(f"This is your drawing time. Subject: {cur['subject']}.")
            if cur.get("continue_from"):
                old = self.get(cur["continue_from"]) or {}
                lines.append(f"You're carrying on with your drawing \"{old.get('title', '')}\": it's on the paper as "
                             f"you left it ({len(cur['strokes'])} strokes), and your next stroke adds to it."
                             + (f" Afterwards you wrote: {old['reflection'][:400]}" if old.get("reflection") else ""))
            if cur.get("try"):
                lines.append(f"You chose to try this: {cur['try']}.")
            if cur.get("after"):
                a = cur["after"]
                lines.append(f"You chose to draw this after an artwork you looked at: \"{a['title']}\", {a['artist']}"
                             + (f", {a['date']}" if a.get("date") else "") + f" ({a['collection']})."
                             + (" A small copy is shown below." if a.get("thumb") else "")
                             + " It's only something you looked at: use as much or as little of it as you like.")
            sr = cur.get("series")
            if sr:
                earlier = [i for i in self.items() if (i.get("series") or {}).get("id") == sr["id"]]
                if sr["kind"] == "study":
                    lines.append(f"This is version {sr['index']} of {sr['size']} in a variation study: the same subject "
                                 f"each time, changing {sr['vary'] or 'one thing you choose'} between versions.")
                else:
                    lines.append(f"This is try {sr['index']} of {sr['size']} in a practice series: the same subject "
                                 "again, to see what improves.")
                for i in earlier:
                    lines.append(f"Version {i['series']['index']}, \"{i['title']}\": {i.get('reflection', '')[:300]}")
        else:
            name, what = EXERCISES[cur["exercise"]]
            lines.append(f"This is a workshop exercise, for learning how the materials behave: {name}. {what}")
            if cur["exercise"] in LESSONS:
                lines.append("Some notes for this exercise, to use as you like: " + LESSONS[cur["exercise"]])
            if cur["reference"]:
                lines.append("The reference picture is shown below, on a square canvas of 1000 x 1000. " + LOOK_NOTE)
            if cur["attempt"] == 2 and cur["feedback"]:
                lines.append("This is your second attempt. Feedback on your first:\n" + cur["feedback"])
        lines.append(f"You have {cur['max_rounds']} rounds and up to {cur['max_strokes']} strokes.")
        book = self.sketchbook_context(cur["subject"])
        if book:
            lines.append("From your sketchbook (your own words afterwards):\n" + book)
        lessons = self.lessons().strip()
        if lessons:
            lines.append("Your lessons so far (your own summary of older drawings):\n" + lessons[:1200])
        notes = self.style_notes().strip()
        if notes:
            lines.append("Your own style notes (yours: follow, ignore or contradict them as you like):\n" + notes[:1500])
        tech = self.technique_lines()
        if tech:
            lines.append("Your saved techniques (use one with \"use_technique\"):\n" + tech)
        if cur["kind"] == "drawing" and not cur.get("series"):
            lines.append("Experiments you can choose to try, or not: " + "; ".join(self.constraints()[:20]) + ".")
            idea = self.suggestion()
            if idea:
                lines.append(idea)
        skills = self.skills_line()
        if skills:
            lines.append(skills)
        lines.append("Round 1: write a short plan (composition, what to lay in first, what to try), then start.")
        return "\n\n".join(lines)

    def _round(self, cur: dict) -> str:
        agent = self.agent
        folder = self.book / cur["id"]
        k = cur["round"] + 1
        last = k >= cur["max_rounds"]
        if k == 1:
            text = self._context(cur)
            content = [{"type": "text", "text": text}]
            if cur["reference"] and cur["mode"] == "sight":
                content.append(_png_part(folder / "reference.png"))
            if (cur.get("after") or {}).get("thumb") and cur["mode"] == "sight" and (folder / "after.png").exists():
                content.append(_png_part(folder / "after.png"))
            remembered = text
        else:
            sm = self._render(cur)
            shutil.copy(folder / "look.png", folder / "rounds" / f"look-{k - 1}.png")
            notes = cur.pop("pending", [])
            head = (f"[Round {k} of {cur['max_rounds']}. Your canvas after {sm['strokes']} strokes"
                    + (", zoomed into " + str(cur["look"]["region"]) if cur["look"].get("region") else "")
                    + (", with a coordinate grid" if cur["look"].get("grid") else "") + ".]")
            body = [head] + notes
            if cur["mode"] == "blind":
                body.append("What's on the canvas: " + sm["words"])
            if last:
                body.append("This is your last round: add what you need, then finish with a title and statement.")
            text = "\n".join(body)
            content = [{"type": "text", "text": text}]
            if cur["mode"] == "sight":
                content.append(_png_part(folder / "look.png"))
            remembered = "\n".join([head] + notes)
        messages = [dict(m) for m in cur["history"]] + [{"role": "user", "content": content}]
        result = agent.router.complete(agent._lean_system(GUIDE), messages, 6000, use_fallback=False, purpose="art")
        if result.fallback:  # never expected (the backup brain isn't used for drawing), but recorded if it happens
            cur.setdefault("fallbacks", []).append(k)
        words, obj, problem = parse_reply(result.text)
        added, pending = 0, [problem] if problem else []
        finish = None
        if obj:
            added, pending, finish = self._apply(cur, obj, pending)
        cur["history"] += [{"role": "user", "content": remembered},
                           {"role": "assistant", "content": (words or "(no words)") + f"\n(Sent {added} strokes.)"}]
        if words:
            cur["notes"].append(words)
        (folder / "rounds" / f"round-{k}.json").write_text(json.dumps(
            {"round": k, "t": now_stamp(), "asked": remembered[:4000], "words": words, "strokes_added": added,
             "problems": pending, "mode": cur["mode"], "brain": result.brain}, ensure_ascii=False), encoding="utf-8")
        cur["round"], cur["pending"] = k, pending
        if finish is not None or last or len(cur["strokes"]) >= cur["max_strokes"]:
            return self._finish(cur, finish or {})
        self._save(self.current_path, cur)
        return f"drew round {k}"

    def _apply(self, cur: dict, obj: dict, pending: list):
        if "new_canvas" in obj:
            if cur["strokes"]:
                pending.append("new_canvas only works before your first stroke, so the canvas stayed as it was.")
            else:
                try:
                    cur["canvas"] = drawspec.canvas(obj["new_canvas"])
                except drawspec.SpecError as e:
                    pending.append(f"new_canvas: {e}. The canvas stayed as it was.")
        if cur["canvas"] is None:
            cur["canvas"] = drawspec.canvas({})
        undo = obj.get("undo")
        if isinstance(undo, int) and not isinstance(undo, bool) and undo > 0:
            cur["strokes"] = cur["strokes"][:max(0, len(cur["strokes"]) - undo)]
        raw = obj.get("strokes", [])
        if raw and not isinstance(raw, list):
            pending.append("strokes should be a list of strokes.")
            raw = []
        if len(raw) > drawspec.MAX_STROKES_PER_ROUND:
            pending.append(f"Only the first {drawspec.MAX_STROKES_PER_ROUND} strokes of a round are drawn.")
            raw = raw[:drawspec.MAX_STROKES_PER_ROUND]
        added = 0
        for n, s in enumerate(raw, 1):
            if len(cur["strokes"]) >= cur["max_strokes"]:
                pending.append("That's as many strokes as this drawing can have.")
                break
            try:
                cur["strokes"].append(drawspec.stroke(s, cur["canvas"]["aspect"]))
                added += 1
            except drawspec.SpecError as e:
                if len(pending) < 8:
                    pending.append(f"Stroke {n} wasn't drawn: {e}.")
        uses = obj.get("use_technique")
        for use in ([uses] if isinstance(uses, dict) else uses if isinstance(uses, list) else [])[:10]:
            try:
                made = techniques.expand(self.techniques(), str(use.get("name", "")), use.get("args") or {},
                                         cur["canvas"]["aspect"])
                room = cur["max_strokes"] - len(cur["strokes"])
                cur["strokes"] += made[:room]
                added += min(len(made), room)
                self._technique_used(str(use.get("name", "")))
            except (techniques.TechniqueError, AttributeError) as e:
                pending.append(f"use_technique: {e}.")
        saved = obj.get("save_technique")
        if isinstance(saved, dict):
            pending.append(self.save_technique(saved))
        rated = obj.get("rate_technique")
        if isinstance(rated, dict):
            pending.append(self.rate_technique(str(rated.get("name", "")), rated.get("rating")))
        new_c = obj.get("add_constraint")
        if isinstance(new_c, str) and new_c.strip():
            pending.append(self.add_constraint(new_c))
        look = obj.get("look")
        cur["look"] = {}
        if isinstance(look, dict):
            region = look.get("region")
            if isinstance(region, list) and len(region) == 4 and all(isinstance(v, (int, float)) for v in region):
                cur["look"]["region"] = [round(float(v)) for v in region]
            cur["look"]["grid"] = bool(look.get("grid"))
        fin = obj.get("finish")
        return added, pending, (fin if isinstance(fin, dict) else ({} if fin else None))

    # ------------------------------------------------------------ finishing
    def _ask(self, prompt: str, images: list, max_tokens: int = 900) -> str:
        content = [{"type": "text", "text": prompt}] + ([_png_part(p) for p in images] if not self.blind() else [])
        result = self.agent.router.complete(self.agent._lean_system(GUIDE), [{"role": "user", "content": content}],
                                            max_tokens, use_fallback=False, purpose="art")
        return result.text or ""

    @staticmethod
    def _field(text: str, name: str, limit: int) -> str:
        m = re.search(rf"^{name}:\s*(.+?)(?=^\s*[A-Z][A-Z ]+:|\Z)", text, re.S | re.M)
        return _clean(m.group(1), limit) if m else ""

    def _finish(self, cur: dict, fin: dict) -> str:
        agent, folder = self.agent, self.book / cur["id"]
        sm = self._render(cur, look=False)
        art.medium("thumb", folder / "final.png", folder / "thumb.png", timeout=60)
        title = _clean(str(fin.get("title", "")), 80)
        statement = _clean(str(fin.get("statement", "")), 600)
        meta = {"id": cur["id"], "kind": cur["kind"], "subject": cur["subject"], "exercise": cur["exercise"],
                "attempt": cur["attempt"], "previous": cur["previous"], "created": cur["started"],
                "finished": now_stamp(), "feelings": cur["feelings"], "mode": cur["mode"], "rounds": cur["round"],
                "strokes": sm["strokes"], "by": cur["by"], "title": title, "statement": statement,
                "reflection": "", "rating": None, "human_rating": None, "human_note": "", "feedback": [],
                "judgement": "", "tags": [cur["exercise"]] if cur["exercise"] else [],
                "series": cur.get("series"), "try": cur.get("try", ""), "continue_from": cur.get("continue_from"),
                "generation": cur.get("generation", 1), "after": cur.get("after")}
        sr = cur.get("series")
        if sr:
            meta["tags"].append(sr["kind"] + (f": {sr['vary']}" if sr.get("vary") else ""))
        if cur.get("try"):
            meta["tags"].append("tried: " + cur["try"])
        if cur.get("continue_from"):
            meta["tags"].append("continued")
        if cur.get("after"):
            meta["tags"].append("after an artwork")
        blind_words = f" (You can't see it; what's on the canvas: {sm['words']})" if self.blind() else ""
        if cur["kind"] == "drawing" or cur["exercise"] in SINGLE_ATTEMPT:
            said = self._ask(
                "You've finished your drawing" + (f" \"{title}\"" if title else "") + f" of {cur['subject']}. Here it "
                f"is.{blind_words} Look at it, then write, each on its own line:\n"
                + ("" if title else "TITLE: a title for it\nSTATEMENT: a sentence or two about it\n")
                + "REFLECTION: what worked, what didn't, and what you want to try next time\n"
                  "RATING: a number from 1 to 5 for how it went", [folder / "final.png"])
            meta["title"] = meta["title"] or self._field(said, "TITLE", 80)
            meta["statement"] = meta["statement"] or self._field(said, "STATEMENT", 600)
            meta["reflection"] = self._field(said, "REFLECTION", 900)
            r = re.search(r"RATING:\s*([1-5])", said)
            meta["rating"] = int(r.group(1)) if r else None
        else:
            self._workshop_feedback(cur, meta, folder, blind_words)
        meta["title"] = meta["title"] or cur["subject"]
        self._save(self.index_path, self.items() + [meta])
        (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        self.current_path.unlink(missing_ok=True)
        feel = agent.feelings
        if cur["kind"] == "drawing":  # making something lifts them and gives them energy back, whatever it looks like
            feel.feel(f"finished a drawing ({meta['title'][:60]})", 6, energy=8, curiosity=8)
            agent.mem.project_note("Drawing", f"Drew \"{meta['title']}\".")
            agent.mem.log("art", f"Finished a drawing: {meta['title']}")
            feel.tell(f"you finished your drawing \"{meta['title']}\". It's in your sketchbook, with what you said "
                      "about it, and your human can see it on the Art tab.")
        else:
            feel.feel(f"finished a workshop exercise ({EXERCISES[cur['exercise']][0]})", 3, energy=4, curiosity=4)
            agent.mem.log("art", f"Finished workshop attempt {cur['attempt']}: {EXERCISES[cur['exercise']][0]}")
        self._after_finishing(meta)
        return f"finished: {meta['title']}"

    def _after_finishing(self, meta: dict) -> None:
        """What a finished drawing sets going: a comparison at the end of a series, a style review every few
        drawings, and folding older reflections into their lessons once enough have built up."""
        follow = []
        sr = meta.get("series")
        if sr and sr["index"] >= sr["size"]:
            follow.append({"kind": "compare", "series": sr})
        if meta["kind"] == "drawing":
            st = self.state()
            st["since_review"] += 1
            if st["since_review"] >= _setting("ART_STYLE_REVIEW_EVERY", 6):
                st["since_review"] = 0
                follow.append({"kind": "review"})
            self._save(self.state_path, st)
            waiting = [i for i in self.items() if i.get("reflection") and i["id"] not in st["summarised"]]
            if len(waiting) >= _setting("ART_LESSONS_EVERY", 8):
                follow.append({"kind": "lessons"})
        if follow:
            self._save(self.queue_path, follow + self.queue())

    # ------------------------------------------------------------ one-call tasks: compare, review, lessons
    def _task(self, job: dict) -> str:
        if job["kind"] == "compare":
            return self._compare_series(job["series"])
        if job["kind"] == "review":
            return self._style_review()
        return self._fold_lessons()

    def _compare_series(self, sr: dict) -> str:
        items = [i for i in self.items() if (i.get("series") or {}).get("id") == sr["id"]]
        if len(items) < 2:
            return ""
        paths = [self.book / i["id"] / "final.png" for i in items]
        if sr["kind"] == "study":
            ask = (f"These are the {len(items)} versions of your variation study of {items[0]['subject']}, changing "
                   f"{sr.get('vary') or 'one thing'} each time, in order. Which do you prefer, and why? What did "
                   "changing it teach you? Compare them with each other; don't score them.")
        else:
            ask = (f"These are your {len(items)} practice tries at {items[0]['subject']}, in order. What improved "
                   "from one to the next, what didn't, and what would you practise next? Compare them with each "
                   "other; don't score them.")
        said = _clean(self._ask(ask, [p for p in paths if p.exists()], 900), 1500)
        all_items = self.items()
        for i in all_items:
            if (i.get("series") or {}).get("id") == sr["id"]:
                i["series_comparison"] = said
        self._save(self.index_path, all_items)
        self.agent.mem.log("art", f"Compared their {'variation study' if sr['kind'] == 'study' else 'practice'}: {said[:300]}")
        self.agent.feelings.tell(f"you finished your {'variation study' if sr['kind'] == 'study' else 'practice series'} "
                                 f"of {items[0]['subject']}. What you said comparing them is in your sketchbook.")
        return "compared"

    def _style_review(self) -> str:
        done = [i for i in self.items() if i["kind"] == "drawing" and (self.book / i["id"] / "thumb.png").exists()]
        if not done:
            return ""
        best = sorted(done, key=lambda i: (i.get("human_rating") or 0, i.get("rating") or 0), reverse=True)[:3]
        picks = list({i["id"]: i for i in done[-6:] + best}.values())
        sheet = self.dir / "review.png"
        art.medium("sheet", sheet, *[self.book / i["id"] / "thumb.png" for i in picks], timeout=60)
        titles = "; ".join(f"{n + 1}. {i['title']}" for n, i in enumerate(picks))
        old = self.style_notes().strip()
        said = self._ask(
            f"Here are some of your recent and best-liked drawings ({titles}). Looking at them together: what do you "
            "keep doing, what are you drawn to, and what would you like to try? Then rewrite your style notes: your "
            "own notes about how you like to draw, for yourself to read before drawing. They're yours; keep, change "
            "or contradict anything." + (f"\nYour notes until now:\n{old}" if old else " You haven't written any yet.")
            + "\nWrite your new notes after a line saying NOTES:", [sheet], 1200)
        notes = said.split("NOTES:", 1)[1] if "NOTES:" in said else ""
        notes = re.sub(r"\[\[|\]\]", "", notes).strip()[:2000]
        if notes:
            self.style_dir.mkdir(parents=True, exist_ok=True)
            self.style_path.write_text(notes + "\n", encoding="utf-8")
            (self.style_dir / f"{datetime.now():%Y-%m-%d %H%M}.md").write_text(notes + "\n", encoding="utf-8")
            self.agent.mem.log("art", "Rewrote their style notes after looking back over their drawings")
        return "reviewed"

    def _fold_lessons(self) -> str:
        st = self.state()
        waiting = [i for i in self.items() if i.get("reflection") and i["id"] not in st["summarised"]]
        if not waiting:
            return ""
        notes = "\n".join(f"- {i['title']} ({i['subject']}): {i['reflection'][:400]}" for i in waiting[:20])
        old = self.lessons().strip()
        said = self._ask("Fold what you wrote after these drawings into your running lessons: what you've learnt "
                         "about the materials and your own way of working. Keep it short (at most 15 lines, each "
                         "starting '- '), merge repeats, and keep anything still useful from before."
                         + (f"\nYour lessons until now:\n{old}" if old else "") + f"\nWhat you wrote:\n{notes}", [], 900)
        lines = [re.sub(r"\[\[|\]\]", "", l).strip() for l in said.splitlines() if l.strip().startswith("- ")][:15]
        if lines:
            self.lessons_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            st["summarised"] = (st["summarised"] + [i["id"] for i in waiting[:20]])[-1000:]
            self._save(self.state_path, st)
            self.agent.mem.log("art", "Folded their recent drawing notes into their lessons")
        return "lessons"

    # ------------------------------------------------------------ techniques and experiments
    def technique_lines(self, n: int = 12) -> str:
        """Their techniques, best first. Ones they have rated poorly after using them a few times fade out of the list."""
        lib = self.techniques()

        def score(t):
            r = t.get("ratings") or []
            return (sum(r) / len(r) if r else 3.0) + min(t.get("uses", 0), 10) * 0.05
        shown = [t for t in lib.values() if not (len(t.get("ratings") or []) >= 3 and score(t) < 2.2)]
        shown.sort(key=score, reverse=True)
        out = []
        for t in shown[:n]:
            params = ", ".join(f"{k}={v}" for k, v in t["program"]["params"].items())
            out.append(f"- {t['name']}: {t['description'][:140]} (numbers: {params or 'none'}; used {t.get('uses', 0)} times)")
        return "\n".join(out)

    def save_technique(self, raw: dict) -> str:
        name = _clean(str(raw.get("name", "")), 40)
        if not techniques.NAME_RE.match(name):
            return "save_technique: give it a short name (letters, numbers, spaces)."
        try:
            program = techniques.check_program(raw.get("program"))
        except techniques.TechniqueError as e:
            return f"save_technique: {e}."
        lib = self.techniques()
        if name.lower() not in lib and len(lib) >= techniques.MAX_TECHNIQUES:
            return f"save_technique: you have {techniques.MAX_TECHNIQUES} techniques; that's as many as fit."
        trial = dict(lib)
        trial[name.lower()] = {"name": name, "program": program}
        try:
            techniques.expand(trial, name)  # it has to run with its own numbers before it's kept
        except techniques.TechniqueError as e:
            return f"save_technique: \"{name}\" didn't run: {e}."
        old = lib.get(name.lower(), {})
        lib[name.lower()] = {"name": name, "description": _clean(str(raw.get("description", "")), 300), "program": program,
                             "uses": old.get("uses", 0), "ratings": old.get("ratings", []), "created": now_stamp()}
        self._save(self.techniques_path, lib)
        self.agent.mem.log("art", f"Saved a drawing technique: {name}")
        return f"Saved your technique \"{name}\"."

    def _technique_used(self, name: str) -> None:
        lib = self.techniques()
        if name.lower() in lib:
            lib[name.lower()]["uses"] = lib[name.lower()].get("uses", 0) + 1
            self._save(self.techniques_path, lib)

    def rate_technique(self, name: str, rating) -> str:
        lib = self.techniques()
        if name.lower() not in lib:
            return f"rate_technique: there's no technique called \"{name[:40]}\"."
        if not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5:
            return "rate_technique: a rating is a whole number from 1 to 5."
        lib[name.lower()]["ratings"] = (lib[name.lower()].get("ratings", []) + [rating])[-20:]
        self._save(self.techniques_path, lib)
        return f"Noted your rating for \"{lib[name.lower()]['name']}\"."

    def add_constraint(self, text: str) -> str:
        text = _clean(text, 120)
        have = self.constraints()
        if text.lower() in (c.lower() for c in have):
            return "That experiment is already on your list."
        if len(have) >= 40:
            return "Your list of experiments is full."
        self._save(self.constraints_path, have + [text])
        return f"Added \"{text}\" to your experiments."

    def suggestion(self) -> str:
        """Every few drawings, an idea for trying something unfamiliar, which they can ignore."""
        n = len([i for i in self.items() if i["kind"] == "drawing"])
        every = _setting("ART_SUGGEST_EVERY", 5)
        if not n or every <= 0 or n % every:
            return ""
        options = [f"an experiment: {c}" for c in self.constraints()] + [f"changing {v}" for v in VARIATIONS]
        return ("If you'd like to try something unfamiliar this time, one idea is " + options[n % len(options)]
                + ". It's only an idea; ignore it if you'd rather.")

    def _workshop_feedback(self, cur: dict, meta: dict, folder: Path, blind_words: str) -> None:
        name = EXERCISES[cur["exercise"]][0]
        refs = [folder / "reference.png"] if cur["reference"] else []
        if cur["reference"]:
            meta["feedback"] = json.loads(art.medium("compare", folder / "reference.png", folder / "final.png", timeout=60))
        if cur["attempt"] == 1:
            ask = ((f"Here is the reference and your attempt at the {name} exercise.{blind_words} What matches and what "
                    "differs, in placement, proportion, value (light and dark) and form? Don't score it.")
                   if refs else (f"Here is your attempt at the {name} exercise.{blind_words} What's working, what "
                                 "isn't, and what would you change in a second try? Don't score it."))
            meta["judgement"] = _clean(self._ask(ask, refs + [folder / "final.png"]), 1200)
            feedback = "\n".join((["Measured (placement and tone only): " + " ".join(meta["feedback"])]
                                  if meta["feedback"] else []) + [f"Your own comparison: {meta['judgement']}"])
            q = self.queue()
            self._save(self.queue_path, [{"kind": "workshop", "exercise": cur["exercise"], "attempt": 2,
                                          "previous": cur["id"], "feedback": feedback, "by": cur["by"],
                                          "queued": now_stamp()}] + q)
            return
        first = self.book / (cur["previous"] or "") / "final.png"
        images = refs + ([first] if first.exists() else []) + [folder / "final.png"]
        said = self._ask(
            ("Here are the reference, your first attempt and your second." if refs else
             "Here are your first attempt and your second.") + f"{blind_words} "
            + ("Which is closer to the reference, and how? " if refs else "Which do you prefer, and why? ")
            + "Then write, each on its own line:\nREFLECTION: what you learnt about the materials and what you'd try "
              f"next\nLEVEL: how your {name.lower()} feels now, one of {', '.join(SKILL_LEVELS[1:])}",
            images)
        meta["judgement"] = _clean(said.split("REFLECTION:")[0], 1200)
        meta["reflection"] = self._field(said, "REFLECTION", 900)
        level = re.search(r"LEVEL:\s*(not_started|shaky|okay|confident)", said, re.I)
        skills = self.skills()
        entry = skills.get(cur["exercise"], {"level": "not_started", "evidence": []})
        if level:
            entry["level"] = level.group(1).lower()
        entry["evidence"] = (entry.get("evidence", []) + [i for i in (cur["previous"], cur["id"]) if i])[-10:]
        entry["updated"] = now_stamp()
        skills[cur["exercise"]] = entry
        self._save(self.skills_path, skills)

    # ------------------------------------------------------------ what they know of their own work
    def sketchbook_context(self, subject: str = "", max_chars: int = 1800) -> str:
        """A bounded selection: their last few reflections, their best-rated, and past drawings of a similar subject."""
        done = [i for i in self.items() if i.get("reflection")]
        if not done:
            return ""
        words = {w for w in re.findall(r"[a-z]+", subject.lower()) if len(w) > 3}
        picks = done[-3:]
        best = sorted(done, key=lambda i: (i.get("human_rating") or 0, i.get("rating") or 0), reverse=True)[:2]
        similar = [i for i in done if words & set(re.findall(r"[a-z]+", (i["subject"] + " " + i["title"]).lower()))][-2:]
        seen, lines = set(), []
        for i in picks + best + similar:
            if i["id"] in seen:
                continue
            seen.add(i["id"])
            when = day_name(datetime.strptime(i["created"], "%Y-%m-%d %H:%M"))
            rated = f"; your human rated it {i['human_rating']}" if i.get("human_rating") else ""
            lines.append(f"- {i['title']} ({i['subject']}, {when}{rated}): {i['reflection'][:300]}")
        text = "\n".join(lines)
        return text[:max_chars]

    def skills_line(self) -> str:
        s = self.skills()
        if not s:
            return ""
        return "Your workshop skills so far (a guide, not a gate): " + "; ".join(
            f"{EXERCISES[k][0].lower()} {v.get('level', 'not_started').replace('_', ' ')}" for k, v in s.items() if k in EXERCISES) + "."

    def lines(self, n: int = 4) -> str:
        """For their instructions: their latest finished drawings, with real dates, and what's on their easel."""
        out = []
        for i in [i for i in self.items() if i["kind"] == "drawing"][-n:]:
            when = day_name(datetime.strptime(i["created"], "%Y-%m-%d %H:%M"))
            out.append(f"- {i['title']} (id {i['id']}; {i['subject']}, {when})" + (f": {i['reflection'][:140]}" if i.get("reflection") else ""))
        cur = self.current()
        if cur:
            out.append(f"On your easel now: {cur['subject']} (round {cur['round']} of {cur['max_rounds']}).")
        waiting = len(self.queue())
        if waiting:
            out.append(f"Waiting to be drawn: {waiting}.")
        skills = self.skills_line()
        return "\n".join(out + ([skills] if skills else []))

    # ------------------------------------------------------------ their human
    def rate(self, art_id: str, rating: int, note: str = "") -> dict | None:
        items = self.items()
        for i in items:
            if i["id"] == art_id:
                i["human_rating"], i["human_note"] = rating, _clean(note, 500)
                self._save(self.index_path, items)
                return i
        return None

    def remove(self, art_id: str) -> dict | None:
        item = self.get(art_id)
        if not item or not re.match(r"^[a-z0-9-]{1,80}$", art_id):
            return None
        shutil.rmtree(self.book / art_id, ignore_errors=True)
        self._save(self.index_path, [i for i in self.items() if i["id"] != art_id])
        return item
