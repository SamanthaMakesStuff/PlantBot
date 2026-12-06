"""Their bookshelf: books their human puts there are stored, not read, until they open one or is asked to read it."""
import base64
import json
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from plantagent.server import make_handler  # noqa: E402
from test_web import Client, build  # noqa: E402

BOOK = ("Chapter one. " + "The fern unrolled slowly in the damp shade of the wood. " * 40).encode()
LONG = ("\n\n".join(f"Chapter {n}. " + "word " * 3000 for n in range(1, 160))).encode()


def b64(raw):
    return base64.b64encode(raw).decode()


class ShelfTests(unittest.TestCase):
    def setUp(self):
        self.app = build()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.c = Client(self.server.server_address[1])
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.brain = self.app.router.primary
        self.mem, self.agent = self.app.mem, self.app.agent

    def shelve(self, name="Ferns.txt", raw=BOOK):
        return self.c.call("POST", "/api/shelf", {"name": name, "data": b64(raw)})

    def test_needs_the_password_and_refuses_bad_files(self):
        self.assertEqual(self.shelve()[0], 401)
        self.c.login()
        self.assertEqual(self.c.call("POST", "/api/shelf", {"name": "a.jpg", "data": b64(b"x")})[0], 400)
        self.assertEqual(self.c.call("POST", "/api/shelf", {"name": "a.txt", "data": "not base64!"})[0], 400)
        self.assertEqual(self.c.call("POST", "/api/shelf/read", {"id": "missing"})[0], 404)

    def test_shelved_books_are_kept_but_not_read(self):
        self.c.login()
        calls = len(self.brain.calls)
        status, body, _ = self.shelve()
        self.assertEqual(status, 200)
        self.shelve("Mosses.txt")
        self.assertEqual(len(self.brain.calls), calls)  # no brain call at all
        doc = body["document"]
        self.assertTrue(doc["shelved"])
        self.assertIsNone(self.mem.notes_todo())  # nothing queued for background reading
        items = {e["id"]: e for e in self.mem.library_items()}
        self.assertEqual(items[doc["id"]]["progress"], "on your shelf, not opened yet")
        shelf_notices = [n for n in self.agent.feelings.s["notices"] if n.startswith("your human put these on your shelf")]
        self.assertEqual(len(shelf_notices), 1)  # one notice for the batch
        self.assertIn("Ferns", shelf_notices[0])
        self.assertIn("Mosses", shelf_notices[0])
        lines = self.agent._library_lines()
        self.assertIn("On your shelf, not opened yet", lines)
        self.assertIn(f"- {doc['id']}: Ferns", lines)

    def test_pictures_in_a_shelved_book_wait_too(self):
        entry = self.mem.save_document("Pics.txt", "Look ⟦1⟧ here.", [{"kind": "picture", "mime": "image/png",
                                                                       "data": b"\x89PNG fake"}], shelved=True)
        self.assertTrue(entry["pictures_todo"])
        self.assertIsNone(self.mem.pictures_todo())
        self.mem.take_off_shelf(entry["id"], 1)
        self.assertIsNotNone(self.mem.pictures_todo())

    def test_she_opens_one_herself(self):
        self.c.login()
        doc = self.shelve()[1]["document"]
        self.brain.replies = [f"[[read: {doc['id']}]]", "What a lovely book."]
        self.agent.chat("What's on your shelf?")
        self.assertIn("The fern unrolled", json.dumps(self.brain.calls[-1][1][-1]["content"]))
        entry = {e["id"]: e for e in self.mem.library_items()}[doc["id"]]
        self.assertFalse(entry["shelved"])
        self.assertEqual(entry["notes_todo"], [1])  # its notes, so it gets a summary
        self.assertIn("read all of it", entry["progress"])
        self.assertTrue(any(e["text"].startswith("Took a book off their shelf") for e in self.mem.activity(0, 50)))

    def test_her_human_can_ask_her_to_read_a_whole_book(self):
        self.c.login()
        doc = self.shelve("Long.txt", LONG)[1]["document"]
        self.assertGreater(doc["parts"], 1)
        self.assertEqual(self.c.call("POST", "/api/shelf/read", {"id": doc["id"]})[0], 200)
        entry = {e["id"]: e for e in self.mem.library_items()}[doc["id"]]
        self.assertEqual(entry["notes_todo"], list(range(1, doc["parts"] + 1)))
        self.assertEqual(self.mem.notes_todo(), (doc["id"], 1))
        self.assertTrue(any("asked you to read" in n for n in self.agent.feelings.s["notices"]))
        self.assertEqual(self.c.call("POST", "/api/shelf/read", {"id": doc["id"]})[0], 409)


if __name__ == "__main__":
    unittest.main()
