"""The writing desk and the blog: pace, drawings, checks, review actions, the site, and publishing to a fake GitHub.

No test touches the internet: GitHub is a fake opener, and everywhere except publish, update and unpublish the
network is made to fail."""
import base64
import io
import json
import os
import re
import struct
import sys
import tempfile
import threading
import unittest
import urllib.request
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from plantagent import blog, blogsite  # noqa: E402
from plantagent.agent import PlantAgent, parse_actions  # noqa: E402
from plantagent.blog import Desk, DeskError  # noqa: E402
from plantagent.blogsite import PublishError  # noqa: E402
from plantagent.brains import BrainRouter, MockBrain, Usage  # noqa: E402
from plantagent.memory import Memory, now_stamp  # noqa: E402

TOKEN = "github_pat_TESTTOKEN_never_shown_1234567890"


def png(w=4, h=3, extra=()):
    """A small, valid PNG, with optional extra chunks (like tEXt) to strip."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x80\x90\xa0" * w for _ in range(h))
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    for kind, data in extra:
        out += chunk(kind, data)
    return out + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def make(replies=None):
    tmp = Path(tempfile.mkdtemp())
    mem = Memory(tmp)
    brain = MockBrain(replies)
    router = BrainRouter(brain, None, Usage(tmp / "usage.json"), 0, 0)
    agent = PlantAgent(router, mem)
    agent.window.extras = None
    agent.birth()
    return agent, mem, brain


def add_drawing(agent, art_id, title="A leaf", kind="drawing", data=None):
    """A finished drawing in their sketchbook, as the studio would leave it."""
    studio = agent.studio
    folder = studio.book / art_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "final.png").write_bytes(data or png(extra=[(b"tEXt", b"Comment\x00secret words")]))
    (folder / "thumb.png").write_bytes(png())
    item = {"id": art_id, "kind": kind, "title": title, "subject": title, "created": now_stamp(),
            "statement": "A quick study.", "reflection": "It went well."}
    studio._save(studio.index_path, studio.items() + [item])
    return item


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class FakeGitHub:
    """Just enough of the Git Data API: refs, commits, trees, blobs. Records every request."""

    def __init__(self, fail_code=None):
        self.files = {"README.md": b"# plant-blog\n"}
        self.head = "c0"
        self.commits = {"c0": {"tree": "t0", "message": "Initial"}}
        self.trees = {"t0": dict(self.files)}
        self.blobs = {}
        self.requests = []
        self.fail_code = fail_code
        self.n = 0

    def _id(self, p):
        self.n += 1
        return f"{p}{self.n}"

    def open(self, req, timeout=None):
        url = req.full_url
        self.requests.append((req.get_method(), url, dict(req.header_items())))
        assert url.startswith("https://api.github.com/"), url
        if self.fail_code:
            raise urllib.error.HTTPError(url, self.fail_code, "no", {}, None)
        path = url[len("https://api.github.com"):]
        body = json.loads(req.data.decode()) if req.data else None
        m = req.get_method()
        if m == "GET" and path.endswith("/git/ref/heads/main"):
            out = {"object": {"sha": self.head}}
        elif m == "GET" and "/git/commits/" in path:
            out = {"tree": {"sha": self.commits[path.rsplit("/", 1)[1]]["tree"]}}
        elif m == "GET" and "/git/trees/" in path:
            tree = self.trees[path.split("/git/trees/")[1].split("?")[0]]
            out = {"tree": [{"path": p, "type": "blob", "sha": blogsite.git_sha(d)} for p, d in tree.items()]}
        elif m == "POST" and path.endswith("/git/blobs"):
            sha = self._id("b")
            self.blobs[sha] = base64.b64decode(body["content"])
            out = {"sha": sha}
        elif m == "POST" and path.endswith("/git/trees"):
            tree = dict(self.trees[body["base_tree"]])
            for e in body["tree"]:
                if e["sha"] is None:
                    tree.pop(e["path"], None)
                else:
                    tree[e["path"]] = self.blobs[e["sha"]]
            sha = self._id("t")
            self.trees[sha] = tree
            out = {"sha": sha}
        elif m == "POST" and path.endswith("/git/commits"):
            sha = self._id("c")
            self.commits[sha] = {"tree": body["tree"], "message": body["message"], "parents": body["parents"]}
            out = {"sha": sha}
        elif m == "PATCH" and path.endswith("/git/refs/heads/main"):
            self.head = body["sha"]
            self.files = self.trees[self.commits[self.head]["tree"]]
            out = {"object": {"sha": self.head}}
        else:
            raise AssertionError(f"unexpected {m} {path}")
        return FakeResponse(json.dumps(out).encode())

    def messages(self):
        out, sha = [], self.head
        while sha != "c0":
            out.append(self.commits[sha]["message"])
            sha = self.commits[sha]["parents"][0]
        return out[::-1]


def no_network(*a, **k):
    raise AssertionError("the blog tried to use the network")


class DeskTestBase(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"BLOG": "on", "BLOG_MIN_DAYS": "3", "BLOG_PRIVATE_WORDS": "",
                                                "BLOG_GITHUB_REPO": "", "BLOG_GITHUB_TOKEN": "", "BLOG_SITE_URL": ""})
        self.env.start()
        self.addCleanup(self.env.stop)
        # Nothing on the desk may reach the internet unless a test hands it a fake GitHub.
        for target in ("urllib.request.urlopen", "urllib.request.OpenerDirector.open"):
            p = mock.patch(target, side_effect=no_network)
            p.start()
            self.addCleanup(p.stop)
        self.agent, self.mem, self.brain = make()
        self.desk = self.agent.desk

    def ready_post(self, subject="the Monstera leaf"):
        """A first draft, written, waiting for their human."""
        self.desk.request(subject)
        self.desk.step()
        return next(p for p in self.desk.posts() if p["subject"] == subject)


class PaceTests(DeskTestBase):
    def test_blog_tag_is_an_action(self):
        _, actions = parse_actions("A thought.\n[[blog: what drawing taught me]]")
        self.assertEqual(actions, [("blog", "what drawing taught me")])

    def test_first_post_goes_on_her_desk_and_is_written_in_the_background(self):
        self.agent.apply_actions([("blog", "what drawing taught me")])
        posts = self.desk.posts()
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["status"], "desk")
        self.assertTrue(self.desk.due())
        self.assertIn("wrote", self.desk.step())
        post = self.desk.get(posts[0]["id"])
        self.assertEqual(post["status"], "waiting")
        self.assertEqual(post["title"], "What the leaf taught me")
        self.assertEqual(post["sources"], ["A mock book from my library"])
        self.assertEqual([v["who"] for v in post["versions"]], ["plant"])
        self.assertTrue((self.desk.dir / post["id"] / "post.md").read_text().startswith("I have drawn"))
        self.assertTrue((self.desk.dir / post["id"] / "versions" / "001.json").exists())
        self.assertFalse(self.desk.due())

    def test_writing_call_gets_her_guide_and_main_brain_only(self):
        self.desk.request("leaves")
        with mock.patch.object(self.agent.router, "complete", wraps=self.agent.router.complete) as call:
            self.desk.step()
        args, kwargs = call.call_args
        self.assertIn("Your writing desk", args[0])
        self.assertIs(kwargs.get("use_fallback"), False)
        self.assertEqual(args[2], blog.WRITE_TOKENS)

    def test_only_one_in_progress_and_idea_kept(self):
        self.desk.request("first subject")
        said = self.desk.request("second subject about ferns")
        self.assertIn("idea", said)
        self.assertEqual(len(self.desk.posts()), 1)
        self.assertEqual([i["text"] for i in self.desk.ideas()], ["second subject about ferns"])
        self.assertIn("already have a post", self.agent.feelings.s["notices"][-1])

    def test_minimum_days_and_real_date(self):
        post = self.ready_post()
        self.desk.approve(post["id"])  # no longer in progress
        said = self.desk.request("ferns and spores")
        self.assertIn("until", said)
        notice = self.agent.feelings.s["notices"][-1]
        start = datetime.strptime(post["created"], "%Y-%m-%d %H:%M") + timedelta(days=3)
        self.assertIn(f"{start:%a} {start.day} {start:%b}", notice)
        self.assertNotIn("days ago", notice)
        self.assertEqual(self.desk.ideas()[-1]["text"], "ferns and spores")
        # three days later it's fine
        meta = self.desk.get(post["id"])
        meta["created"] = (datetime.now() - timedelta(days=4)).strftime("%Y-%m-%d %H:%M")
        self.desk._save(meta)
        self.assertIn("started", self.desk.request("ferns and spores"))
        self.assertEqual(self.desk.ideas(), [])  # written about now, so it leaves the ideas list

    def test_revisions_dont_count_towards_the_pace(self):
        post = self.ready_post()
        said = self.desk.request(f"revise {post['id']} = make the ending shorter")
        self.assertIn("revising", said)
        self.assertEqual(self.desk.get(post["id"])["status"], "desk")
        self.desk.step()
        post = self.desk.get(post["id"])
        self.assertEqual(post["status"], "waiting")
        self.assertEqual([v["who"] for v in post["versions"]], ["plant", "plant"])

    def test_idea_tag(self):
        self.assertIn("kept", self.desk.request("idea: leaves I've never seen"))
        self.assertIn("already", self.desk.request("idea: leaves I've never seen"))
        self.assertEqual(len(self.desk.ideas()), 1)

    def test_off_switch(self):
        with mock.patch.dict(os.environ, {"BLOG": "off"}):
            self.assertIn("off", self.desk.request("anything"))
            self.assertEqual(self.agent._writing_desk(), [])
            self.assertNotIn("[[blog:", self.agent._system_layers()[0])
        self.assertIn("[[blog:", self.agent._system_layers()[0])

    def test_failed_writing_stops_after_three_tries_and_keeps_the_idea(self):
        self.desk.request("a subject that won't come")
        with mock.patch.object(self.agent.router, "complete", side_effect=ValueError("no")):
            for _ in range(3):
                with self.assertRaises(ValueError):
                    self.desk.step()
        self.assertEqual(self.desk.posts(), [])
        self.assertEqual(self.desk.ideas()[-1]["text"], "a subject that won't come")


class DrawingTests(DeskTestBase):
    def test_markers_checked(self):
        add_drawing(self.agent, "leaf-one")
        add_drawing(self.agent, "sprig", kind="workshop")
        for n in range(6):
            add_drawing(self.agent, f"extra-{n}")
        body = ("Words.\n\n[drawing: leaf-one | My first leaf]\n\n[drawing: aic-123 | Someone else's painting]\n\n"
                "[drawing: soil-chart]\n\n[drawing: sprig]\n\n"
                + "\n\n".join(f"[drawing: extra-{n} | x]" for n in range(6)))
        fixed, dropped = self.desk.fix_drawings(body)
        ids = [b["id"] for b in blogsite.parse_body(fixed) if b["type"] == "drawing"]
        self.assertEqual(ids, ["leaf-one", "sprig", "extra-0", "extra-1", "extra-2", "extra-3"])
        self.assertEqual(len(ids), blog.MAX_DRAWINGS)
        self.assertTrue(any("aic-123" in d for d in dropped))  # other people's artworks can't go in
        self.assertTrue(any("soil-chart" in d for d in dropped))
        self.assertTrue(any("room for 6" in d for d in dropped))

    def test_caption_capped(self):
        add_drawing(self.agent, "leaf-one")
        fixed, _ = self.desk.fix_drawings("[drawing: leaf-one | " + "a" * 400 + "]")
        self.assertEqual(len(blogsite.parse_body(fixed)[0]["caption"]), blog.CAPTION_CHARS)

    def test_unknown_drawing_in_her_draft_is_dropped_and_she_is_told(self):
        add_drawing(self.agent, "leaf-one")
        reply = ("TITLE: Leaves\nPOST:\nA paragraph.\n\n[drawing: leaf-one | Mine]\n\n[drawing: nope-9]\n"
                 "SOURCES:\n- none\n")
        self.brain.replies = [reply]
        self.desk.request("leaves | drawings: leaf-one, nope-9")
        self.desk.step()
        post = self.desk.posts()[0]
        self.assertNotIn("nope-9", self.desk.body(post["id"]))
        self.assertTrue(any("nope-9" in n for n in self.agent.feelings.s["notices"]))

    def test_named_drawings_are_shown_to_her(self):
        add_drawing(self.agent, "leaf-one")
        self.desk.request("leaves | drawings: leaf-one")
        with mock.patch.object(self.agent.router, "complete", wraps=self.agent.router.complete) as call:
            self.desk.step()
        content = call.call_args[0][1][0]["content"]
        self.assertEqual(sum(1 for p in content if p.get("type") == "image"), 1)
        self.assertIn("leaf-one", content[0]["text"])

    def test_human_adds_removes_and_reorders(self):
        add_drawing(self.agent, "leaf-one")
        add_drawing(self.agent, "leaf-two")
        post = self.ready_post()
        self.desk.change_drawings(post["id"], "add", "leaf-one")
        self.desk.change_drawings(post["id"], "add", "leaf-two")
        ids = lambda: [b["id"] for b in blogsite.parse_body(self.desk.body(post["id"])) if b["type"] == "drawing"]
        self.assertEqual(ids(), ["leaf-one", "leaf-two"])
        self.desk.change_drawings(post["id"], "up", n=1)
        self.assertEqual(ids(), ["leaf-two", "leaf-one"])
        self.desk.change_drawings(post["id"], "remove", n=0)
        self.assertEqual(ids(), ["leaf-one"])
        with self.assertRaises(DeskError):
            self.desk.change_drawings(post["id"], "add", "aic-5")
        self.assertIn("caption", " ".join(self.agent.feelings.s["notices"]))
        self.assertEqual(self.desk.get(post["id"])["versions"][-1]["who"], "human")


class PngTests(unittest.TestCase):
    def test_strip_keeps_only_picture_chunks(self):
        data = png(extra=[(b"tEXt", b"Author\x00their human"), (b"iTXt", b"x" * 10), (b"tIME", b"\x07\xea\x0c\x13\x00\x00\x00"),
                          (b"tRNS", b"\x00\x01\x00\x02\x00\x03")])
        clean = blogsite.strip_png(data)
        self.assertNotIn(b"their human", clean)
        self.assertNotIn(b"tEXt", clean)
        self.assertNotIn(b"tIME", clean)
        self.assertIn(b"tRNS", clean)
        kinds, at = [], 8
        while at < len(clean):
            length = struct.unpack(">I", clean[at:at + 4])[0]
            kinds.append(clean[at + 4:at + 8])
            at += 12 + length
        self.assertEqual(kinds, [b"IHDR", b"tRNS", b"IDAT", b"IEND"])

    def test_bad_png_refused(self):
        with self.assertRaises(ValueError):
            blogsite.strip_png(b"not a png")
        damaged = bytearray(png())
        damaged[20] ^= 0xFF
        with self.assertRaises(ValueError):
            blogsite.strip_png(bytes(damaged))


class CheckTests(DeskTestBase):
    def test_private_words_whole_words_any_case(self):
        with mock.patch.dict(os.environ, {"BLOG_PRIVATE_WORDS": "Ebz, Boo"}):
            found = self.desk.checks("A title", "Today ebz came by.\n\nA booklet and a bamboo.\n\nBOO!")
        kinds = [(c["kind"], c["para"]) for c in found]
        self.assertIn(("Private word", 0), kinds)
        self.assertIn(("Private word", 2), kinds)
        self.assertNotIn(("Private word", 1), kinds)  # 'booklet' and 'bamboo' aren't 'Boo'

    def test_long_quotes(self):
        long = '"' + " ".join(["word"] * 26) + '"'
        short = '"' + " ".join(["word"] * 10) + '"'
        found = self.desk.checks("T", f"Short {short}.\n\nLong {long}.")
        self.assertEqual([(c["kind"], c["para"]) for c in found], [("Long quote", 1)])

    def test_copied_words_from_her_library(self):
        book = ("It is a truth universally acknowledged, that a single man in possession of a good fortune, must be "
                "in want of a wife. " * 3)
        self.mem.save_document("Pride and Prejudice", book)
        found = self.desk.checks("T", "My own words.\n\nThey say a single man in possession of a good fortune must "
                                      "be in want of a wife, which I doubt.")
        self.assertIn(("Copied words", 1), [(c["kind"], c["para"]) for c in found])

    def test_senses(self):
        found = self.desk.checks("T", "I smelled the soil.\n\nI read about rain.\n\nI saw the rain outside.")
        self.assertEqual([c["para"] for c in found if c["kind"] == "Senses"], [0, 2])

    def test_checks_never_block(self):
        with mock.patch.dict(os.environ, {"BLOG_PRIVATE_WORDS": "Ebz"}):
            self.brain.replies = ["TITLE: Hello\nPOST:\nEbz was here and I smelled the soil.\nSOURCES:\n- none"]
            self.desk.request("a day")
            self.desk.step()
        post = self.desk.posts()[0]
        self.assertEqual(post["status"], "waiting")
        self.assertEqual({c["kind"] for c in post["checks"]}, {"Private word", "Senses"})


class ReviewTests(DeskTestBase):
    def test_notes_anchor_and_ask_for_changes(self):
        post = self.ready_post()
        pid = post["id"]
        a = self.desk.add_note(pid, 1, "Is this the right word?")
        self.desk.add_note(pid, None, "Lovely overall.")
        with self.assertRaises(DeskError):
            self.desk.add_note(pid, 99, "No such paragraph")
        with self.assertRaises(DeskError):
            self.desk.add_note(pid, True, "Not a number")
        self.desk.edit_note(pid, a["id"], "Is this the best word?")
        self.assertEqual(self.desk.notes(pid)[0]["text"], "Is this the best word?")
        self.desk.ask_changes(pid)
        meta = self.desk.get(pid)
        self.assertEqual(meta["status"], "changes")
        self.assertTrue(all(n["sent"] for n in self.desk.notes(pid)))
        with self.assertRaises(DeskError):
            self.desk.delete_note(pid, a["id"])  # sent notes can't be changed
        with mock.patch.object(self.agent.router, "complete", wraps=self.agent.router.complete) as call:
            self.desk.step()
        prompt = call.call_args[0][1][0]["content"][0]["text"]
        self.assertIn("On paragraph 2: Is this the best word?", prompt)
        self.assertIn("On the whole post: Lovely overall.", prompt)
        self.assertIn("suggestions to think about, not orders", prompt)
        self.assertIn("[2] On the fourth try", prompt)
        meta = self.desk.get(pid)
        self.assertEqual(meta["status"], "waiting")
        self.assertEqual(meta["versions"][-1]["who"], "plant_notes")
        self.assertIn("stopping early", meta["note_back"])
        self.assertEqual(self.desk.notes(pid), [])

    def test_ask_needs_a_note(self):
        post = self.ready_post()
        with self.assertRaises(DeskError):
            self.desk.ask_changes(post["id"])

    def test_edit_by_human_makes_a_version_and_tells_her(self):
        post = self.ready_post()
        pid = post["id"]
        text = self.desk.detail(pid)["text"].replace("too narrow", "too thin")
        self.desk.edit(pid, text)
        meta = self.desk.get(pid)
        self.assertEqual(meta["versions"][-1]["who"], "human")
        v = self.desk.version(pid, 2)
        self.assertIn("too narrow", v["before"])
        self.assertIn("too thin", v["after"])
        notice = self.agent.feelings.s["notices"][-1]
        self.assertIn("edited your post", notice)
        self.assertIn("too thin", notice)
        with self.assertRaises(DeskError):
            self.desk.edit(pid, text)  # nothing changed

    def test_every_action_changes_state(self):
        post = self.ready_post()
        pid = post["id"]
        st = lambda: self.desk.get(pid)["status"]
        with self.assertRaises(DeskError):
            self.desk.unapprove(pid)
        self.desk.approve(pid)
        self.assertEqual(st(), "ready")
        with self.assertRaises(DeskError):
            self.desk.approve(pid)
        self.desk.unapprove(pid)
        self.assertEqual(st(), "waiting")
        self.desk.set_aside(pid)
        self.assertEqual(st(), "aside")
        self.assertIn("set aside", self.agent.feelings.s["notices"][-1])
        self.desk.bring_back(pid)
        self.assertEqual(st(), "waiting")
        self.desk.remove(pid)
        self.assertIsNone(self.desk.get(pid))
        self.assertEqual(self.desk.posts(), [])

    def test_publish_needs_approval(self):
        post = self.ready_post()
        gh = FakeGitHub()
        with self.assertRaises(DeskError):
            self.desk.publish(post["id"], github=blogsite.GitHub("me/plant-blog", TOKEN, gh))
        self.assertEqual(gh.requests, [])

    def test_publish_needs_github_details(self):
        post = self.ready_post()
        self.desk.approve(post["id"])
        with self.assertRaises(DeskError) as e:
            self.desk.publish(post["id"])
        self.assertIn("Settings", str(e.exception))

    def test_her_feelings_dont_depend_on_decisions(self):
        add_drawing(self.agent, "leaf-one")
        post = self.ready_post()
        pid = post["id"]
        feel = self.agent.feelings
        before = (feel.s["mood"], feel.s["energy"], feel.s["curiosity"])
        self.desk.add_note(pid, 0, "A note")
        self.desk.approve(pid)
        gh = FakeGitHub()
        hub = blogsite.GitHub("me/plant-blog", TOKEN, gh)
        self.desk.publish(pid, github=hub)
        self.desk.unpublish(pid, github=hub)
        self.desk.set_aside(pid)
        self.desk.bring_back(pid)
        self.assertEqual((feel.s["mood"], feel.s["energy"], feel.s["curiosity"]), before)

    def test_finishing_a_draft_lifts_her_like_a_drawing(self):
        feel = self.agent.feelings
        feel.s["mood"] = 40
        self.ready_post()
        self.assertGreater(feel.s["mood"], 40)


class SiteTests(unittest.TestCase):
    def test_model_text_escaped(self):
        post = {"slug": "x", "title": "<script>alert(1)</script>", "published": "2026-12-19 10:00",
                "body": "<script>bad()</script> & <b>bold</b>\n\n[drawing: leaf | <img onerror=x>]",
                "sources": ["<i>book</i>"], "titles": {"leaf": "Leaf"}}
        files = blogsite.site_files([post], lambda i: png())
        page = files["posts/x/index.html"].decode()
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertNotIn("<b>bold", page)
        self.assertNotIn("<img onerror", page)
        self.assertNotIn("<i>book", page)
        self.assertIn('alt="&lt;img onerror=x&gt;"', page)
        self.assertNotIn("<script>", files["index.html"].decode())
        self.assertNotIn("<script>", files["feed.xml"].decode())

    def test_markdown_strict(self):
        blocks = blogsite.parse_body("## A heading\n\n- one\n- *two*\n\n> a short quote\n\n"
                                     "[safe](https://example.org) and [bad](javascript:alert(1)) and "
                                     "[data](data:text/html,x) and **bold**")
        html = blogsite.body_html(blocks, {}, {})
        self.assertIn("<h2>A heading</h2>", html)
        self.assertIn("<ul><li>one</li><li><em>two</em></li></ul>", html)
        self.assertIn("<blockquote><p>a short quote</p></blockquote>", html)
        self.assertIn('<a href="https://example.org" rel="nofollow noopener">safe</a>', html)
        self.assertNotIn('href="javascript', html)
        self.assertNotIn('href="data', html)
        self.assertIn("[bad](javascript:alert(1))", html)
        self.assertIn("<strong>bold</strong>", html)

    def test_site_build_and_feed(self):
        posts = [{"slug": "second", "title": "Second", "published": "2026-12-19 10:00", "body": "Newer words.",
                  "sources": []},
                 {"slug": "first", "title": "First", "published": "2026-12-10 09:00",
                  "body": "Older words.\n\n[drawing: leaf | A leaf]\n\n[drawing: gone]", "sources": ["A book"],
                  "titles": {"leaf": "Leaf"}}]
        files = blogsite.site_files(posts, lambda i: png() if i == "leaf" else None, site_url="https://blog.example")
        for path in ("index.html", "posts/first/index.html", "posts/second/index.html", "about/index.html",
                     "feed.xml", "style.css", "vercel.json", "images/first-1.png"):
            self.assertIn(path, files)
        self.assertEqual(json.loads(files["vercel.json"]), {"cleanUrls": True})
        self.assertNotIn("images/first-2.png", files)  # a drawing that's gone is left out
        index = files["index.html"].decode()
        self.assertLess(index.index("Second"), index.index("First"))
        page = files["posts/first/index.html"].decode()
        self.assertIn(blogsite.FOOTER.format(name="PlantBot", variety="houseplant"), page)
        self.assertIn("Where this came from", page)
        self.assertNotIn("<script", page.lower())
        self.assertIn("reads every post before it's published", files["about/index.html"].decode())
        feed = files["feed.xml"].decode()
        self.assertIn('xmlns="http://www.w3.org/2005/Atom"', feed)
        self.assertIn("https://blog.example/posts/first/", feed)
        self.assertEqual(feed.count("<entry>"), 2)

    def test_site_under_a_folder(self):
        """With a base path, every link starts with it, the files stay at the top, and vercel.json maps the folder
        back to them, so the blog works inside a bigger site and on its own address."""
        posts = [{"slug": "first", "title": "First", "published": "2026-12-10 09:00",
                  "body": "Words.\n\n[drawing: leaf | A leaf]", "sources": [], "titles": {"leaf": "Leaf"}}]
        files = blogsite.site_files(posts, lambda i: png(), base_path="/penny")
        for path in ("index.html", "posts/first/index.html", "about/index.html", "feed.xml", "images/first-1.png"):
            self.assertIn(path, files)
        self.assertFalse(any(path.startswith("penny/") for path in files))
        for path in ("index.html", "posts/first/index.html", "about/index.html"):
            html = files[path].decode()
            links = re.findall(r'(?:href|src)="([^"]+)"', html)
            self.assertTrue(links)
            for link in links:
                self.assertTrue(link == "/penny" or link.startswith("/penny/"), (path, link))
                self.assertFalse(link.endswith("/"), (path, link))  # Vercel can't rewrite /penny/x/ to x/index.html
        self.assertIn('src="/penny/images/first-1.png"', files["posts/first/index.html"].decode())
        self.assertIn('href="/penny/posts/first"', files["index.html"].decode())
        self.assertIn('href="/penny"', files["index.html"].decode())
        self.assertEqual(json.loads(files["vercel.json"]), {"cleanUrls": True, "trailingSlash": False, "rewrites": [
            {"source": "/penny", "destination": "/"}, {"source": "/penny/:path*", "destination": "/:path*"}]})
        feed = files["feed.xml"].decode()
        self.assertIn("/penny/posts/first<", feed.replace('"', "<"))
        with_url = blogsite.site_files(posts, lambda i: png(), site_url="https://plantbot.example/penny",
                                       base_path="/penny")["feed.xml"].decode()
        self.assertIn('href="https://plantbot.example/penny/posts/first"', with_url)
        self.assertIn("https://plantbot.example/penny/images/first-1.png", with_url)
        self.assertNotIn("/penny/penny/", with_url)

    def test_a_bad_base_path_is_ignored(self):
        posts = [{"slug": "a", "title": "A", "published": "2026-12-19 10:00", "body": "x"}]
        for bad in ("penny", "/Penny", "/a/b", "//evil.example", "/x\"y", "/" + "a" * 41):
            files = blogsite.site_files(posts, lambda i: None, base_path=bad)
            self.assertEqual(json.loads(files["vercel.json"]), {"cleanUrls": True}, bad)
            self.assertIn('href="/about/"', files["index.html"].decode(), bad)
        with mock.patch.dict(os.environ, {"BLOG_BASE_PATH": "/penny/"}):
            self.assertEqual(blog.base_path(), "/penny")
        with mock.patch.dict(os.environ, {"BLOG_BASE_PATH": "https://evil.example"}):
            self.assertEqual(blog.base_path(), "")

    def test_the_blog_folder_setting_is_checked(self):
        from plantagent import settings
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ".env"
            path.write_text("")
            for good in ("/penny", ""):
                settings.write({"BLOG_BASE_PATH": good}, path)
            for bad in ("penny", "/Penny", "/a/b", "//evil.example"):
                with self.assertRaises(settings.SettingsError):
                    settings.write({"BLOG_BASE_PATH": bad}, path)

    def test_no_tracking_or_scripts(self):
        files = blogsite.site_files([{"slug": "a", "title": "A", "published": "2026-12-19 10:00", "body": "x"}],
                                    lambda i: None)
        for path, data in files.items():
            if path.endswith(".html"):
                text = data.decode().lower()
                self.assertNotIn("<script", text)
                self.assertNotIn("analytics", text)
                self.assertNotIn("cookie", text)


class PublishTests(DeskTestBase):
    def setUp(self):
        super().setUp()
        add_drawing(self.agent, "leaf-one", title="Leaf one")
        self.gh = FakeGitHub()
        self.hub = blogsite.GitHub("me/plant-blog", TOKEN, self.gh)

    def approved(self, subject="the Monstera leaf"):
        post = self.ready_post(subject)
        self.desk.change_drawings(post["id"], "add", "leaf-one")
        self.desk.approve(post["id"])
        return post["id"]

    def test_publish_update_unpublish(self):
        pid = self.approved()
        self.assertEqual(self.desk.publish(pid, github=self.hub), "Publish")
        meta = self.desk.get(pid)
        self.assertEqual(meta["status"], "published")
        slug = meta["live"]["slug"]
        self.assertEqual(slug, "what-the-leaf-taught-me")
        self.assertIn(f"posts/{slug}/index.html", self.gh.files)
        self.assertIn(f"images/{slug}-1.png", self.gh.files)
        self.assertNotIn(b"secret words", self.gh.files[f"images/{slug}-1.png"])  # metadata stripped
        self.assertIn("README.md", self.gh.files)  # files that aren't the site's are left alone
        # Update: their human edits the live post, then updates it
        with self.assertRaises(DeskError):
            self.desk.publish(pid, github=self.hub)  # nothing edited yet
        text = self.desk.detail(pid)["text"].replace("too narrow", "too thin")
        self.desk.edit(pid, text)
        self.assertTrue(self.desk.get(pid)["edited_live"])
        self.assertEqual(self.desk.publish(pid, github=self.hub), "Update")
        self.assertIn(b"too thin", self.gh.files[f"posts/{slug}/index.html"])
        self.desk.unpublish(pid, github=self.hub)
        self.assertNotIn(f"posts/{slug}/index.html", self.gh.files)
        self.assertNotIn(f"images/{slug}-1.png", self.gh.files)
        self.assertEqual(self.desk.get(pid)["status"], "ready")
        self.assertEqual(self.gh.messages(), ["Publish: What the leaf taught me", "Update: What the leaf taught me",
                                              "Unpublish: What the leaf taught me"])

    def test_other_posts_keep_their_published_version(self):
        pid = self.approved()
        self.desk.publish(pid, github=self.hub)
        # they revise the live post; the site keeps the published version until their human updates it
        self.desk.request(f"revise {pid} = shorter")
        self.brain.replies = ["TITLE: What the leaf taught me\nPOST:\nA new unpublished draft.\nSOURCES:\n- none"]
        self.desk.step()
        self.assertEqual(self.desk.get(pid)["status"], "waiting")
        self.assertTrue(self.desk.get(pid)["live"])  # still on the blog, as it was published
        self.desk.approve(pid)  # approved again, but not yet updated on the blog
        meta = self.desk.get(pid)
        meta["created"] = "2026-01-01 10:00"
        self.desk._save(meta)
        other = self.approved("ferns")
        self.desk.publish(other, github=self.hub)
        slug = self.desk.get(pid)["live"]["slug"]
        self.assertIn(b"I have drawn", self.gh.files[f"posts/{slug}/index.html"])
        self.assertNotIn(b"A new unpublished draft", self.gh.files[f"posts/{slug}/index.html"])

    def test_failure_changes_nothing_and_says_what_to_check(self):
        pid = self.approved()
        for code, words in ((401, "token"), (404, "repository"), (409, "empty")):
            hub = blogsite.GitHub("me/plant-blog", TOKEN, FakeGitHub(fail_code=code))
            with self.assertRaises(PublishError) as e:
                self.desk.publish(pid, github=hub)
            self.assertIn(words, str(e.exception))
            self.assertNotIn(TOKEN, str(e.exception))
            self.assertEqual(self.desk.get(pid)["status"], "ready")
            self.assertIsNone(self.desk.get(pid)["live"])

    def test_no_internet(self):
        class Down:
            def open(self, req, timeout=None):
                raise urllib.error.URLError("down")
        with self.assertRaises(PublishError) as e:
            blogsite.GitHub("me/plant-blog", TOKEN, Down()).commit({"index.html": b"x"}, "Publish: x")
        self.assertIn("internet", str(e.exception))

    def test_only_api_github_com(self):
        hub = blogsite.GitHub("me/plant-blog", TOKEN, self.gh)
        with mock.patch.object(blogsite, "API", "https://evil.example"):
            with self.assertRaises(PublishError):
                hub.commit({"index.html": b"x"}, "Publish: x")
        with mock.patch.object(blogsite, "API", "http://api.github.com"):
            with self.assertRaises(PublishError):
                hub.commit({"index.html": b"x"}, "Publish: x")
        self.assertEqual(self.gh.requests, [])
        with self.assertRaises(PublishError):
            blogsite.GitHub("not a repo", TOKEN)

    def test_redirects_refused(self):
        handler = blogsite._NoRedirect()
        with self.assertRaises(urllib.error.HTTPError):
            handler.redirect_request(urllib.request.Request("https://api.github.com/x"), None, 302, "Found", {},
                                     "https://evil.example/")

    def test_token_only_in_the_authorisation_header(self):
        pid = self.approved()
        self.desk.publish(pid, github=self.hub)
        for method, url, headers in self.gh.requests:
            self.assertNotIn(TOKEN, url)
            self.assertEqual(headers.get("Authorization"), "Bearer " + TOKEN)
        self.assertNotIn("TESTTOKEN", repr(self.hub))
        everything = (self.mem.dir / "activity.jsonl").read_text() + json.dumps(self.agent.feelings.s)
        for p in self.desk.dir.rglob("*"):
            if p.is_file() and p.suffix in (".json", ".md"):
                everything += p.read_text()
        self.assertNotIn("TESTTOKEN", everything)


class SheSeesTests(DeskTestBase):
    def test_writing_desk_in_her_instructions_with_dates_and_no_reader_numbers(self):
        post = self.ready_post()
        self.desk._keep_idea("leaves from words")
        layers = self.agent._system_layers()
        text = layers[2]
        self.assertIn("YOUR WRITING DESK", text)
        self.assertIn("What the leaf taught me", text)
        self.assertIn("waiting for your human to read", text)
        self.assertIn("leaves from words", text)
        self.assertNotIn("ago", self.desk.lines())
        for word in ("views", "likes", "subscribers", "readers", "visits"):
            self.assertNotIn(word, self.desk.lines().lower())
        self.assertNotIn(post["id"], layers[0])  # the desk is in the sometimes layer, not the never-changing one

    def test_settle_in_tells_her_once(self):
        self.agent.settle_in()
        said = " ".join(self.agent.feelings.s["notices"])
        self.assertIn("writing desk", said)
        self.assertIn("only they can publish", said)
        n = len(self.agent.feelings.s["notices"])
        self.agent.settle_in()
        self.assertEqual(len(self.agent.feelings.s["notices"]), n)


class RouteTests(DeskTestBase):
    def setUp(self):
        super().setUp()
        from http.server import ThreadingHTTPServer
        from plantagent.server import App, make_handler
        from test_web import Client, PASSWORD
        # The fake test server runs on this machine, so let the local connection through.
        mock.patch.stopall()
        self.addCleanup(mock.patch.stopall)
        self.env = mock.patch.dict(os.environ, {"BLOG": "on", "BLOG_GITHUB_REPO": "", "BLOG_GITHUB_TOKEN": ""})
        self.env.start()
        self.app = App(self.agent, self.mem, self.agent.router, PASSWORD)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.client = Client(self.server.server_address[1])
        self.password = PASSWORD

    def test_routes_need_the_password(self):
        post = self.ready_post()
        for method, path, body in (("GET", "/api/blog", None), ("GET", f"/api/blog/{post['id']}", None),
                                   ("POST", "/api/blog", {"id": post["id"], "action": "approve"})):
            code = self.client.call(method, path, body)[0]
            self.assertEqual(code, 401)
        self.assertEqual(self.desk.get(post["id"])["status"], "waiting")

    def test_review_through_the_page(self):
        post = self.ready_post()
        self.client.call("POST", "/api/login", {"password": self.password})
        code, data, _ = self.client.call("GET", "/api/blog")
        self.assertEqual(code, 200)
        self.assertFalse(data["can_publish"])
        code, data, _ = self.client.call("POST", "/api/blog", {"id": post["id"], "action": "note_add", "para": 0,
                                                               "text": "A note"})
        self.assertEqual((code, data["toast"]), (200, "Note added"))
        code, data, _ = self.client.call("POST", "/api/blog", {"id": post["id"], "action": "publish"})
        self.assertEqual(code, 409)
        self.assertIn("Approve", data["message"])
        code, data, _ = self.client.call("POST", "/api/blog", {"id": post["id"], "action": "approve"})
        self.assertEqual(data["post"]["post"]["status"], "ready")
        code, data, _ = self.client.call("POST", "/api/blog", {"id": post["id"], "action": "publish"})
        self.assertEqual(code, 400)
        self.assertIn("GitHub details in Settings", data["message"])
        for bad in ({"id": "../etc", "action": "approve"}, {"id": post["id"], "action": "explode"}):
            self.assertEqual(self.client.call("POST", "/api/blog", bad)[0], 400)
        code, data, _ = self.client.call("GET", "/api/state")
        self.assertEqual(data["desk_waiting"], 0)

    def test_token_never_in_api_responses(self):
        self.client.call("POST", "/api/login", {"password": self.password})
        with mock.patch.dict(os.environ, {"BLOG_GITHUB_REPO": "me/plant-blog", "BLOG_GITHUB_TOKEN": TOKEN}):
            for path in ("/api/blog", "/api/state", "/api/settings"):
                code, data, raw = self.client.call("GET", path)
                self.assertNotIn("TESTTOKEN", json.dumps(data))
            self.assertTrue(self.client.call("GET", "/api/blog")[1]["can_publish"])

    def test_a_surprise_while_publishing_is_explained_and_logged(self):
        post = self.ready_post()
        self.desk.approve(post["id"])
        self.client.call("POST", "/api/login", {"password": self.password})
        with mock.patch.dict(os.environ, {"BLOG_GITHUB_REPO": "me/plant-blog", "BLOG_GITHUB_TOKEN": TOKEN}), \
                mock.patch.object(type(self.desk), "_commit", side_effect=RuntimeError("the copy broke")), \
                mock.patch("traceback.print_exc"):
            code, data, _ = self.client.call("POST", "/api/blog", {"id": post["id"], "action": "publish"})
        self.assertEqual(code, 500)
        self.assertIn("Nothing was changed", data["message"])
        self.assertIn("Activity tab", data["message"])
        self.assertEqual(self.desk.get(post["id"])["status"], "ready")
        logged = [a for a in self.mem.activity() if a.get("kind") == "error"]
        self.assertTrue(any("the copy broke" in a.get("text", "") for a in logged))
        self.assertFalse(any("TESTTOKEN" in json.dumps(a) for a in self.mem.activity()))

    def test_a_github_refusal_is_logged_for_the_activity_tab(self):
        post = self.ready_post()
        self.desk.approve(post["id"])
        self.client.call("POST", "/api/login", {"password": self.password})
        refusal = blogsite.PublishError("GitHub didn't accept the token.")
        with mock.patch.dict(os.environ, {"BLOG_GITHUB_REPO": "me/plant-blog", "BLOG_GITHUB_TOKEN": TOKEN}), \
                mock.patch.object(type(self.desk), "_commit", side_effect=refusal):
            code, data, _ = self.client.call("POST", "/api/blog", {"id": post["id"], "action": "publish"})
        self.assertEqual(code, 502)
        self.assertIn("didn't accept the token", data["message"])
        self.assertTrue(any("didn't accept the token" in a.get("text", "") for a in self.mem.activity()
                            if a.get("kind") == "error"))


class PageTests(unittest.TestCase):
    """The review page covers the whole window, so anything it needs to say must sit above it."""

    def test_messages_show_above_the_review_page(self):
        css = (Path(__file__).resolve().parent.parent / "plantagent" / "web" / "style.css").read_text(encoding="utf-8")
        z = lambda sel: int(re.search(re.escape(sel) + r" \{[^}]*z-index: (\d+)", css).group(1))
        self.assertGreater(z(".toast"), z(".review"))

    def test_publishing_shows_progress_and_keeps_problems_on_screen(self):
        js = (Path(__file__).resolve().parent.parent / "plantagent" / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("Publishing\\u2026", js)
        self.assertIn('"desk-problem"', js)
        self.assertIn('setAttribute("role", "alert")', js)


if __name__ == "__main__":
    unittest.main()
