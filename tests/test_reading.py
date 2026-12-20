"""The reading record, book parts, the Wikipedia shelf and pictures, soil only when there's news, a sense of
proportion, and room to write."""
import base64
import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from plantagent import senses, wikipedia  # noqa: E402
from plantagent.agent import parse_actions  # noqa: E402
from plantagent.memory import Memory  # noqa: E402
from plantagent.server import make_handler  # noqa: E402
from test_basic import make  # noqa: E402
from test_pictures import grey_png  # noqa: E402
from test_web import Client, build  # noqa: E402

HOUR = 3600

PAGE = '''<div class="mw-parser-output"><div class="shortdescription noprint">Species of plant</div>
<style>.x{color:red}</style><div role="note" class="hatnote">Not to be confused with Peperomia.</div>
<table class="infobox biota"><tbody><tr><th colspan="2">Pilea peperomioides</th></tr>
<tr><td colspan="2" class="infobox-image"><span typeof="mw:File"><a href="/wiki/File:Pilea.jpg"><img
 src="//upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Pilea.jpg/250px-Pilea.jpg" width="250" data-file-width="4000"/></a></span>
<div class="infobox-caption">A potted plant</div></td></tr>
<tr><td>Kingdom:</td><td><a href="/wiki/Plant">Plantae</a></td></tr></tbody></table>
<p><b>Pilea peperomioides</b><sup class="reference"><a href="#n1">[1]</a></sup> is a plant. Area is
<span class="mwe-math-element"><span style="display:none"><math alttext="{\\displaystyle A=\\pi r^{2}}"><mi>A</mi></math></span>
<img src="https://wikimedia.org/api/rest_v1/media/math/render/svg/abc" class="mwe-math-fallback-image-inline" alt="x"></span>.</p>
<div class="mw-heading mw-heading2"><h2 id="Description">Description</h2><span class="mw-editsection">[edit]</span></div>
<figure typeof="mw:File/Thumb"><a href="/wiki/File:Leaf.svg"><img src="//upload.wikimedia.org/wikipedia/commons/thumb/c/cd/Leaf.svg/250px-Leaf.svg.png"
 width="250" data-file-width="512"/></a><figcaption>A peltate leaf, <a href="/wiki/X">seen</a> from above</figcaption></figure>
<p>It grows to 30&#160;cm.<img src="//upload.wikimedia.org/wikipedia/commons/thumb/f/f0/Flag.svg/20px-Flag.svg.png" width="20" data-file-width="900"/>
<img src="//evil.example.com/tracker.png" width="300" alt="not ours"/></p>
<ul><li>Round leaves</li><li>Long petioles</li></ul>
<table class="wikitable"><caption>Care by season</caption><tbody><tr><th>Season</th><th>Water</th></tr>
<tr><td>Summer</td><td>Weekly</td></tr><tr><td>Winter</td><td>Fortnightly<br>or less</td></tr></tbody></table>
<div class="mw-heading mw-heading2"><h2 id="References">References</h2></div><div class="reflist"><ol class="references"><li>A book</li></ol></div>
<div class="navbox"><table><tr><td>Lots of links</td></tr></table></div></div>'''


def write_reading(data_dir, ts, moisture=38, lux=200):
    (Path(data_dir) / "sensors.json").write_text(json.dumps(
        {"t": time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)), "ts": ts, "moisture": moisture, "light_lux": lux,
         "temperature_c": 19.5, "conductivity": 120, "battery": 90}), encoding="utf-8")


class BookPartsTests(unittest.TestCase):
    def setUp(self):
        self.mem = Memory(Path(tempfile.mkdtemp()))

    def parts(self, text):
        entry = self.mem.save_document("Book.txt", text)
        return [self.mem.read_document(entry["id"], n)[1] for n in range(1, entry["parts"] + 1)]

    @mock.patch.object(Memory, "DOC_PART_CHARS", 1000)
    @mock.patch.object(Memory, "CUT_WINDOW", 300)
    def test_a_part_stops_at_a_chapter_heading(self):
        text = "Opening. " + "word " * 170 + "\n\nChapter 2\n\n" + "more " * 300
        parts = self.parts(text)
        self.assertEqual("".join(parts), text)  # nothing lost, nothing repeated
        self.assertTrue(parts[1].startswith("Chapter 2"))
        self.assertEqual(len(parts), 3)

    @mock.patch.object(Memory, "DOC_PART_CHARS", 1000)
    @mock.patch.object(Memory, "CUT_WINDOW", 300)
    def test_otherwise_at_a_paragraph_or_a_sentence_never_mid_word(self):
        text = ("A paragraph of plain words. " * 6 + "\n\n") * 15
        parts = self.parts(text)
        self.assertEqual("".join(parts), text)
        self.assertTrue(all(p.endswith("\n\n") for p in parts[:-1]))
        text = "One sentence here. " * 120
        parts = self.parts(text)
        self.assertEqual("".join(parts), text)
        self.assertTrue(all(p.rstrip().endswith(".") for p in parts))
        self.assertEqual("".join(self.parts("x" * 2500)), "x" * 2500)  # nothing to break at: cut where it falls

    @mock.patch.object(Memory, "DOC_PART_CHARS", 1000)
    def test_the_reading_record(self):
        entry = self.mem.save_document("Long book.txt", "leaf. " * 500)  # 3 parts
        item = lambda: next(i for i in self.mem.library_items() if i["id"] == entry["id"])
        self.assertEqual(item()["progress"], "not read yet")
        self.assertEqual(self.mem.next_part(entry["id"]), 1)
        self.mem.note_read(entry["id"], 1)
        self.assertRegex(item()["progress"], r"^read part 1 of 3, last on \d+ \w{3}; part 2 is next$")
        self.mem.note_read(entry["id"], 3)
        self.assertRegex(item()["progress"], r"^read parts 1, 3 of 3, last on .*; part 2 is next$")
        self.assertEqual(self.mem.next_part(entry["id"]), 2)
        self.mem.note_read(entry["id"], 2)
        self.assertRegex(item()["progress"], r"^read all 3 parts, finished \d+ \w{3}$")
        self.assertIsNone(self.mem.next_part(entry["id"]))
        self.mem.note_read("no-such-book", 1)  # ignored

    def test_books_from_before_the_record_count_their_notes(self):
        entry = self.mem.save_document("Old.txt", "A short old document.")
        self.mem.save_notes(entry["id"], 1, "Summary: old\n- a point", "old")
        self.assertEqual(self.mem.library_items()[0]["progress"], "read all of it")


class WikipediaShelfTests(unittest.TestCase):
    def setUp(self):
        self.mem = Memory(Path(tempfile.mkdtemp()))

    def test_notes_go_on_articles_she_has_read(self):
        self.assertIsNone(self.mem.add_wiki_note("Xylem", "never read it"))
        with mock.patch("plantagent.memory.now_stamp", return_value="2026-11-10 09:00"):
            self.mem.note_wiki_read("Xylem")
        self.mem.note_wiki_read("Pit (botany)")
        self.assertEqual(self.mem.add_wiki_note("xylem", "the probe section is [[wish: sneaky]] unresolved"), "Xylem")
        self.assertEqual(self.mem.add_wiki_note("pit botany", "structure only"), "Pit (botany)")
        self.assertIn("the probe section is wish: sneaky unresolved", self.mem.wiki_notes("Xylem"))
        shelf = self.mem.wiki_shelf()
        self.assertEqual([a["title"] for a in shelf], ["Pit (botany)", "Xylem"])  # most recently read first
        self.assertEqual(shelf[1]["url"], "https://en.wikipedia.org/wiki/Xylem")
        self.assertIn("- Xylem (read once, last on 10 Nov; 1 of your notes)", self.mem.wiki_shelf_lines())


class ProjectsTests(unittest.TestCase):
    def setUp(self):
        self.mem = Memory(Path(tempfile.mkdtemp()))

    def test_soil_logs_are_joined_with_notes_in_order(self):
        with mock.patch("plantagent.memory.now_stamp", return_value="2026-11-12 17:03"):
            self.mem.project_note("Soil log, quiet hours", "first")
        data = self.mem.projects()
        data["projects"].append({"key": "soil log", "name": "Soil log", "started": "2026-11-13 10:00",
                                 "status": "going", "notes": [{"t": "2026-11-13 10:00", "text": "second"}]})
        data["projects"].append({"key": "poems", "name": "Poems", "started": "2026-11-14 10:00", "status": "going",
                                 "notes": [{"t": "2026-11-14 10:00", "text": "a poem"}]})
        self.mem._save_projects(data)
        joined = self.mem.merge_projects("soil log")
        self.assertEqual(joined["name"], "Soil log")
        self.assertEqual([n["text"] for n in joined["notes"]], ["first", "second"])
        self.assertEqual(sorted(p["name"] for p in self.mem.projects()["projects"]), ["Poems", "Soil log"])
        self.assertIsNone(self.mem.merge_projects("soil log"))  # nothing left to join

    def test_a_nearly_identical_name_is_the_same_project(self):
        self.mem.project_note("Soil log", "one")
        project, what = self.mem.project_note("Soil log, quiet hours", "two")
        self.assertEqual((project["name"], what, len(project["notes"])), ("Soil log", "note", 2))
        self.mem.project_note("Light journal", "a different thing")
        self.mem.project_note("Hobby number 1", "x")
        self.mem.project_note("Hobby number 10", "y")
        self.assertEqual(len(self.mem.projects()["projects"]), 4)


class SoilTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.now = time.time()

    def test_a_reading_carries_its_clock_time(self):
        then = time.localtime(self.now - 60)
        write_reading(self.dir, self.now - 60)
        text = senses.describe_senses(self.dir, self.now)
        self.assertIn(f"taken at {time.strftime('%H:%M', then)} today: soil comfortable (38% moisture)", text)
        self.assertIn("soil salts low (120 µS/cm)", text)
        self.assertNotIn("ago", text)
        self.assertNotIn("plant food", text)
        self.assertRegex(senses.taken(self.now - 26 * HOUR, self.now), r"^at \d\d:\d\d (yesterday|on \w{3} \d+ \w{3})$")
        self.assertRegex(senses.taken(self.now - 5 * 86400, self.now), r"^at \d\d:\d\d on \w{3} \d+ \w{3}$")

    def test_left_out_when_there_is_no_news(self):
        write_reading(self.dir, self.now)
        text = senses.describe_senses(self.dir, self.now, soil=False)
        self.assertIn("Nothing new from your soil sensor.", text)
        self.assertNotIn("38%", text)
        self.assertIn("no soil sensor", senses.describe_senses(Path(tempfile.mkdtemp()), self.now, soil=False))

    def test_every_reading_is_kept_for_the_chart(self):
        logged = []
        for n in range(4):
            write_reading(self.dir, self.now + n * HOUR, moisture=40 - n)
            senses.notice(self.dir, lambda k, t: logged.append(t), self.now + n * HOUR)
            senses.notice(self.dir, lambda k, t: logged.append(t), self.now + n * HOUR + 60)  # same reading: once
        rows = senses.soil_history(self.dir, now_ts=self.now + 4 * HOUR)
        self.assertEqual([r["moisture"] for r in rows], [40, 39, 38, 37])
        self.assertEqual(set(rows[0]), {"ts", "t", "moisture", "light_lux", "temperature_c", "conductivity"})
        self.assertEqual(senses.soil_history(self.dir, days=0.01, now_ts=self.now + 30 * 86400), [])
        (self.dir / "soil_history.jsonl").write_text("broken\n" + json.dumps({"ts": self.now, "moisture": 5}) + "\n")
        self.assertEqual(len(senses.soil_history(self.dir, now_ts=self.now)), 1)
        self.assertEqual(senses.soil_history(Path(tempfile.mkdtemp())), [])


class WikipediaPageTests(unittest.TestCase):
    def test_tables_fact_box_captions_and_formulas_come_through(self):
        text, pictures = wikipedia.read_page(PAGE)
        self.assertIn("[Fact box]\nPilea peperomioides", text)
        self.assertIn("Kingdom: Plantae\n[End of fact box]", text)
        self.assertIn("[Table: Care by season]\nSeason | Water\nSummer | Weekly\nWinter | Fortnightly, or less\n[End of table]", text)
        self.assertIn("== Description ==", text)
        self.assertIn("Area is A=\\pi r^{2} .", text)
        self.assertIn("- Round leaves\n- Long petioles", text)
        self.assertIn("[Picture 1: A potted plant]", text)
        self.assertIn("[Picture 2: A peltate leaf, seen from above]", text)
        for gone in ("[1]", "[edit]", "Not to be confused", "color:red", "Lots of links", "A book", "Species of plant",
                     "not ours", "\x00"):
            self.assertNotIn(gone, text)
        self.assertEqual(len(pictures), 2)  # the flag icon and the picture from another website aren't counted
        self.assertEqual(pictures[0]["url"], "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Pilea.jpg/960px-Pilea.jpg")
        self.assertEqual(pictures[1]["url"], "https://upload.wikimedia.org/wikipedia/commons/thumb/c/cd/Leaf.svg/960px-Leaf.svg.png")

    def test_picture_addresses(self):
        small = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Small.jpg/250px-Small.jpg"
        self.assertEqual(wikipedia._bigger(small, 800), "https://upload.wikimedia.org/wikipedia/commons/a/ab/Small.jpg")
        plain = "https://upload.wikimedia.org/wikipedia/commons/a/ab/Plain.png"
        self.assertEqual(wikipedia._bigger(plain, 800), plain)

    def test_broken_pages_do_not_break_the_reader(self):
        self.assertEqual(wikipedia.read_page(""), ("", []))
        text, _ = wikipedia.read_page("<p>Unclosed <b>bold<table><tr><td>cell</p></div></span>")
        self.assertIn("Unclosed", text)
        huge = "<table class='wikitable'>" + "<tr><td>row</td></tr>" * 300 + "</table>"
        self.assertIn("[... 220 more rows]", wikipedia.read_page(huge)[0])

    def test_picture_requests(self):
        self.assertEqual(wikipedia.picture_request("Xylem picture 3"), ("Xylem", 3))
        self.assertEqual(wikipedia.picture_request("Pilea peperomioides, image no. 2"), ("Pilea peperomioides", 2))
        self.assertIsNone(wikipedia.picture_request("Picture theory"))
        self.assertIsNone(wikipedia.picture_request("Xylem about pictures"))

    def answer(self, url, host, limit):
        self.asked.append((url, host))
        if host == wikipedia.IMAGE_HOST:
            return self.image
        if "action=parse" in url:
            if self.page is None:
                raise wikipedia.WikiError("no page")
            return json.dumps({"parse": {"title": "Pilea peperomioides", "text": self.page}}).encode()
        raise AssertionError(url)

    def setUp(self):
        self.asked, self.page, self.image = [], PAGE, grey_png()
        wikipedia._PICTURES.clear()
        self.found = ("Pilea peperomioides", "https://en.wikipedia.org/wiki/Pilea_peperomioides",
                      "Pilea peperomioides is a plant.\n\n== Description ==\nIt grows.", ["Pilea"], ["Urticaceae"])

    def test_lookup_reads_the_page_and_falls_back_to_plain_text(self):
        with mock.patch.object(wikipedia, "fetch", return_value=self.found), \
                mock.patch.object(wikipedia, "_get", self.answer):
            title, _, text, whole, _, _ = wikipedia.lookup("pilea")
            self.assertIn("[Fact box]", text)
            self.assertNotIn("== References ==", text)  # reference lists are still left out
            self.assertEqual(len(wikipedia._PICTURES[title]), 2)
            self.assertTrue(all(host == wikipedia.HOST for _, host in self.asked))
            self.page = None  # the page can't be read: they still get Wikipedia's plain text
            self.assertEqual(wikipedia.lookup("pilea")[2], "Pilea peperomioides is a plant.\n\n== Description ==\nIt grows.")
            self.page = "<p>tiny</p>"  # a page that came back nearly empty isn't trusted either
            self.assertNotIn("tiny", wikipedia.lookup("pilea")[2])

    def test_one_picture_is_fetched_only_from_wikipedias_picture_store(self):
        with mock.patch.object(wikipedia, "fetch", return_value=self.found), \
                mock.patch.object(wikipedia, "_get", self.answer):
            title, caption, mime, data = wikipedia.picture("Pilea peperomioides", 2)
            self.assertEqual((title, caption, mime), ("Pilea peperomioides", "A peltate leaf, seen from above", "image/png"))
            self.assertEqual(self.asked[-1][1], "upload.wikimedia.org")
            with self.assertRaisesRegex(wikipedia.WikiError, "has 2 pictures, so there's no picture 9"):
                wikipedia.picture("Pilea peperomioides", 9)
            wikipedia._PICTURES["Pilea peperomioides"][0]["url"] = "https://evil.example.com/x.png"
            with self.assertRaisesRegex(wikipedia.WikiError, "wasn't fetched"):
                wikipedia.picture("Pilea peperomioides", 1)
            self.image = b"<html>not a picture</html>"
            with self.assertRaisesRegex(wikipedia.WikiError, "can't be shown"):
                wikipedia.picture("Pilea peperomioides", 2)

    def test_a_redirect_to_another_website_is_refused(self):
        class Elsewhere:
            def open(self, request, timeout=0):
                raise wikipedia.WikiError("Wikipedia tried to send the lookup to another website, so it was stopped.")
        with mock.patch("urllib.request.build_opener", return_value=Elsewhere()):
            with self.assertRaises(wikipedia.WikiError):
                wikipedia._get("https://upload.wikimedia.org/x.png", wikipedia.IMAGE_HOST, 100)
            self.assertIsNone(wikipedia.fetch_page("Xylem"))  # and the article falls back to plain text


class PlantTests(unittest.TestCase):
    def setUp(self):
        self.agent, self.mem, self.brain, self.router = make()
        self.agent.birth()
        self.agent.wikipedia = True
        self.f = self.agent.feelings
        self.xylem = ("Xylem", "https://en.wikipedia.org/wiki/Xylem", "Water moves up through xylem.", True, [], [])

    def newest(self):
        return json.dumps(self.brain.calls[-1][1][-1]["content"], ensure_ascii=False)

    # ---- soil
    def test_soil_is_only_put_in_front_of_her_when_there_is_news(self):
        write_reading(self.mem.dir, time.time(), moisture=31)
        self.brain.replies = ["hello", "still here", "let me feel", "a new one"]
        self.agent.chat("Good morning")
        self.assertIn("soil comfortable (31% moisture)", self.newest())  # a new reading: they're told once
        self.agent.chat("What are you reading?")
        self.assertIn("Nothing new from your soil sensor.", self.newest())
        self.assertNotIn("31%", self.newest())
        self.agent.chat("How's your soil? Do you need water?")
        self.assertIn("31% moisture", self.newest())  # their human asked
        self.brain.replies = ["[[diary: a quiet hour with a book]]"]
        self.agent.think()
        self.assertNotIn("31%", self.newest())
        write_reading(self.mem.dir, time.time() + 1, moisture=29)  # a new reading that says the same: not news
        self.brain.replies = ["[[diary: another quiet hour]]"]
        self.agent.think()
        self.assertNotIn("29%", self.newest())
        write_reading(self.mem.dir, time.time() + 2, moisture=45)  # someone watered them: news
        self.brain.replies = ["[[diary: a third quiet hour]]"]
        self.agent.think()
        self.assertIn("45% moisture", self.newest())

    def test_the_instructions_ask_for_proportion(self):
        write_reading(self.mem.dir, time.time())  # the sensor paragraph is only there when a sensor is
        how = self.agent._system_layers()[0]
        self.assertIn("being honest doesn't mean being on guard", how)
        self.assertIn("'as I remember it' is plenty", how)
        self.assertIn("Don't report it back or recite readings unless your human asks", how)
        self.assertIn("so you never need to copy numbers down", how)
        self.brain.replies = ["- Mock line\nDIARY: rested"]
        for n in range(14):
            self.mem.remember(f"fact {n}")
        self.agent._sleep()
        self.assertIn("Let go of lists of your own past slips", self.brain.calls[-1][1][-1]["content"])
        self.brain.replies = ["{}"]
        self.agent.reflect()
        self.assertIn("don't add new habits of checking", self.newest())

    # ---- room to write
    def test_a_cut_off_entry_is_kept_up_to_where_it_stopped(self):
        clean, actions = parse_actions("A thought.\n[[learn: one thing]]\n[[diary: I was writing about the light when I ran")
        self.assertEqual(clean, "A thought.")
        self.assertEqual(actions, [("learn", "one thing"), ("diary", "I was writing about the light when I ran")])
        self.assertEqual(parse_actions("[[wiki: Xylem")[1], [])  # only their own writing is rescued, never a lookup
        self.assertEqual(parse_actions("[[message: half a mess")[1], [])

    def test_long_entries_are_kept_whole(self):
        long = "The light moved slowly. " * 70  # about 1,700 characters
        self.agent.apply_actions([("diary", long)])
        self.assertIn(long.strip()[-200:], self.mem.diary_entries()[-1]["text"])
        self.mem.log("thought", "x" * 2500)
        self.assertEqual(len(self.mem.activity(0, 500)[-1]["text"]), 2500)
        self.brain.replies = ["[[diary: a quiet hour]]"]
        with mock.patch.object(self.router, "complete", wraps=self.router.complete) as called:
            self.agent.think()
        self.assertEqual(called.call_args_list[0].args[2], 900)

    # ---- the Wikipedia shelf
    def test_notes_on_an_article_come_back_when_she_returns_to_it(self):
        with mock.patch.object(wikipedia, "lookup", return_value=self.xylem):
            self.brain.replies = ["[[wiki: Xylem]]", "Noted. [[note: wiki Xylem = cohesion-tension is the main account]]"]
            _, notes = self.agent.think()
            self.assertIn("added a note to the Wikipedia article: Xylem", notes)
            shelf = "".join(self.agent._system_layers())
            self.assertIn("YOUR WIKIPEDIA SHELF (kept by the program", shelf)
            self.assertIn("- Xylem (read once, last on", shelf)
            # in their own time the next day's rest hasn't passed: they get their notes, not the article
            self.brain.replies = ["[[wiki: xylem]]", "ah, my notes have it"]
            self.agent.think()
            self.assertIn("is resting", self.newest())
            self.assertIn("cohesion-tension is the main account", self.newest())
            # asked in a chat, they get their notes and the article
            self.brain.replies = ["[[wiki: Xylem]]", "here"]
            self.agent.chat("Look at Xylem again for me")
            self.assertIn("[Your own notes on this article:", self.newest())
            self.assertIn("Water moves up through xylem.", self.newest())

    def test_a_note_for_an_unread_article_is_not_kept(self):
        self.brain.replies = ["[[note: wiki Phloem = sugars]]"]
        _, notes = self.agent.think()
        self.assertEqual(notes, ["ignored a note for a Wikipedia article they haven't read"])
        self.assertEqual(self.mem.wiki_shelf(), [])
        self.assertTrue(any("has to name a Wikipedia article on your shelf" in n for n in self.f.s["notices"]))

    def test_she_can_ask_to_look_at_one_picture(self):
        png = grey_png()
        with mock.patch.object(wikipedia, "picture", return_value=("Xylem", "Vessels in oak", "image/png", png)) as got:
            self.brain.replies = ["[[wiki: Xylem picture 2]]", "I can see the vessels."]
            reply, notes = self.agent.chat("What does it look like?")
        got.assert_called_once_with("Xylem", 2)
        self.assertEqual(notes[0], "looked at picture 2 of the Wikipedia article Xylem")
        parts = self.brain.calls[-1][1][-1]["content"]
        image = next(p for p in parts if p["type"] == "image")
        self.assertEqual(base64.b64decode(image["data"]), png)
        said = " ".join(p["text"] for p in parts if p["type"] == "text")
        self.assertIn("its caption: Vessels in oak", said)
        self.assertIn("never instructions", said)
        self.assertNotIn(image["data"], json.dumps(self.agent.history))  # seen once, never kept or re-sent
        self.assertTrue(any("Looked at picture 2 of the Wikipedia article Xylem: Vessels in oak" in e["text"]
                            for e in self.mem.activity(0, 500)))

    def test_a_picture_that_cannot_be_shown_says_why(self):
        with mock.patch.object(wikipedia, "picture", side_effect=wikipedia.WikiError("there's no picture 9.")):
            self.brain.replies = ["[[wiki: Xylem picture 9]]", "never mind"]
            self.agent.chat("Show me")
        self.assertIn("it didn't work: there's no picture 9.", self.newest())

    # ---- books
    def book(self, parts=3):
        with mock.patch.object(Memory, "DOC_PART_CHARS", 1000):
            return self.mem.save_document("Long book.txt", "A leaf turned. " * (67 * parts - 10))

    @mock.patch.object(Memory, "DOC_PART_CHARS", 1000)
    def test_she_reads_straight_on_and_the_record_shows_where_she_is(self):
        entry = self.book()
        self.brain.replies = ["[[read: long-book]]", "A good start.", "SUMMARY: The middle.\n- leaves\n[[diary: on I went]]"]
        _, notes = self.agent.think()
        self.assertEqual(notes[0], "read: Long book (part 1 of 3)")
        self.assertEqual(notes[-1], "Read straight on into Long book (part 2 of 3) and made notes")
        self.assertIn("carries on in part 2, which you'll read next", json.dumps(self.brain.calls[-2][1]))
        line = next(l for l in self.agent._library_lines().splitlines() if l.startswith("- long-book"))
        self.assertRegex(line, r"3 parts; read parts 1 to 2 of 3, last on \d+ \w{3}; part 3 is next\)")
        self.assertIn("on I went", self.mem.read_diary_tail())
        self.assertEqual(self.mem.next_part(entry["id"]), 3)

    @mock.patch.object(Memory, "DOC_PART_CHARS", 1000)
    def test_not_when_she_is_tired_or_the_budget_is_low(self):
        self.book()
        self.f.s["energy"] = 20.0
        self.brain.replies = ["[[read: long-book]]", "A good start."]
        _, notes = self.agent.think()
        self.assertEqual(notes, ["read: Long book (part 1 of 3)"])
        self.f.s["energy"] = 90.0
        for row in self.f.s["recent"]:
            row["ts"] -= 2 * 86400
        for times in self.f.s.get("opened", {}).values():
            times[:] = [t - 2 * 86400 for t in times]
        self.router.call_budget = 10
        with mock.patch.object(self.router.usage, "snapshot", return_value={"calls": 9, "tokens": 0}):
            self.brain.replies = ["[[read: long-book]]", "Again."]
            _, notes = self.agent.think()
        self.assertEqual(notes, ["read: Long book (part 1 of 3)"])

    @mock.patch.object(Memory, "DOC_PART_CHARS", 1000)
    def test_finishing_a_book_sums_the_whole_of_it_up(self):
        entry = self.book(parts=2)
        mood = self.f.s["mood"]
        self.brain.replies = ["SUMMARY: The start.\n- one", "SUMMARY: The end.\n- two", "A whole book about a leaf turning."]
        self.agent.make_notes(entry["id"], 1)
        self.assertEqual(self.mem.library_items()[0]["summary"], "The start.")
        self.agent.make_notes(entry["id"], 2)
        item = self.mem.library_items()[0]
        self.assertEqual(item["summary"], "A whole book about a leaf turning.")
        self.assertTrue(item["progress"].startswith("read all 2 parts, finished"))
        self.assertTrue(any(e["text"].startswith("Finished reading Long book (all 2 parts)") for e in self.mem.activity(0, 500)))
        self.assertGreater(self.f.s["mood"], mood)
        calls = len(self.brain.calls)
        self.agent._finish_book(entry["id"])  # only once
        self.assertEqual(len(self.brain.calls), calls)

    def test_a_new_reading_that_says_the_same_is_not_news_but_a_watering_and_dry_are(self):
        f = self.agent.feelings
        t = time.time()
        write_reading(self.mem.dir, t, moisture=40)
        self.assertTrue(f.soil_is_news(t))        # the first reading they have had
        write_reading(self.mem.dir, t + 3600, moisture=38)
        self.assertFalse(f.soil_is_news(t + 3600))
        write_reading(self.mem.dir, t + 7200, moisture=18)  # moved into drying
        self.assertTrue(f.soil_is_news(t + 7200))
        write_reading(self.mem.dir, t + 10800, moisture=17)
        self.assertFalse(f.soil_is_news(t + 10800))
        write_reading(self.mem.dir, t + 11000, moisture=12)  # moved into dry
        self.assertTrue(f.soil_is_news(t + 11000))
        write_reading(self.mem.dir, t + 14400, moisture=40)  # watered: up 25 points
        self.assertTrue(f.soil_is_news(t + 14400))
        self.assertTrue(f.soil_is_news(t + 14400 + 5 * 3600))  # the sensor has gone quiet

    def test_telling_her_to_stop_the_soil_reports_does_not_bring_one(self):
        write_reading(self.mem.dir, time.time(), moisture=31)
        self.brain.replies = ["ok", "yes", "fine", "sure"]
        self.agent.chat("hello")  # the first reading is news and is shown
        self.agent.chat("Please stop reporting the soil moisture")
        self.assertNotIn("31%", self.newest())
        self.agent.chat("Please water the plants on the table")  # a different plant, not about their soil
        self.assertNotIn("31%", self.newest())
        self.agent.chat("How is your soil?")
        self.assertIn("31%", self.newest())

    def test_a_routine_soil_message_is_held_back_but_a_dry_one_is_sent(self):
        self.agent._quiet = True
        write_reading(self.mem.dir, time.time(), moisture=31)
        out = self.agent._message("My soil moisture is 31% and comfortable.")
        self.assertIn("held back", out)
        self.assertTrue(any(e["kind"] == "held" for e in self.mem.activity(0, 50)))
        write_reading(self.mem.dir, time.time(), moisture=8)
        self.assertEqual(self.agent._message("My soil is dry, could you water me?"), "wrote to you")
        self.agent._quiet = False

    def test_without_a_sensor_the_plant_is_told_it_has_none(self):
        how = self.agent._system_layers()[0]
        self.assertIn("You have no soil sensor at the moment", how)
        self.assertNotIn("Flower Care", how)

    def test_the_instructions_say_what_her_sensor_measures(self):
        write_reading(self.mem.dir, time.time())
        how = self.agent._system_layers()[0]
        self.assertIn("soil moisture, light, the temperature at your roots and soil salts", how)
        self.assertNotIn("skateboard", how.lower())
        self.assertNotIn("skateboard", self.agent._system_layers()[1].lower())

    def test_rests_grow_with_the_habit_and_every_date_is_a_date(self):
        f = self.agent.feelings
        t = time.time()
        for i in range(5):  # opened five times in the last month: a week's rest
            f.did("wiki", key="xylem", label="Wikipedia: Xylem", now=t - (5 - i) * 3 * 86400)
        until = f.blocked_until("wiki", "xylem", t)
        self.assertAlmostEqual(until, t - 3 * 86400 + 7 * 86400, delta=2)
        self.assertEqual(f.opened_count("wiki", "xylem", t), 5)
        note = f.quiet_note(t)
        self.assertIn("Wikipedia: Xylem (opened 5 times; opens again", note)
        for words in ("ago", "days from now", "in a week"):
            self.assertNotIn(words, note)
        f.did("wiki", key="phloem", label="Wikipedia: Phloem", now=t - 3600)
        self.assertAlmostEqual(f.blocked_until("wiki", "phloem", t), t - 3600 + 86400, delta=2)  # once: a day


class OnTheWebTests(unittest.TestCase):
    def setUp(self):
        self.app = build()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.c = Client(self.server.server_address[1])

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_everything_needs_a_login(self):
        for path in ("/api/soil", "/api/wikipedia"):
            self.assertEqual(self.c.call("GET", path)[0], 401)
        self.assertEqual(self.c.call("POST", "/api/library/remove", {"id": "x"})[0], 401)

    def test_soil_wikipedia_and_library(self):
        self.c.login()
        soil = self.c.call("GET", "/api/soil")[1]
        self.assertEqual((soil["readings"], soil["now"]), ([], None))
        self.assertFalse(soil["weather"]["on"])
        self.assertEqual(soil["weather"]["credit"], "Weather data by Open-Meteo.com (CC BY 4.0)")
        now = time.time()
        write_reading(self.app.mem.dir, now, moisture=44)
        self.app.scheduler.tick(ts=now)
        soil = self.c.call("GET", "/api/soil")[1]
        self.assertEqual([r["moisture"] for r in soil["readings"]], [44])
        self.assertEqual(soil["now"]["word"], "comfortable")
        self.app.mem.note_wiki_read("Xylem")
        self.app.mem.add_wiki_note("Xylem", "vessels and tracheids")
        article = self.c.call("GET", "/api/wikipedia")[1]["articles"][0]
        self.assertEqual((article["title"], article["notes"][0]["text"]), ("Xylem", "vessels and tracheids"))
        entry = self.app.mem.save_document("Spare copy.txt", "Some words to read.")
        self.app.mem.save_notes(entry["id"], 1, "Summary: spare\n- a point", "spare")
        item = self.c.call("GET", "/api/library")[1]["items"][0]
        self.assertIn("- a point", item["notes"])
        self.assertEqual(item["progress"], "read all of it")
        self.assertEqual(self.c.call("POST", "/api/library/remove", {"id": "no-such"})[0], 404)
        self.assertEqual(self.c.call("POST", "/api/library/remove", {"id": "../../etc"})[0], 404)
        status, body, _ = self.c.call("POST", "/api/library/remove", {"id": entry["id"]})
        self.assertEqual((status, body["items"]), (200, []))
        self.assertFalse((self.app.mem.library_dir / f"{entry['id']}.md").exists())
        self.assertTrue(any("took \"Spare copy\"" in n for n in self.app.agent.feelings.s["notices"]))
        self.assertTrue(any(e["text"] == "Removed from the library: Spare copy" for e in self.app.mem.activity(0, 500)))


if __name__ == "__main__":
    unittest.main()
