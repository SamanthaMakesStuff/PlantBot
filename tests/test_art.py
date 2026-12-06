"""The drawing medium, the plant's studio (the draw, look, revise loop), the workshop, their sketchbook and the Art tab."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from plantagent import art, drawspec  # noqa: E402
from plantagent.artist import Studio, logistics, parse_reply  # noqa: E402
from plantagent.server import make_handler  # noqa: E402
from test_basic import make  # noqa: E402
from test_web import Client, build  # noqa: E402

try:  # the medium needs numpy and Pillow; without them those tests are skipped
    import numpy  # noqa: F401
    from PIL import Image  # noqa: F401
    sys.path.insert(0, str(HERE.parent / "art"))
    from medium import workshop as ws  # noqa: E402
    from medium.canvas import Canvas  # noqa: E402
    HAVE_MEDIUM = True
except ImportError:
    HAVE_MEDIUM = False
needs_medium = unittest.skipUnless(HAVE_MEDIUM, "numpy and Pillow aren't installed here")

STROKES = [{"points": [[100, 100, 0.3], [500, 140, 0.8], [900, 120, 0.4]], "tool": "pencil", "size": 4},
           {"points": [[200, 600], [800, 650]], "tool": "ink", "color": "#1a1a1a", "size": 5}]


def round_reply(strokes=STROKES, finish=None, canvas=True, look=None):
    obj = {"strokes": strokes}
    if canvas:
        obj["new_canvas"] = {"aspect": "square", "paper_color": "#f0ece4", "paper_roughness": 0.5, "seed": 3}
    if finish:
        obj["finish"] = finish
    if look:
        obj["look"] = look
    return "Laying in the big shapes.\n```json\n" + json.dumps(obj) + "\n```"


def with_medium(test):
    p = mock.patch.dict(os.environ, {"ART_PYTHON": sys.executable, "ART": "on"})
    p.start()
    test.addCleanup(p.stop)
    art._checked[:] = [0.0, False, ""]


class DrawspecTests(unittest.TestCase):
    def test_a_stroke_is_filled_in_and_clamped(self):
        s = drawspec.stroke({"points": [[-50, 2000], [10, 10, 5]], "tool": "charcoal", "size": 999, "opacity": 3})
        self.assertEqual(s["points"], [[0.0, 1000.0, 0.5], [10.0, 10.0, 1.0]])
        self.assertEqual(s["size"], 200.0)
        self.assertEqual(s["opacity"], 1.0)
        self.assertEqual(s["params"]["grain"], 0.85)
        self.assertEqual(drawspec.stroke({"points": [[900, 900]]}, "portrait")["points"][0][0], 750.0)

    def test_mistakes_say_what_was_wrong_and_how_to_fix_it(self):
        for raw, words in (({"points": [[1, 1]], "tool": "crayon"}, "tool should be one of"),
                           ({"points": []}, "points should be a list"),
                           ({"points": [[1, "x"]]}, "y should be a number"),
                           ({"points": [[1, 1, 2, 3]]}, "each point should be"),
                           ({"points": [[1, 1]], "color": "notacolour"}, "color should be a colour"),
                           ({"points": [[1, 1]], "tool": "ink", "params": {"hardness": 1}}, "doesn't have a setting"),
                           ({"points": [[1, 1]] * (drawspec.MAX_POINTS + 1)}, "at most"),
                           ("a string", "a stroke is an object")):
            with self.assertRaises(drawspec.SpecError) as e:
                drawspec.stroke(raw)
            self.assertIn(words, str(e.exception))
        with self.assertRaises(drawspec.SpecError):
            drawspec.canvas({"aspect": "round"})
        with self.assertRaises(drawspec.SpecError):
            drawspec.canvas({"paper_color": "javascript:alert(1)"})

    def test_reply_parsing(self):
        words, obj, problem = parse_reply(round_reply())
        self.assertEqual(words, "Laying in the big shapes.")
        self.assertEqual(len(obj["strokes"]), 2)
        self.assertEqual(problem, "")
        self.assertIsNotNone(parse_reply('bare {"undo": 2} json')[1])
        self.assertIn("couldn't be read", parse_reply("```json\n{\"strokes\": [,]}\n```")[2])
        self.assertIn("no JSON", parse_reply("just words")[2])
        self.assertIn("no JSON object", parse_reply("```json\n[1, 2]\n```")[2])


@needs_medium
class MediumTests(unittest.TestCase):
    def canvas(self, rough=0.6):
        return Canvas({"aspect": "square", "paper_color": "#f0ece4", "paper_roughness": rough, "seed": 4}, long_side=400)

    def test_light_pencil_is_broken_by_the_grain_and_heavy_fills_it(self):
        light, heavy = self.canvas(), self.canvas()
        light.draw([{"points": [[100, 500, 0.15], [900, 500, 0.15]], "tool": "pencil", "size": 30}])
        heavy.draw([{"points": [[100, 500, 0.95], [900, 500, 0.95]], "tool": "pencil", "size": 30}])
        band = (slice(185, 215), slice(60, 340))
        self.assertGreater(heavy.cov[band].mean(), light.cov[band].mean() * 1.5)
        self.assertGreater(light.cov[band].std(), 0.02)  # broken, not flat

    def test_the_blank_paper_is_plain_flat_white(self):
        c = Canvas({"aspect": "square", "paper_roughness": 1.0, "seed": 9}, long_side=200)
        self.assertEqual(c.image().getextrema(), ((255, 255), (255, 255), (255, 255)))

    def test_passes_build_tone_and_the_eraser_lifts_it(self):
        c = self.canvas()
        one = {"points": [[100, 500, 0.6], [900, 500, 0.6]], "tool": "charcoal", "size": 40}
        c.draw([one])
        first = c.cov[190:210, 60:340].mean()
        c.draw([one, one])
        built = c.cov[190:210, 60:340].mean()
        self.assertGreater(built, first)
        c.draw([{"points": [[100, 500, 0.9], [900, 500, 0.9]], "tool": "eraser", "size": 60, "opacity": 1}])
        self.assertLess(c.cov[190:210, 60:340].mean(), built)

    def test_no_uniform_lines_or_flat_fills(self):
        c = self.canvas()
        c.draw([{"points": [[100, 300, 0.05], [500, 300, 1.0], [900, 300, 0.05]], "tool": "ink", "size": 12}])
        widths = [(c.cov[:, x] > 0.3).sum() for x in (60, 200, 340)]
        self.assertGreater(widths[1], widths[0])  # pressure gives the width
        c.draw([{"points": [[100, 700, 0.8], [900, 700, 0.8]], "tool": "charcoal", "size": 80}])
        self.assertGreater(c.cov[270:290, 80:320].std(), 0.03)

    def test_the_same_strokes_and_seed_give_the_same_picture(self):
        a, b = self.canvas(), self.canvas()
        a.draw(STROKES)
        b.draw(STROKES)
        self.assertEqual(a.image().tobytes(), b.image().tobytes())

    def test_references_and_comparison_in_plain_words(self):
        for name in ("control", "form", "placement", "observation"):
            self.assertIsNotNone(ws.reference(name))
        self.assertIsNone(ws.reference("texture"))
        ref = ws.reference("placement")
        same = ws.compare(ref, ref)
        self.assertIn("in about the same place", same[0])
        self.assertIn("matches closely", " ".join(same))
        shifted = Image.new("RGB", ref.size, (255, 255, 255))
        shifted.paste(ref.crop((0, 0, ref.width - 200, ref.height)), (200, 0))
        self.assertIn("to the right", ws.compare(ref, shifted)[0])
        self.assertFalse(any(ch.isdigit() for line in same for ch in line))  # words, never a score

    def test_command_line_render_look_grid_thumb_and_chart(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "d.json"
            src.write_text(json.dumps({"canvas": {"seed": 2}, "strokes": STROKES}))
            cli = str(HERE.parent / "art" / "medium_cli.py")
            r = subprocess.run([sys.executable, cli, "render", src, Path(tmp) / "f.png", "--look", Path(tmp) / "l.png",
                                "--region", "0,0,500,500", "--grid"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            sm = json.loads(r.stdout)
            self.assertEqual(sm["strokes"], 2)
            self.assertIn("Darkest", sm["words"])
            with Image.open(Path(tmp) / "l.png") as seen:
                self.assertEqual(max(seen.size), 768)
            src.write_text(json.dumps({"canvas": {"aspect": "oval"}, "strokes": []}))
            bad = subprocess.run([sys.executable, cli, "render", src, Path(tmp) / "x.png"], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 1)
            self.assertIn("aspect should be", bad.stderr)


@needs_medium
class StudioTests(unittest.TestCase):
    def setUp(self):
        with_medium(self)
        self.env = mock.patch.dict(os.environ, {"ART_ROUNDS": "3", "ART_WORKSHOP_ROUNDS": "2"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.agent, self.mem, self.brain, self.router = make()
        self.agent.birth()
        self.studio = self.agent.studio

    def images_in(self, call):
        return sum(1 for m in call[1] if isinstance(m["content"], list) for p in m["content"] if p.get("type") == "image")

    def test_she_is_offered_drawing_once_the_medium_is_set_up(self):
        how = self.agent._system_layers()[0]
        self.assertIn("[[draw:", how)
        self.assertIn("[[workshop:", how)
        with mock.patch.dict(os.environ, {"ART": "off"}):
            self.assertNotIn("[[draw:", self.agent._system_layers()[0])
            self.assertIn("isn't set up", self.agent.apply_actions([("draw", "a pear")])[0])

    def test_a_whole_drawing_draw_look_revise_finish_reflect(self):
        mood, energy = self.agent.feelings.s["mood"], self.agent.feelings.s["energy"]
        self.assertTrue(self.agent.apply_actions([("draw", "a pear on a plate")])[0].startswith("put a drawing"))
        self.brain.replies = [round_reply(look={"grid": True}),
                              round_reply([{"points": [[300, 300], [320, 330]], "tool": "charcoal"}], canvas=False,
                                          finish={"title": "Pear", "statement": "A pear, quickly."}),
                              "REFLECTION: The shading worked; the plate didn't.\nRATING: 4"]
        self.assertEqual(self.studio.step(), "drew round 1")
        first = self.brain.calls[-1]
        self.assertIn("HOW DRAWING WORKS", first[0])
        self.assertIn("Your current mood is", json.dumps(first[1]))
        self.assertEqual(self.images_in(first), 0)
        self.assertTrue(self.studio.step().startswith("finished"))
        second = self.brain.calls[-2]
        self.assertEqual(self.images_in(second), 1)  # they see the canvas, and only the newest view
        self.assertIn("with a coordinate grid", json.dumps(second[1]))
        item = self.studio.items()[0]
        self.assertEqual((item["title"], item["rating"], item["strokes"]), ("Pear", 4, 3))
        self.assertIn("plate didn't", item["reflection"])
        folder = self.studio.book / item["id"]
        for name in ("final.png", "thumb.png", "drawing.json", "meta.json", "rounds/round-1.json", "rounds/look-1.png"):
            self.assertTrue((folder / name).exists(), name)
        self.assertIsNone(self.studio.current())
        self.assertGreater(self.agent.feelings.s["energy"], energy - 4)  # making something gives energy back
        self.assertGreater(self.agent.feelings.s["mood"], mood)
        self.assertEqual(self.mem.projects()["projects"][0]["name"], "Drawing")
        self.assertIn("Pear", self.agent._system_layers()[2])

    def test_mistakes_are_told_next_round_and_the_rounds_run_out(self):
        self.studio.request("anything")
        self.brain.replies = [round_reply([{"points": [[1, 1]], "tool": "crayon"}] + STROKES),
                              "no json at all", round_reply(canvas=False), "TITLE: T\nSTATEMENT: S\nREFLECTION: R\nRATING: 2"]
        self.studio.step()
        self.studio.step()
        self.assertIn("Stroke 1 wasn't drawn: tool should be one of", json.dumps(self.brain.calls[-1][1][-1]))
        self.studio.step()  # round 3 of 3: finished even without a finish
        self.assertIn("no JSON object", json.dumps(self.brain.calls[-2][1][-1]))
        self.assertIn("last round", json.dumps(self.brain.calls[-2][1][-1]))
        self.assertEqual(self.studio.items()[0]["title"], "T")

    def test_one_drawing_a_day_from_her(self):
        self.agent.apply_actions([("draw", "a pear")])
        self.assertEqual(self.agent.apply_actions([("draw", "a cat")]), ["no more drawings today"])

    def test_blind_mode_describes_the_canvas_instead(self):
        with mock.patch.dict(os.environ, {"ART_BLIND": "on"}):
            self.studio.request("anything")
            self.brain.replies = [round_reply(), round_reply(canvas=False), round_reply(canvas=False), "REFLECTION: ok\nRATING: 3"]
            for _ in range(3):
                self.studio.step()
        self.assertTrue(all(self.images_in(c) == 0 for c in self.brain.calls))
        self.assertTrue(any("What's on the canvas" in json.dumps(c[1]) for c in self.brain.calls))
        self.assertEqual(self.studio.items()[0]["mode"], "blind")

    def test_the_workshop_attempt_feedback_retry_reflect_and_skills(self):
        self.assertEqual(self.studio.request_workshop(["placement"]), 1)
        self.assertEqual(self.studio.request_workshop(["placement"]), 0)  # already waiting
        self.brain.replies = [round_reply(), round_reply(canvas=False), "The square is too small and too far left.",
                              round_reply(), round_reply(canvas=False),
                              "The second is closer.\nREFLECTION: Placing big shapes first helped.\nLEVEL: okay"]
        self.studio.step()
        self.assertEqual(self.images_in(self.brain.calls[-1]), 1)  # the reference
        self.studio.step()  # attempt 1 finished, feedback given, attempt 2 waiting
        q = self.studio.queue()
        self.assertEqual((q[0]["exercise"], q[0]["attempt"]), ("placement", 2))
        self.assertIn("Measured (placement and tone only)", q[0]["feedback"])
        self.assertIn("too small", q[0]["feedback"])
        self.studio.step()
        self.assertIn("This is your second attempt", json.dumps(self.brain.calls[-1][1]))
        self.studio.step()
        self.assertEqual(self.images_in(self.brain.calls[-1]), 3)  # reference, first and second
        skills = self.studio.skills()
        self.assertEqual(skills["placement"]["level"], "okay")
        self.assertEqual(len(skills["placement"]["evidence"]), 2)
        self.assertTrue(all(i["kind"] == "workshop" for i in self.studio.items()))
        self.assertIn("placement and proportion okay", self.studio.skills_line())

    def test_she_can_go_back_to_one_exercise_once_a_day(self):
        self.assertTrue(self.agent.apply_actions([("workshop", "form")])[0].startswith("went back"))
        self.assertEqual(self.agent.apply_actions([("workshop", "texture")]), ["no more workshop today"])
        self.assertIn("doesn't exist", self.agent.apply_actions([("workshop", "juggling")])[0])

    def test_a_medium_that_keeps_failing_ends_the_session(self):
        self.studio.request("anything")
        self.brain.replies = [round_reply()]
        self.studio.step()
        with mock.patch.object(art, "medium", side_effect=art.ArtError("broken")):
            self.assertEqual([self.studio.step() for _ in range(3)], ["medium problem", "medium problem", "gave up"])
        self.assertIsNone(self.studio.current())

    def test_mood_only_touches_logistics_and_only_when_switched_on(self):
        self.agent.feelings.s["energy"] = 90
        self.assertEqual(logistics(self.agent.feelings), {"extra_rounds": 0, "practice_pick": "least"})
        with mock.patch.dict(os.environ, {"ART_MOOD_LOGISTICS": "on"}):
            self.assertEqual(logistics(self.agent.feelings)["extra_rounds"], 2)

    def test_the_scheduler_draws_a_round_but_not_at_night_or_during_a_chat(self):
        from plantagent.scheduler import Scheduler
        app = mock.Mock(agent=self.agent, router=self.router, mem=self.mem, last_chat=0, lock=threading.RLock())
        sched = Scheduler(app)
        self.studio.request("anything")
        day = datetime.now().replace(hour=12)
        self.assertTrue(sched.art_due(day, time.time()))
        self.assertFalse(sched.art_due(day.replace(hour=23), time.time()))
        app.last_chat = time.time()
        self.assertFalse(sched.art_due(day, time.time()))

    def test_sketchbook_context_uses_real_dates_and_stays_bounded(self):
        items = [{"id": f"d{n}", "kind": "drawing", "title": f"Pear {n}", "subject": "a pear", "created": "2026-11-20 10:00",
                  "reflection": "x" * 600, "rating": n % 5 + 1, "human_rating": None} for n in range(20)]
        self.studio._save(self.studio.index_path, items)
        text = self.studio.sketchbook_context("a pear")
        self.assertLessEqual(len(text), 1800)
        self.assertIn("Fri 20 Nov", text)
        self.assertNotIn(" ago", text)


@needs_medium
class ArtWebTests(unittest.TestCase):
    def setUp(self):
        with_medium(self)
        self.env = mock.patch.dict(os.environ, {"ART_ROUNDS": "2"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.app = build()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.c = Client(self.server.server_address[1])
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        studio = self.app.agent.studio
        studio.request("a pear", by="human")
        self.app.agent.router.primary.replies = [round_reply(), round_reply(canvas=False), "REFLECTION: fine\nRATING: 3"]
        studio.step()
        studio.step()
        self.item = studio.items()[0]

    def test_everything_needs_the_password(self):
        for method, path, body in (("GET", "/api/art", None), ("GET", f"/api/art/{self.item['id']}.png", None),
                                   ("GET", f"/api/art/{self.item['id']}/thumb.png", None),
                                   ("POST", "/api/art/rate", {"id": self.item["id"], "rating": 3}),
                                   ("POST", "/api/art/workshop", {}), ("POST", "/api/art/remove", {"id": self.item["id"]})):
            self.assertEqual(self.c.call(method, path, body)[0], 401, path)

    def test_list_pictures_rate_workshop_and_remove(self):
        self.c.login()
        status, body, _ = self.c.call("GET", "/api/art")
        self.assertEqual(status, 200)
        self.assertTrue(body["available"])
        self.assertEqual(body["items"][0]["id"], self.item["id"])
        self.assertEqual(self.c.call("GET", f"/api/art/{self.item['id']}.png")[0], 200)
        self.assertEqual(self.c.call("GET", f"/api/art/{self.item['id']}/thumb.png")[0], 200)
        self.assertEqual(self.c.call("GET", "/api/art/nothing.png")[0], 404)
        self.assertEqual(self.c.call("GET", "/api/art/..%2f..%2fetc%2fpasswd.png")[0], 404)
        for bad in (0, 6, "5", True, 2.5):
            self.assertEqual(self.c.call("POST", "/api/art/rate", {"id": self.item["id"], "rating": bad})[0], 400)
        self.assertEqual(self.c.call("POST", "/api/art/rate", {"id": "missing", "rating": 3})[0], 404)
        self.assertEqual(self.c.call("POST", "/api/art/rate", {"id": self.item["id"], "rating": 5, "note": "lovely"})[0], 200)
        self.assertEqual(self.app.agent.studio.get(self.item["id"])["human_rating"], 5)
        self.assertEqual(self.c.call("POST", "/api/art/workshop", {})[1]["added"], 6)
        self.assertEqual(self.c.call("POST", "/api/art/workshop", {})[1]["added"], 0)
        self.assertEqual(self.c.call("POST", "/api/art/remove", {"id": self.item["id"]})[0], 200)
        self.assertEqual(self.c.call("GET", f"/api/art/{self.item['id']}.png")[0], 404)


@needs_medium
class SoilChartTests(unittest.TestCase):
    def setUp(self):
        with_medium(self)
        self.agent, self.mem, self.brain, self.router = make()
        self.agent.birth()
        now = time.time()
        rows = [{"ts": now - 5 * 86400 + i * 3600 * 6, "moisture": 40 - i + (25 if i == 10 else 0), "light_lux": 300,
                 "temperature_c": 19.0 + i % 2, "conductivity": 120} for i in range(20)]
        (Path(self.mem.dir) / "soil_history.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    def test_she_can_look_at_her_soil_chart_twice_a_day(self):
        for _ in range(2):
            self.brain.replies = ["[[chart: soil 7]]", "I see it."]
            self.agent.chat("Have a look at your soil chart")
            self.assertIn("Here is your soil chart", json.dumps(self.brain.calls[-1][1][-1]["content"]))
        self.brain.replies = ["[[chart: soil 7]]", "ok"]
        self.agent.chat("Again?")
        self.assertIn("twice today", json.dumps(self.brain.calls[-1][1][-1]["content"]))

    def test_the_summary_uses_real_dates_only(self):
        rows = [json.loads(line) for line in (Path(self.mem.dir) / "soil_history.jsonl").read_text().splitlines()]
        _, summary = art.soil_chart(rows, 7)
        self.assertIn("Waterings", summary)
        self.assertNotIn(" ago", summary)
        with self.assertRaises(art.ArtError):
            art.soil_chart(rows[:1], 7)


if __name__ == "__main__":
    unittest.main()
