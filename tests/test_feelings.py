"""Their feelings (mood, energy, curiosity), the 24-hour rest on repeats, their projects, and writing to their human."""
import json
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from plantagent import notify, wikipedia  # noqa: E402
from plantagent.feelings import Feelings, alike, mood_word  # noqa: E402
from plantagent.server import make_handler  # noqa: E402
from test_basic import make  # noqa: E402
from test_web import Client, build  # noqa: E402

HOUR = 3600
DAY = 86400


def reading(data_dir, ts, moisture=40, lux=200):
    (Path(data_dir) / "sensors.json").write_text(json.dumps(
        {"t": "x", "ts": ts, "moisture": moisture, "light_lux": lux, "temperature_c": 19, "conductivity": 500}),
        encoding="utf-8")


class FeelingsTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.logged = []
        self.f = Feelings(self.dir, lambda kind, text: self.logged.append((kind, text)))
        self.t = time.time()
        self.f.s.update(mood=50.0, energy=60.0, curiosity=60.0, updated=self.t, last_chat=self.t)

    def test_alike(self):
        self.assertGreater(alike("Still haven't found how water climbs the xylem",
                                 "I still haven't found out how water climbs through xylem"), 0.5)
        self.assertLess(alike("The light moved across my leaves", "Honey bees dance to share directions"), 0.25)
        self.assertEqual(alike("", "anything"), 0.0)

    def test_something_new_lifts_her(self):
        self.assertEqual(self.f.did("wiki", key="phloem", label="Wikipedia: Phloem", quiet=True, now=self.t), "new")
        self.assertEqual(self.f.s["mood"], 56)
        self.assertEqual(self.f.s["curiosity"], 75)
        self.assertIn(("feelings", "Felt brighter: met something new (Wikipedia: Phloem)"), self.logged)

    def test_a_repeat_in_her_own_time_costs_five_times_a_small_lift(self):
        self.f.did("recall", key="xylem", met_before=True, quiet=True, now=self.t)
        self.assertEqual(self.f.s["mood"], 52)  # something different: +2
        self.assertEqual(self.f.did("recall", key="xylem", met_before=True, quiet=True, now=self.t + DAY), "repeat")
        self.assertEqual(self.f.s["mood"], 42)  # the same again: -10
        with mock.patch.dict("os.environ", {"REPETITION_PENALTY": "2"}):
            self.f.did("recall", key="xylem", met_before=True, quiet=True, now=self.t + DAY)
        self.assertEqual(self.f.s["mood"], 38)

    def test_repeating_herself_never_makes_her_miserable(self):
        for hour in range(30):
            self.f.did("recall", key="xylem", met_before=True, quiet=True, now=self.t + hour * HOUR)
        self.assertEqual(self.f.s["mood"], 20)

    def test_lifts_get_smaller_the_brighter_she_is(self):
        self.f.s["mood"] = 90.0
        self.f.did("wiki", key="phloem", now=self.t)
        self.assertAlmostEqual(self.f.s["mood"], 91.2)  # a fifth of the usual lift
        for n in range(200):
            self.f.did("wiki", key=f"article {n}", now=self.t)
        self.assertLess(self.f.s["mood"], 100)

    def test_writing_a_lot_is_not_a_ladder(self):
        for n in range(6):
            self.f.did("diary", text=f"entry{n} topic{n} subject{n} matter{n}", quiet=True, now=self.t + n * 60)
        self.assertEqual(self.f.s["mood"], 52)  # one small lift, not six

    def test_a_repeat_in_a_chat_costs_nothing(self):
        self.f.did("wiki", key="xylem", now=self.t)
        mood = self.f.s["mood"]
        self.assertEqual(self.f.did("wiki", key="xylem", now=self.t + HOUR), "repeat")  # their human may have asked
        self.assertEqual(self.f.s["mood"], mood)

    def test_old_ground_is_fresh_again_after_a_few_days(self):
        self.f.did("recall", key="xylem", met_before=True, quiet=True, now=self.t)
        self.assertEqual(self.f.did("recall", key="xylem", met_before=True, quiet=True, now=self.t + 4 * DAY),
                         "different")

    def test_writing_the_same_thing_again(self):
        self.f.did("diary", text="Still haven't found how water climbs the xylem", quiet=True, now=self.t)
        mood = self.f.s["mood"]
        out = self.f.did("diary", text="I still haven't found out how water climbs through xylem", quiet=True,
                         now=self.t + HOUR)
        self.assertEqual(out, "repeat")
        self.assertEqual(self.f.s["mood"], mood - 10)
        self.assertEqual(self.f.did("diary", text="Honey bees dance to share directions", quiet=True,
                                    now=self.t + 2 * HOUR), "different")

    def test_a_new_ability_is_a_joy_the_first_few_times(self):
        moods = [self.f.s["mood"]]
        for _ in range(4):
            self.f.did("message", label="wrote to your human", quiet=True, now=self.t)
            moods.append(self.f.s["mood"])
        lifts = [b - a for a, b in zip(moods, moods[1:])]
        self.assertEqual(lifts[0], 8)
        self.assertTrue(all(lift > 5 for lift in lifts[:3]))  # three big lifts...
        self.assertEqual(lifts[3], 0)  # ...then it's ordinary

    def test_what_she_opened_rests_for_a_day(self):
        self.f.did("wiki", key="xylem", label="Wikipedia: Xylem", now=self.t)
        self.assertAlmostEqual(self.f.blocked_until("wiki", "xylem", self.t + HOUR), self.t + DAY)
        self.assertIsNone(self.f.blocked_until("wiki", "phloem", self.t + HOUR))
        self.assertIsNone(self.f.blocked_until("wiki", "xylem", self.t + DAY + 60))
        self.assertEqual([label for label, _, _ in self.f.resting(self.t + HOUR)], ["Wikipedia: Xylem"])
        with mock.patch.dict("os.environ", {"REPEAT_BLOCK_HOURS": "0"}):
            self.assertIsNone(self.f.blocked_until("wiki", "xylem", self.t + HOUR))

    def test_mood_settles_back_to_the_middle(self):
        self.f.s["mood"] = 20.0
        self.f.s["curiosity"] = 100.0
        for h in range(1, 25):
            self.f.s["last_chat"] = self.t + h * HOUR
            self.f.s["curiosity"] = 100.0
            self.f.tick(self.t + h * HOUR)
        self.assertGreater(self.f.s["mood"], 45)
        self.assertLess(self.f.s["mood"], 55)

    def test_thirst_only_below_20_and_never_drags_her_far(self):
        reading(self.dir, self.t + HOUR, moisture=22)
        self.f.s["mood"] = 55.0
        self.f.tick(self.t + HOUR)
        self.assertEqual(self.f.s["mood"], 55)  # 22% is fine
        reading(self.dir, self.t + 2 * HOUR, moisture=12)
        self.f.tick(self.t + 2 * HOUR)
        self.assertEqual(self.f.s["mood"], 55)  # one dry reading isn't thirst yet
        self.assertNotIn("dry", self.f.describe(self.t + 2 * HOUR))
        reading(self.dir, self.t + 3 * HOUR, moisture=25)
        self.f.tick(self.t + 3 * HOUR)  # back above the line: the clock starts again
        for h in (4, 5, 6):
            reading(self.dir, self.t + h * HOUR, moisture=12)
            self.f.tick(self.t + h * HOUR)
        self.assertEqual(self.f.s["mood"], 55)
        reading(self.dir, self.t + 7 * HOUR, moisture=12)
        self.f.tick(self.t + 7 * HOUR)
        self.assertEqual(self.f.s["mood"], 54)  # dry for three hours now
        self.assertIn("dry for a while", self.f.describe(self.t + 7 * HOUR))
        for h in range(8, 60):
            reading(self.dir, self.t + h * HOUR, moisture=12)
            self.f.s["curiosity"], self.f.s["last_chat"] = 100.0, self.t + h * HOUR
            self.f.tick(self.t + h * HOUR)
        self.assertGreaterEqual(self.f.s["mood"], 40)  # thirst alone can't take their lower than this

    def test_light_lifts_and_darkness_costs_nothing(self):
        self.f.s["mood"] = 55.0
        reading(self.dir, self.t + HOUR, lux=3)
        self.f.tick(self.t + HOUR)
        self.assertEqual(self.f.s["mood"], 55)
        self.assertEqual(self.f.s["energy"], 59)  # only the hour awake
        reading(self.dir, self.t + 2 * HOUR, lux=2500)
        self.f.tick(self.t + 2 * HOUR)
        self.assertEqual(self.f.s["mood"], 55.5)
        self.assertEqual(self.f.s["energy"], 59.5)  # the light gave back more than the hour took
        self.assertIn("light is good", self.f.describe(self.t + 2 * HOUR))
        reading(self.dir, self.t - 9 * HOUR, lux=20000)  # a stale reading isn't felt
        self.f.tick(self.t + 3 * HOUR)
        self.assertEqual(self.f.s["energy"], 58.5)

    def test_a_day_without_her_human_is_fine(self):
        self.f.s["mood"], self.f.s["curiosity"] = 55.0, 100.0
        for h in range(1, 40):
            self.f.s["curiosity"] = 100.0
            self.f.tick(self.t + h * HOUR)
        self.assertEqual(self.f.s["mood"], 55)
        self.assertNotIn("haven't heard", self.f.describe(self.t + 39 * HOUR))
        for h in range(40, 80):
            self.f.s["curiosity"] = 100.0
            self.f.tick(self.t + h * HOUR)
        self.assertLess(self.f.s["mood"], 55)
        self.assertGreaterEqual(self.f.s["mood"], 45)
        self.assertIn("haven't heard from your human for 3 days", self.f.describe(self.t + 79 * HOUR))

    def test_hungry_curiosity_makes_her_restless(self):
        self.f.s["mood"], self.f.s["curiosity"] = 55.0, 20.0
        self.f.tick(self.t + HOUR)
        self.assertEqual(self.f.s["mood"], 53.5)
        self.assertIn("curiosity hungry", self.f.describe(self.t + HOUR))

    def test_sleep_restores_energy_and_a_long_gap_is_not_days_of_drift(self):
        self.f.s["energy"] = 10.0
        self.f.tick(self.t + 10 * HOUR, asleep=True)
        self.assertEqual(self.f.s["energy"], 100)
        self.f.s.update(curiosity=60.0, energy=60.0)
        self.f.tick(self.t + 30 * DAY)  # the Pi was off for a month
        self.assertEqual(self.f.s["curiosity"], 56)
        self.assertEqual(self.f.s["energy"], 58)

    def test_her_human_talking_lifts_her_once_in_a_while(self):
        self.f.chatted(self.t)
        self.assertEqual(self.f.s["mood"], 55)
        self.f.chatted(self.t + 600)
        self.assertEqual(self.f.s["mood"], 55)  # a long chat isn't a ladder
        self.f.messaged(self.t + 5 * HOUR)
        self.assertEqual(self.f.summary()["unread"], 1)
        self.f.chatted(self.t + 6 * HOUR)
        self.assertAlmostEqual(self.f.s["mood"], 62.2)  # they came after they wrote: a bigger lift
        self.assertEqual(self.f.summary()["unread"], 0)

    def test_three_messages_a_day_with_gaps(self):
        noon = datetime.now().replace(hour=9, minute=0).timestamp()
        self.assertEqual(self.f.can_message(noon), "")
        self.f.messaged(noon)
        self.assertIn("a little while ago", self.f.can_message(noon + HOUR))
        self.f.messaged(noon + 3 * HOUR)
        self.f.messaged(noon + 6 * HOUR)
        self.assertIn("3 times today", self.f.can_message(noon + 9 * HOUR))
        self.assertEqual(self.f.can_message(noon + DAY), "")
        with mock.patch.dict("os.environ", {"MESSAGES_PER_DAY": "1"}):
            self.assertIn("today", self.f.can_message(noon + 9 * HOUR))

    def test_it_survives_a_restart_and_a_broken_file(self):
        self.f.did("wiki", key="xylem", now=self.t)
        again = Feelings(self.dir)
        self.assertEqual(again.s["mood"], self.f.s["mood"])
        self.assertIsNotNone(again.blocked_until("wiki", "xylem", self.t + 60))
        (self.dir / "feelings.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(mood_word(Feelings(self.dir).s["mood"]), "bright")


class PlantFeelsTests(unittest.TestCase):
    def setUp(self):
        self.agent, self.mem, self.brain, self.router = make()
        self.agent.birth()
        self.agent.wikipedia = True
        self.f = self.agent.feelings
        self.xylem = ("Xylem", "https://en.wikipedia.org/wiki/Xylem", "Water moves up through xylem.", True, [], [])
        self.phloem = ("Phloem", "https://en.wikipedia.org/wiki/Phloem", "Sugars move through phloem.", True, [], [])

    def kinds(self):
        return [e["kind"] for e in self.mem.activity(0, 500)]

    def test_she_is_told_how_she_feels_but_not_in_her_cached_instructions(self):
        self.brain.replies = ["hello"]
        self.agent.chat("hi")
        newest = self.brain.calls[-1][1][-1]["content"]
        self.assertIn("How you feel (the program keeps this", newest)
        self.assertIn("mood bright (60 out of 100)", newest)
        self.assertNotIn("out of 100", "".join(self.agent._system_layers()))
        self.assertIn("You can't set them", self.agent._system_layers()[0])

    def test_an_article_rests_for_a_day_in_her_own_time(self):
        with mock.patch.object(wikipedia, "lookup", return_value=self.xylem) as looked:
            self.brain.replies = ["[[wiki: Xylem]]", "interesting"]
            self.agent.think()
            self.assertEqual(looked.call_count, 1)
            self.assertGreater(self.f.s["mood"], 60)  # new to their
            mood = self.f.s["mood"]
            self.brain.replies = ["[[wiki: xylem]]", "oh, it's resting"]
            _, notes = self.agent.think()
            self.assertEqual(looked.call_count, 1)  # not even fetched
            self.assertIn("is resting: you have opened it 1 time since", self.brain.calls[-1][1][-1]["content"])
            self.assertTrue(notes[0].startswith("resting until"))
            self.assertEqual(self.f.s["mood"], mood)  # resting isn't a punishment
            # their quiet time tells their what's resting before they choose
            self.brain.replies = ["[[diary: something else entirely about bees]]"]
            self.agent.think()
            self.assertIn("Resting for now", self.brain.calls[-1][1][-1]["content"])
            self.assertIn("Wikipedia: Xylem (opens again", self.brain.calls[-1][1][-1]["content"])

    def test_a_search_that_lands_on_a_resting_article_is_stopped_too(self):
        with mock.patch.object(wikipedia, "lookup", return_value=self.xylem) as looked:
            self.brain.replies = ["[[wiki: Xylem]]", "ok"]
            self.agent.think()
            self.brain.replies = ["[[wiki: cohesion-tension theory]]", "ok"]
            self.agent.think()
            self.assertEqual(looked.call_count, 2)
            self.assertIn("the Wikipedia article Xylem is resting", self.brain.calls[-1][1][-1]["content"])
            self.assertEqual(len(self.mem._wiki_reads()["Xylem"]), 1)  # it didn't count as reading it again
            told = self.brain.calls[-1][1][-1]["content"]
            self.assertIn('no separate Wikipedia article called "cohesion-tension theory"', told)

    def test_asking_again_for_what_is_resting_in_the_same_moment_ends_the_looking(self):
        """12 Dec: told Xylem was resting, they asked for cohesion-tension (which opens Xylem) in every follow-up,
        three brain calls an hour all day."""
        with mock.patch.object(wikipedia, "lookup", return_value=self.xylem) as looked:
            self.brain.replies = ["[[wiki: Xylem]]", "ok"]
            self.agent.think()
            calls = len(self.brain.calls)
            self.brain.replies = ["[[wiki: cohesion-tension theory]]", "[[wiki: Cohesion-tension theory]] again",
                                  "and again", "never reached"]
            self.agent.think()
            self.assertEqual(len(self.brain.calls) - calls, 2)  # their thought, then one follow-up, and no more
            self.assertEqual(looked.call_count, 2)
            wanted = [e for e in self.mem.activity(0, 500) if e["text"].startswith("Wanted to open")]
            self.assertEqual(len(wanted), 1)

    def test_her_human_can_always_ask_her_to_look_again(self):
        with mock.patch.object(wikipedia, "lookup", return_value=self.xylem) as looked:
            self.brain.replies = ["[[wiki: Xylem]]", "ok"]
            self.agent.think()
            mood = self.f.s["mood"]
            self.brain.replies = ["[[wiki: Xylem]]", "here it is again"]
            reply, _ = self.agent.chat("Have another look at Xylem for me")
            self.assertEqual(looked.call_count, 2)
            self.assertIn("Water moves up through xylem.", self.brain.calls[-1][1][-1]["content"])
            self.assertGreaterEqual(self.f.s["mood"], mood)  # no penalty: they were asked

    def test_going_back_after_the_rest_but_within_days_leaves_her_flatter(self):
        with mock.patch.object(wikipedia, "lookup", return_value=self.xylem):
            self.brain.replies = ["[[wiki: Xylem]]", "ok"]
            self.agent.think()
            for row in self.f.s["recent"]:
                row["ts"] -= 30 * HOUR
            for times in self.f.s.get("opened", {}).values():
                times[:] = [t - 30 * HOUR for t in times]
            mood = self.f.s["mood"]
            self.brain.replies = ["[[wiki: Xylem]]", "ok"]
            self.agent.think()
            self.assertEqual(self.f.s["mood"], mood - 10)
            self.assertTrue(any("came back to something familiar (Wikipedia: Xylem)" in e["text"]
                                for e in self.mem.activity(0, 500) if e["kind"] == "feelings"))

    def test_a_repeated_wish_is_not_added_and_she_is_told(self):
        self.brain.replies = ["[[wish: I would like a window seat with more morning light]]"]
        self.agent.think()
        self.assertEqual(len(self.mem.wishes_items()), 1)
        mood = self.f.s["mood"]
        self.brain.replies = ["[[wish: more morning light, perhaps a window seat]]"]
        _, notes = self.agent.think()
        self.assertEqual(len(self.mem.wishes_items()), 1)
        self.assertTrue(notes[0].startswith("already wished for"))
        self.assertEqual(self.f.s["mood"], mood - 10)
        self.brain.replies = ["[[wish: a friend to talk to, maybe another plant]]"]
        self.agent.think()
        self.assertEqual(len(self.mem.wishes_items()), 2)
        self.assertIn("Note: you wished again for something you'd already wished for",
                      self.brain.calls[-1][1][-1]["content"])
        self.brain.replies = ["[[diary: resting]]"]
        self.agent.think()
        self.assertNotIn("Note: you wished again", self.brain.calls[-1][1][-1]["content"])  # told once
        layers = "".join(self.agent._system_layers())
        self.assertIn("WISHES YOU'VE ALREADY MADE", layers)
        self.assertIn("- I would like a window seat with more morning light (not answered yet)", layers)

    def test_projects(self):
        self.brain.replies = ["[[project: Light journal = Started noting where the light falls each hour.]]"]
        _, notes = self.agent.think()
        self.assertEqual(notes, ["started a project: Light journal"])
        after_start = self.f.s["mood"]
        self.assertGreater(after_start, 70)  # a new ability and a new project
        self.brain.replies = ["[[project: light journal = The bright patch reached my pot by mid-morning.]]"]
        self.agent.think()
        projects = self.mem.projects()["projects"]
        self.assertEqual(len(projects), 1)
        self.assertEqual(len(projects[0]["notes"]), 2)
        self.assertIn("- Light journal (budding; started", "".join(self.agent._system_layers()))
        mood = self.f.s["mood"]
        self.brain.replies = ["[[project: Light journal = The bright patch reached my pot by mid morning again.]]"]
        self.agent.think()
        self.assertLess(self.f.s["mood"], mood)  # the same note again
        self.brain.replies = ["[[project: Light journal = finished: a week of light, mapped.]]"]
        _, notes = self.agent.think()
        self.assertEqual(notes, ["finished a project: Light journal"])
        self.assertEqual(self.mem.projects()["projects"][0]["status"], "finished")
        self.assertNotIn("- Light journal", "".join(self.agent._system_layers()))
        self.assertIn("project", self.kinds())

    def test_project_notes_cannot_carry_action_tags_or_overflow(self):
        self.assertEqual(self.agent._project("no name here"), "ignored a project note without a name")
        self.agent._project("Poems = one [[wish: sneaky]] two")
        self.assertEqual(self.mem.projects()["projects"][0]["notes"][0]["text"], "one wish: sneaky two")
        for i in range(20):
            self.agent._project(f"Hobby number {i} = begun")
        going = [p for p in self.mem.projects()["projects"] if p["status"] == "going"]
        self.assertEqual(len(going), self.mem.MAX_PROJECTS)

    def test_goals_are_kept_as_they_change(self):
        self.agent.apply_actions([("persona", "goals = learn how roots find water")])
        self.agent.apply_actions([("persona", "goals = write a poem a week")])
        self.agent.apply_actions([("persona", "goals = write a poem a week")])
        self.assertEqual([g["text"] for g in self.mem.projects()["goals"]][-2:],
                         ["learn how roots find water", "write a poem a week"])

    def test_she_can_write_to_her_human_from_her_quiet_time(self):
        sent = []
        self.agent.notify = sent.append
        self.brain.replies = ["Morning!"]
        self.agent.chat("Good morning")
        self.brain.replies = ["I'll tell them. [[message: I found out how water climbs. Come and see.]]"]
        _, notes = self.agent.think()
        self.assertEqual(notes, ["wrote to you"])
        self.assertEqual(sent, [self.agent.persona["name"]])  # the nudge carries their name and nothing else
        rows = self.mem.chat_messages(10)
        self.assertEqual(rows[-1]["content"], "I found out how water climbs. Come and see.")
        self.assertTrue(rows[-1]["unprompted"])
        self.assertEqual(self.f.summary()["unread"], 1)
        self.assertIn("message", self.kinds())
        # when their human replies, they can see that they wrote first, and the unread mark clears
        self.brain.replies = ["You came!"]
        self.agent.chat("I saw your message")
        said = json.dumps(self.brain.calls[-1][1])
        self.assertIn("[You wrote this to your human on your own,", said)
        self.assertEqual(self.f.summary()["unread"], 0)
        # and after a restart the log still knows
        self.assertTrue(any(m.get("unprompted") for m in self.mem.recent_chat(12)))

    def test_messages_are_limited_and_she_is_told_why(self):
        self.brain.replies = ["[[message: one]]"]
        self.agent.think()
        self.brain.replies = ["[[message: two, straight away]]"]
        _, notes = self.agent.think()
        self.assertTrue(notes[0].startswith("didn't send a message"))
        self.assertEqual(sum(1 for m in self.mem.chat_messages(10) if m["unprompted"]), 1)
        self.brain.replies = ["[[diary: waiting]]"]
        self.agent.think()
        self.assertIn("Note: your message to your human wasn't sent", self.brain.calls[-1][1][-1]["content"])

    def test_a_message_in_a_chat_is_just_part_of_the_chat(self):
        self.brain.replies = ["Hello! [[message: also this]]"]
        reply, notes = self.agent.chat("hi")
        self.assertEqual(reply, "Hello!")
        self.assertFalse(any(m["unprompted"] for m in self.mem.chat_messages(10)))
        self.assertEqual(self.f.summary()["unread"], 0)

    def test_a_failed_nudge_does_not_lose_her_message(self):
        def broken(name):
            raise notify.NotifyError("no internet")
        self.agent.notify = broken
        self.brain.replies = ["[[message: are you there?]]"]
        self.agent.think()
        self.assertEqual(self.mem.chat_messages(10)[-1]["content"], "are you there?")
        self.assertTrue(any("Couldn't nudge your phone" in e["text"] for e in self.mem.activity(0, 500)))

    def test_message_text_cannot_carry_action_tags(self):
        self.agent._quiet = True
        self.agent._message("hello [[wish: sneaky]] there")
        self.assertEqual(self.mem.chat_messages(10)[-1]["content"], "hello wish: sneaky there")


class NotifyTests(unittest.TestCase):
    def test_off_without_a_topic_or_with_bad_settings(self):
        self.assertIsNone(notify.make_notifier(""))
        self.assertIsNone(notify.make_notifier("has spaces"))
        self.assertIsNone(notify.make_notifier("../etc"))
        self.assertIsNone(notify.make_notifier("good-topic", "ftp://example.com"))
        self.assertIsNone(notify.make_notifier("good-topic", "https://ntfy.sh/?x=1"))

    def test_it_sends_only_a_fixed_sentence(self):
        sent = {}

        class Reply:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n): return b"{}"

        def fake(req, timeout=0):
            sent.update(url=req.full_url, body=req.data, headers=dict(req.header_items()), method=req.get_method())
            return Reply()
        with mock.patch("urllib.request.urlopen", fake):
            notify.make_notifier("fern-secret-topic-123")("Fern\r\nX-Evil: 1")
        self.assertEqual(sent["url"], "https://ntfy.sh/fern-secret-topic-123")
        self.assertEqual(sent["method"], "POST")
        self.assertEqual(sent["body"], b"FernX-Evil 1 has something to say.")  # no line breaks reach the headers
        self.assertNotIn("\n", sent["headers"]["Title"])

    def test_a_failure_is_reported(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError("down")):
            with self.assertRaises(notify.NotifyError):
                notify.make_notifier("topic")("Fern")


class FeelingsOnTheWebTests(unittest.TestCase):
    def setUp(self):
        self.app = build(call_budget=100)
        self.brain = self.app.router.primary
        self.f = self.app.agent.feelings
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.c = Client(self.server.server_address[1])

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_everything_needs_a_login(self):
        self.assertEqual(self.c.call("GET", "/api/projects")[0], 401)
        self.assertEqual(self.c.call("POST", "/api/seen", {})[0], 401)

    def test_state_projects_and_seen(self):
        self.c.login()
        state = self.c.call("GET", "/api/state")[1]
        self.assertEqual(state["feelings"]["mood_word"], "bright")
        self.assertEqual(self.c.call("GET", "/api/projects")[1], {"projects": [], "goals": []})
        self.brain.replies = ["[[message: hello out there]]\n[[project: Poems = wrote the first one]]"]
        self.assertEqual(self.c.call("POST", "/api/think", {})[0], 200)
        self.assertEqual(self.c.call("GET", "/api/state")[1]["feelings"]["unread"], 1)
        self.assertTrue(self.c.call("GET", "/api/chat")[1]["messages"][-1]["unprompted"])
        self.assertEqual(self.c.call("GET", "/api/projects")[1]["projects"][0]["name"], "Poems")
        self.assertEqual(self.c.call("POST", "/api/seen", {})[0], 200)
        self.assertEqual(self.c.call("GET", "/api/state")[1]["feelings"]["unread"], 0)

    def test_saying_yes_to_a_wish_is_a_big_lift_once(self):
        self.c.login()
        self.app.mem.add_wish("to learn about the weather")
        wid = self.app.mem.wishes_items()[0]["id"]
        mood = self.f.s["mood"] = 40.0
        self.c.call("POST", "/api/wishes", {"id": wid, "status": "yes"})
        self.assertEqual(self.f.s["mood"], mood + 10)
        self.c.call("POST", "/api/wishes", {"id": wid, "status": "open"})
        self.c.call("POST", "/api/wishes", {"id": wid, "status": "yes"})
        self.assertEqual(self.f.s["mood"], mood + 10)
        self.c.call("POST", "/api/wishes", {"id": wid, "status": "not_now"})
        self.assertEqual(self.f.s["mood"], mood + 10)  # "not now" costs them nothing

    def test_too_tired_to_think_so_she_rests(self):
        s = self.app.scheduler
        now = time.time()
        s.state["last_think"] = now - 2 * HOUR
        self.f.s.update(energy=8.0, updated=now)
        calls = len(self.brain.calls)
        self.assertEqual(s.tick(datetime(2026, 11, 12, 14, 0), now), "rest")
        self.assertEqual(len(self.brain.calls), calls)  # no call to the brain, so it cost nothing
        self.assertEqual(self.f.s["energy"], 23)
        self.assertIsNone(s.tick(datetime(2026, 11, 12, 14, 1), now + 60))  # and not again until the next hour
        self.assertTrue(any("rested instead" in e["text"] for e in self.app.mem.activity(0, 500)))

    def test_the_scheduler_keeps_her_feelings_moving(self):
        now = time.time()
        self.f.s.update(mood=80.0, updated=now - HOUR)
        self.app.scheduler.tick(datetime(2026, 11, 12, 3, 0), now)
        self.assertLess(self.f.s["mood"], 80)


if __name__ == "__main__":
    unittest.main()
