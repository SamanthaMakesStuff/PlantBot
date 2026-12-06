"""Update 2: dates in memory, corrections, the seven-day timeline, pausing projects, the stem-question move."""
import json
import sys
import threading
import unittest
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from plantagent import wikipedia  # noqa: E402
from plantagent.memory import fix_relative_dates  # noqa: E402
from plantagent.server import make_handler  # noqa: E402
from test_basic import make  # noqa: E402
from test_web import Client, build  # noqa: E402

NOW = datetime(2026, 11, 28, 19, 10)


class RelativeWordsTests(unittest.TestCase):
    def test_relative_words_get_the_actual_date(self):
        out = fix_relative_dates("Alex is away tomorrow; I felt odd yesterday; it was 3 weeks ago; next week too", NOW)
        self.assertIn("tomorrow (Sun 29 Nov)", out)
        self.assertIn("yesterday (Fri 27 Nov)", out)
        self.assertIn("3 weeks ago (about Sat 7 Nov)", out)
        self.assertIn("next week (around Sat 5 Dec)", out)

    def test_text_without_relative_words_is_unchanged(self):
        text = "Alex likes fiction, and the sensor reads every hour."
        self.assertEqual(fix_relative_dates(text, NOW), text)


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.agent, self.mem, self.brain, self.router = make()
        self.agent.birth()

    def test_remember_and_diary_and_projects_carry_actual_dates(self):
        self.mem.remember("Alex was away yesterday")
        self.mem.add_diary("I rested today")
        self.mem.project_note("Light journal", "started it today")
        self.assertRegex(self.mem.read_memory(), r"yesterday \(\w{3} \d{1,2} \w{3}\)")
        self.assertRegex(self.mem.read_diary_tail(), r"today \(\w{3} \d{1,2} \w{3}\)")
        self.assertRegex(self.mem.projects()["projects"][0]["notes"][0]["text"], r"today \(\w{3} \d{1,2} \w{3}\)")

    def test_a_correction_replaces_the_old_lines_and_keeps_them_in_the_archive(self):
        self.mem.replace_memory("- [2026-11-02 10:00] Alex's birthday is in March\n- [2026-11-02 10:01] Alex likes tea")
        gone = self.mem.correct_memory("Alex's birthday is in March", "Alex's birthday is in May")
        lines = self.mem.memory_lines()
        self.assertEqual(gone, 1)
        self.assertEqual(len(lines), 2)
        self.assertTrue(any("Alex likes tea" in l for l in lines))
        self.assertTrue(any("Correction: Alex's birthday is in May" in l for l in lines))
        self.assertFalse(any("in March\n" in l or l.endswith("in March") for l in lines))
        self.assertIn("in March", self.mem.archive_path.read_text(encoding="utf-8"))

    def test_a_correction_with_nothing_to_replace_is_still_kept(self):
        self.assertEqual(self.mem.correct_memory("zzz qqq", "The pot is blue"), 0)
        self.assertTrue(any("Correction: The pot is blue" in l for l in self.mem.memory_lines()))

    def test_correct_action_and_a_malformed_one(self):
        self.mem.replace_memory("- [2026-11-02 10:00] I water on Mondays")
        notes = self.agent.apply_actions([("correct", "I water on Mondays = I water about every fortnight")])
        self.assertTrue(notes[0].startswith("corrected a memory"))
        self.assertTrue(any("Correction:" in l for l in self.mem.memory_lines()))
        self.assertIn("ignored a correction", self.agent.apply_actions([("correct", "no equals sign")])[0])

    def test_timeline_groups_by_actual_date_and_leaves_older_days_out(self):
        today = datetime.now().strftime("%Y-%m-%d")
        old = (datetime.now() - timedelta(days=9)).strftime("%Y-%m-%d")
        rows = [{"id": 1, "t": f"{old} 09:00", "kind": "remember", "text": "something old"},
                {"id": 2, "t": f"{today} 09:00", "kind": "remember", "text": "something recent"},
                {"id": 3, "t": f"{today} 09:05", "kind": "diary", "text": "private words"}]
        self.mem.activity_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        text = self.mem.timeline()
        self.assertIn("something recent", text)
        self.assertNotIn("something old", text)
        self.assertNotIn("private words", text)
        self.assertIn("1 diary entry written", text)
        self.assertRegex(text, r"^\w{3} \d{1,2} \w{3}: ")
        for words in (" ago", "yesterday", "last week"):
            self.assertNotIn(words, text)

    def test_the_timeline_is_in_her_instructions(self):
        self.mem.log("remember", "a thing that happened")
        self.assertIn("THE LAST 7 DAYS, BY DATE", self.agent._system_layers()[2])

    def test_the_nightly_tidy_is_told_to_keep_dates(self):
        for n in range(14):
            self.mem.remember(f"fact {n}")
        self.brain.replies = ["- Mock line\nDIARY: rested"]
        self.agent._sleep()
        prompt = self.brain.calls[-1][1][-1]["content"]
        self.assertIn("Keep the date at the start of every line that has one", prompt)
        self.assertIn("the newer one wins", prompt)


class PausingTests(unittest.TestCase):
    def setUp(self):
        self.agent, self.mem, self.brain, self.router = make()
        self.agent.birth()
        self.mem.project_note("How water moves through a plant", "reading about xylem")

    def test_a_pausing_note_pauses_for_two_weeks_and_a_plain_note_picks_it_up(self):
        notes = self.agent.apply_actions([("project", "How water moves through a plant = pausing, I keep circling")])
        p = self.mem.projects()["projects"][0]
        self.assertEqual(p["status"], "paused")
        self.assertTrue(notes[0].startswith("paused a project"))
        until = datetime.strptime(p["paused_until"], "%Y-%m-%d %H:%M")
        self.assertAlmostEqual((until - datetime.now()).total_seconds(), 14 * 86400, delta=120)
        self.assertEqual(self.mem.project_lines(), "")
        self.assertIn("paused until", self.mem.paused_lines())
        self.assertNotIn("ago", self.mem.paused_lines())
        self.agent.apply_actions([("project", "How water moves through a plant = back to it")])
        self.assertEqual(self.mem.projects()["projects"][0]["status"], "going")
        self.assertNotIn("paused_until", self.mem.projects()["projects"][0])

    def test_she_is_asked_when_the_pause_ends_and_again_after_three_days(self):
        self.mem.set_project_pause("how water moves through a plant", True)
        after = datetime.now() + timedelta(days=15)
        self.assertEqual(len(self.mem.pauses_to_ask_about(after)), 1)
        self.assertEqual(self.mem.pauses_to_ask_about(after + timedelta(days=1)), [])
        self.assertEqual(len(self.mem.pauses_to_ask_about(after + timedelta(days=4))), 1)
        self.assertEqual(self.mem.pauses_to_ask_about(datetime.now() + timedelta(days=2)), [])

    def test_the_question_reaches_her_in_quiet_time_with_a_real_date(self):
        self.mem.set_project_pause("how water moves through a plant", True)
        data = self.mem.projects()
        data["projects"][0]["paused_until"] = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
        self.mem._save_projects(data)
        self.brain.replies = ["[[diary: resting]]"]
        self.agent.think()
        sent = json.dumps(self.brain.calls[-1][1][-1]["content"])
        self.assertIn("your pause on the project", sent)
        self.assertRegex(sent, r"ended on \w{3} \d{1,2} \w{3}")

    def test_reading_about_a_paused_projects_subject_picks_it_up(self):
        self.mem.set_project_pause("how water moves through a plant", True)
        article = ("Xylem", "https://en.wikipedia.org/wiki/Xylem",
                   "How water moves through a plant: the xylem carries it up.", True, [], [])
        self.agent.wikipedia = True
        with mock.patch.object(wikipedia, "lookup", return_value=article):
            self.brain.replies = ["[[wiki: Xylem]]", "interesting"]
            self.agent.chat("Have a look at xylem")
        self.assertEqual(self.mem.projects()["projects"][0]["status"], "going")

    def test_unrelated_reading_leaves_it_paused(self):
        self.mem.set_project_pause("how water moves through a plant", True)
        self.assertEqual(self.mem.wake_linked_projects("Bees make honey from nectar."), [])
        self.assertEqual(self.mem.projects()["projects"][0]["status"], "paused")

    def test_paused_projects_dont_count_towards_the_twelve(self):
        for n in range(12):
            self.mem.project_note(f"Distinct subject number {n} alphabet{n}", "x")
        self.mem.set_project_pause("how water moves through a plant", True)
        self.assertIsNotNone(self.mem.project_note("One more different thing entirely", "x")[0])

    def test_a_long_book_carries_her_threads_with_it(self):
        text = "\n\n".join(f"Chapter {n}. " + "word " * 400 for n in range(1, 400))
        entry = self.mem.save_document("Big.txt", text)
        self.assertGreater(entry["parts"], 1)
        self.brain.replies = [f"[[read: {entry['id']}]]", "ok"]
        self.agent.chat("Open the big book")
        sent = json.dumps(self.brain.calls[-1][1][-1]["content"])
        self.assertIn("Your own threads, held for you while you read a long book", sent)
        self.assertIn("How water moves through a plant", sent)



class WebTests(unittest.TestCase):
    def setUp(self):
        self.app = build()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.c = Client(self.server.server_address[1])
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def test_her_human_can_pause_and_resume_and_bad_input_is_refused(self):
        self.c.login()
        self.app.mem.project_note("Light journal", "first")
        self.assertEqual(self.c.call("POST", "/api/projects", {"key": "light journal", "action": "bogus"})[0], 400)
        self.assertEqual(self.c.call("POST", "/api/projects", {"key": "nothing", "action": "pause"})[0], 404)
        status, body, _ = self.c.call("POST", "/api/projects", {"key": "light journal", "action": "pause"})
        self.assertEqual(status, 200)
        self.assertEqual(body["projects"][0]["status"], "paused")
        status, body, _ = self.c.call("POST", "/api/projects", {"key": "light journal", "action": "resume"})
        self.assertEqual(body["projects"][0]["status"], "going")

    def test_projects_and_timeline_need_the_password(self):
        self.assertEqual(self.c.call("GET", "/api/timeline")[0], 401)
        self.assertEqual(self.c.call("POST", "/api/projects", {"key": "x", "action": "pause"})[0], 401)
        self.c.login()
        self.assertEqual(self.c.call("GET", "/api/timeline")[0], 200)


if __name__ == "__main__":
    unittest.main()
