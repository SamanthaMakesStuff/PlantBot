"""Milestones 3 and 4: pencil grades, colour names, brush, watercolour and smudge; saved techniques; experiments,
variation studies and practice; carrying on with a drawing; style notes and lessons; the three workshop sets."""
import json
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from plantagent import drawspec, techniques  # noqa: E402
from plantagent.server import make_handler  # noqa: E402
from test_art import HAVE_MEDIUM, STROKES, needs_medium, round_reply, with_medium  # noqa: E402
from test_basic import make  # noqa: E402
from test_web import Client, build  # noqa: E402

if HAVE_MEDIUM:
    from PIL import Image  # noqa: E402
    from medium import workshop as ws  # noqa: E402
    from medium.canvas import Canvas  # noqa: E402

FINISH = {"title": "T", "statement": "S"}


class GradesAndColourTests(unittest.TestCase):
    def test_pencil_grades_become_hardness(self):
        self.assertEqual(drawspec.stroke({"points": [[1, 1]], "grade": "9H"})["params"]["hardness"], 1.0)
        self.assertEqual(drawspec.stroke({"points": [[1, 1]], "params": {"grade": "9b"}})["params"]["hardness"], 0.0)
        hb = drawspec.stroke({"points": [[1, 1]], "grade": "HB"})
        self.assertEqual(hb["grade"], "HB")
        self.assertTrue(0.3 < hb["params"]["hardness"] < 0.6)
        with self.assertRaises(drawspec.SpecError) as e:
            drawspec.stroke({"points": [[1, 1]], "grade": "12B"})
        self.assertIn("9H to 9B", str(e.exception))
        with self.assertRaises(drawspec.SpecError):
            drawspec.stroke({"points": [[1, 1]], "tool": "ink", "grade": "2B"})

    def test_colour_names_and_tool_names(self):
        self.assertEqual(drawspec.stroke({"points": [[1, 1]], "color": "Steel Blue"})["color"], "#4682b4")
        self.assertEqual(drawspec.canvas({"paper_color": "ivory"})["paper_color"], "#fffff0")
        self.assertEqual(drawspec.stroke({"points": [[1, 1]], "tool": "watercolor"})["tool"], "watercolour")
        self.assertEqual(drawspec.stroke({"points": [[1, 1]], "tool": "paint"})["tool"], "brush")
        self.assertEqual(len(drawspec.COLOUR_NAMES), 148)


@needs_medium
class NewToolTests(unittest.TestCase):
    def canvas(self):
        return Canvas({"aspect": "square", "paper_color": "#ffffff", "paper_roughness": 0.5, "seed": 2}, long_side=400)

    def test_soft_grades_are_darker_than_hard(self):
        hard, soft = self.canvas(), self.canvas()
        line = {"points": [[100, 500, 0.6], [900, 500, 0.6]], "tool": "pencil", "size": 20}
        hard.draw([{**line, "grade": "6H"}])
        soft.draw([{**line, "grade": "6B"}])
        band = (slice(190, 210), slice(60, 340))
        self.assertGreater(soft.cov[band].mean(), hard.cov[band].mean() * 2)

    def test_the_brush_lays_colour_and_runs_dry(self):
        c = self.canvas()
        c.draw([{"points": [[50, 500, 0.7], [950, 500, 0.7]], "tool": "brush", "color": "#c03030", "size": 60,
                 "params": {"dryness": 0.9}}])
        start, end = c.cov[180:220, 25:80].mean(), c.cov[180:220, 330:380].mean()
        self.assertGreater(start, end)
        rgb = c.pig[190:210, 30:70].sum(axis=(0, 1))
        self.assertGreater(rgb[0], rgb[2] * 2)  # red paint

    def test_wet_paint_picks_up_what_is_under_it(self):
        dry, wet = self.canvas(), self.canvas()
        under = {"points": [[100, 500, 0.8], [900, 500, 0.8]], "tool": "brush", "color": "#2040d0", "size": 80,
                 "params": {"dryness": 0}}
        over = {"points": [[500, 300, 0.8], [500, 700, 0.8]], "tool": "brush", "color": "#e0e020", "size": 60,
                "params": {"dryness": 0}}
        dry.draw([under, {**over, "params": {"dryness": 0, "wetness": 0}}])
        wet.draw([under, {**over, "params": {"dryness": 0, "wetness": 1}}])
        spot = (slice(195, 205), slice(195, 205))
        self.assertGreater(wet.image().crop((195, 195, 205, 205)).getpixel((5, 5))[2],
                           dry.image().crop((195, 195, 205, 205)).getpixel((5, 5))[2])

    def test_watercolour_glazes_rather_than_covers(self):
        c = self.canvas()
        c.draw([{"points": [[100, 500], [900, 500]], "tool": "watercolour", "color": "#f0c020", "size": 200, "opacity": 0.6},
                {"points": [[500, 200], [500, 800]], "tool": "watercolour", "color": "#2050f0", "size": 200, "opacity": 0.6}])
        img = c.image()
        yellow, blue, both = img.getpixel((60, 200)), img.getpixel((200, 100)), img.getpixel((200, 200))
        self.assertLess(sum(both), sum(yellow))
        self.assertLess(sum(both), sum(blue))  # the overlap is darker than either: a glaze
        self.assertGreater(both[1], both[2] * 0.6)  # and it isn't simply the top colour

    def test_smudge_drags_tone_into_bare_paper(self):
        c = self.canvas()
        c.draw([{"points": [[400, 300, 0.9], [400, 700, 0.9]], "tool": "charcoal", "size": 60}])
        before = c.cov[180:220, 200:240].mean()
        c.draw([{"points": [[400, 500, 0.9], [600, 500, 0.9]], "tool": "smudge", "size": 50, "params": {"strength": 1}}])
        self.assertGreater(c.cov[190:210, 200:240].mean(), before)

    def test_new_references_and_colour_words(self):
        for name in ("grades", "ink", "brush", "watercolour", "smudge", "colour"):
            self.assertIsNotNone(ws.reference(name), name)
        for name in ("contour", "gesture", "stippling", "massing"):
            self.assertIsNone(ws.reference(name))
        ref = ws.reference("colour")
        self.assertIn("about as warm", " ".join(ws.compare(ref, ref)))
        red = Image.new("RGB", ref.size, (220, 60, 40))
        self.assertIn("warmer", " ".join(ws.compare(ref, red)))

    def test_leaf_references_are_leaves_in_grey_or_colour(self):
        for name in ("anatomy", "venation", "shapes", "leaflight", "greens", "leafpaint", "sprig"):
            ref = ws.reference(name)
            self.assertIsNotNone(ref, name)
            self.assertEqual(ref.size, (ws.SIDE, ws.SIDE))
            grey = ref.convert("L")
            self.assertLess(grey.getextrema()[0], 120, name)  # something dark is drawn on the light sheet
        self.assertIsNone(ws.reference("varieties"))  # their own choice of plants: no reference
        self.assertIn("warm", " ".join(ws.compare(ws.reference("greens"), ws.reference("greens"))))
        shapes = ws.reference("shapes").convert("L")
        self.assertLess(shapes.getpixel((int(ws.SIDE * 0.17), int(ws.SIDE * 0.74))), 100)  # the round leaf is solid


class TechniqueTests(unittest.TestCase):
    def test_the_evaluator_does_sums_and_nothing_else(self):
        self.assertAlmostEqual(techniques.evaluate("x + 2*cos(0) - i", {"x": 10, "i": 3}), 9.0)
        self.assertEqual(techniques.evaluate(5, {}), 5.0)
        for bad in ("__import__('os')", "x.real", "open('f')", "lambda: 1", "[1, 2]", "'a' * 3", "y", "2 ** 99",
                    "1/0", "x if x else 1", True, None, "a" * 300):
            with self.assertRaises(techniques.TechniqueError, msg=str(bad)[:30]):
                techniques.evaluate(bad, {"x": 1})

    def lib(self):
        leaf = {"name": "leaf", "program": techniques.check_program(
            {"params": {"x": 500, "y": 500, "s": 40},
             "steps": [{"stroke": {"tool": "ink", "points": [["x", "y"], ["x + s", "y - s"]], "size": "s/10"}}]})}
        sprig = {"name": "sprig", "program": techniques.check_program(
            {"params": {"x": 300, "n": 3},
             "steps": [{"repeat": {"count": "n", "steps": [{"use": {"name": "leaf", "args": {"x": "x + 50*i"}}}]}}]})}
        return {"leaf": leaf, "sprig": sprig}

    def test_repeat_and_use_build_strokes(self):
        out = techniques.expand(self.lib(), "sprig", {"n": 4})
        self.assertEqual(len(out), 4)
        self.assertEqual([s["points"][0][0] for s in out], [300.0, 350.0, 400.0, 450.0])
        with self.assertRaises(techniques.TechniqueError):
            techniques.expand(self.lib(), "sprig", {"wrong": 1})

    def test_limits_on_size_and_depth(self):
        lib = self.lib()
        with self.assertRaises(techniques.TechniqueError):
            techniques.expand(lib, "sprig", {"n": 400})  # more than a use can make
        loop = {"loop": {"name": "loop", "program": {"params": {}, "steps": [{"use": {"name": "loop"}}]}}}
        with self.assertRaises(techniques.TechniqueError):
            techniques.expand(loop, "loop")
        with self.assertRaises(techniques.TechniqueError):
            techniques.check_program({"params": {"X!": 1}, "steps": [{}]})


@needs_medium
class StudioMoreTests(unittest.TestCase):
    def setUp(self):
        with_medium(self)
        env = mock.patch.dict(os.environ, {"ART_ROUNDS": "2", "ART_WORKSHOP_ROUNDS": "2", "DRAWINGS_PER_DAY": "5",
                                           "ART_STUDY_SIZE": "2", "ART_PRACTICE_ATTEMPTS": "2"})
        env.start()
        self.addCleanup(env.stop)
        self.agent, self.mem, self.brain, self.router = make()
        self.agent.birth()
        self.studio = self.agent.studio

    def one_drawing(self, extra=None, reflection="REFLECTION: good\nRATING: 3"):
        obj = {"new_canvas": {"seed": 1}, "strokes": STROKES, "finish": FINISH, **(extra or {})}
        self.brain.replies += ["ok\n```json\n" + json.dumps(obj) + "\n```", reflection]
        return self.studio.step()

    def test_she_is_told_about_the_new_tools_and_actions(self):
        how = self.agent._system_layers()[0]
        for words in ("9H to 9B", "watercolour", "[[study:", "[[practice:", "| try:", "continue ID", "the tools: grades"):
            self.assertIn(words, how)

    def test_saving_using_and_rating_a_technique(self):
        self.studio.request("leaves")
        program = {"params": {"x": 500, "y": 500}, "steps": [{"repeat": {"count": "5", "steps": [
            {"stroke": {"tool": "pencil", "points": [["x + 20*i", "y"], ["x + 20*i", "y + 40"]]}}]}}]}
        self.brain.replies = ["ok\n```json\n" + json.dumps(
            {"new_canvas": {"seed": 1}, "save_technique": {"name": "grass", "description": "short upright strokes",
                                                           "program": program}}) + "\n```",
                              "ok\n```json\n" + json.dumps({"use_technique": {"name": "grass", "args": {"x": 100}},
                                                            "rate_technique": {"name": "grass", "rating": 4},
                                                            "finish": FINISH}) + "\n```",
                              "REFLECTION: fine\nRATING: 3"]
        self.studio.step()
        self.assertIn("Saved your technique", json.dumps(self.studio.current()["pending"]))
        self.studio.step()
        t = self.studio.techniques()["grass"]
        self.assertEqual((t["uses"], t["ratings"]), (1, [4]))
        self.assertEqual(self.studio.items()[0]["strokes"], 5)
        self.assertIn("grass: short upright strokes", self.studio.technique_lines())

    def test_a_bad_technique_is_refused_with_a_reason(self):
        self.assertIn("didn't run", self.studio.save_technique(
            {"name": "bad", "program": {"params": {}, "steps": [{"stroke": {"points": [["nope", 1]]}}]}}))
        self.assertIn("short name", self.studio.save_technique({"name": "!!", "program": {}}))
        self.assertEqual(self.studio.techniques(), {})

    def test_poorly_rated_techniques_fade(self):
        prog = {"params": {}, "steps": [{"stroke": {"points": [[1, 1], [2, 2]]}}]}
        self.studio.save_technique({"name": "meh", "program": prog})
        self.studio.save_technique({"name": "good", "program": prog})
        for _ in range(3):
            self.studio.rate_technique("meh", 1)
        self.assertNotIn("meh", self.studio.technique_lines())
        self.assertIn("good", self.studio.technique_lines())

    def test_an_experiment_she_chooses_is_noted_and_tagged(self):
        self.assertTrue(self.agent.apply_actions([("draw", "a teacup | try: only one colour")])[0].startswith("put"))
        self.one_drawing({"add_constraint": "left hand only"})
        self.assertIn("You chose to try this: only one colour", json.dumps(self.brain.calls[-2][1]))
        self.assertIn("tried: only one colour", self.studio.items()[0]["tags"])
        self.assertIn("left hand only", self.studio.constraints())

    def test_carrying_on_with_a_finished_drawing(self):
        self.studio.request("a pear")
        self.one_drawing()
        first = self.studio.items()[0]
        self.assertTrue(self.agent.apply_actions([("draw", f"continue {first['id']}")])[0].startswith("put"))
        self.brain.replies += ["more\n```json\n" + json.dumps({"strokes": STROKES[:1], "finish": FINISH}) + "\n```",
                               "REFLECTION: better\nRATING: 4"]
        self.studio.step()
        second = self.studio.items()[-1]
        self.assertEqual(second["strokes"], 3)  # the two it had, and one more
        self.assertEqual((second["continue_from"], second["generation"]), (first["id"], 2))
        self.assertIn("continued", second["tags"])
        self.assertIn("ignored", self.agent.apply_actions([("draw", "continue no-such-drawing")])[0])

    def test_a_variation_study_ends_with_a_comparison(self):
        self.assertTrue(self.agent.apply_actions([("study", "a pear | vary: the tool")])[0].startswith("started"))
        self.one_drawing()
        self.assertIn("version 1 of 2 in a variation study", json.dumps(self.brain.calls[-2][1]))
        self.one_drawing()
        self.assertIn("Version 1", json.dumps(self.brain.calls[-2][1]))
        self.brain.replies += ["I prefer the second: the ink is livelier."]
        self.assertEqual(self.studio.step(), "compared")
        self.assertEqual(sum(1 for p in self.brain.calls[-1][1][0]["content"] if p.get("type") == "image"), 2)
        items = self.studio.items()
        self.assertTrue(all("livelier" in i["series_comparison"] for i in items))
        self.assertIn("study: the tool", items[0]["tags"])

    def test_practice_without_a_subject_picks_the_least_practised(self):
        self.studio._save(self.studio.skills_path, {k: {"level": "confident"} for k in
                                                    ("control", "form", "placement", "texture", "observation", "own",
                                                     "grades", "ink", "brush", "watercolour", "smudge", "colour",
                                                     "contour", "gesture", "stippling")})
        self.agent.apply_actions([("practice", "")])
        self.assertIn("big shapes of tone", self.studio.queue()[0]["subject"])  # massing, not yet practised

    def test_style_notes_review_and_lessons(self):
        with mock.patch.dict(os.environ, {"ART_STYLE_REVIEW_EVERY": "1", "ART_LESSONS_EVERY": "1"}):
            self.studio.request("a pear")
            self.one_drawing()
            self.assertEqual([j["kind"] for j in self.studio.queue()], ["review", "lessons"])
            self.brain.replies += ["I keep drawing pears.\nNOTES:\nI like loose ink.", "- Ink lines need pressure."]
            self.assertEqual(self.studio.step(), "reviewed")
            self.assertEqual(self.studio.style_notes().strip(), "I like loose ink.")
            self.assertEqual(len(self.studio.style_versions()), 1)
            self.assertEqual(self.studio.step(), "lessons")
            self.assertIn("Ink lines need pressure", self.studio.lessons())
            self.studio.request("a fig")
            self.one_drawing()
            first_round = json.dumps(self.brain.calls[-2][1])
            self.assertIn("Your own style notes", first_round)
            self.assertIn("Your lessons so far", first_round)

    def test_workshop_sets(self):
        self.assertEqual(self.studio.request_workshop(set_name="tools"), 6)
        self.assertEqual(self.studio.request_workshop(set_name="ways"), 4)
        self.assertEqual(self.studio.request_workshop(set_name="nonsense"), 0)
        self.assertIn("grades", [j["exercise"] for j in self.studio.queue()])
        self.assertEqual(self.studio.request_workshop(set_name="leaves"), 8)

    def test_the_leaf_workshop_comes_with_notes_on_leaves(self):
        from plantagent.artist import EXERCISES, LESSONS, WORKSHOP_SETS
        self.assertEqual(set(LESSONS), set(WORKSHOP_SETS["leaves"][1]))
        self.assertTrue(set(WORKSHOP_SETS["leaves"][1]) <= set(EXERCISES) & set(ws.EXERCISES))
        self.studio.request_workshop(["venation"])
        self.brain.replies = [round_reply()]
        self.studio.step()
        sent = json.dumps(self.brain.calls[-1][1])
        self.assertIn("Vein patterns", sent)
        self.assertIn("Some notes for this exercise", sent)
        self.assertIn("peltate", sent)
        self.assertEqual(sent.count('"type": "image"'), 1)  # the reference
        self.assertTrue(self.agent.apply_actions([("workshop", "sprig")])[0].startswith("went back"))


@needs_medium
class ArtWebMoreTests(unittest.TestCase):
    def setUp(self):
        with_medium(self)
        self.app = build()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.c = Client(self.server.server_address[1])
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def test_workshop_sets_and_her_notes_on_the_art_tab(self):
        self.c.login()
        self.assertEqual(self.c.call("POST", "/api/art/workshop", {"set": "nope"})[0], 400)
        self.assertEqual(self.c.call("POST", "/api/art/workshop", {"set": "tools"})[1]["added"], 6)
        body = self.c.call("GET", "/api/art")[1]
        self.assertEqual(set(body["sets"]), {"basics", "tools", "ways", "leaves"})
        for key in ("style_notes", "style_versions", "lessons", "techniques"):
            self.assertIn(key, body)


if __name__ == "__main__":
    unittest.main()
