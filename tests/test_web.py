"""The phone page, over real web requests, with the small dictionary."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from support import HomeTest, sample
from learning import store
from web import server


class Page(HomeTest):
    def setUp(self):
        super().setUp()
        self.app = server.Everyword(sample())
        self.addCleanup(self.app.close)
        self.key = server.private_key()
        self.server = server.Server(self.app, self.key, port=0, host="127.0.0.1")
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.root = f"http://127.0.0.1:{self.server.server_port}"

    def raw(self, path, method="GET", key=None):
        with urlopen(Request(f"{self.root}/{key or self.key}/{path}", method=method), timeout=5) as answer:
            return answer.headers["Content-Type"], answer.read()

    def ask(self, path, method="GET"):
        return json.loads(self.raw(path, method)[1])

    def history(self):
        with store.connect() as db:
            return db.execute("SELECT word, query FROM lookups").fetchall()

    def test_only_the_private_address_answers(self):
        self.assertIn(b"Everyword", self.raw("")[1])
        for path in ("/", "/look?q=bank", "/wrong/", "/wrong/look?q=bank"):
            with self.assertRaises(HTTPError) as caught:
                urlopen(self.root + path, timeout=5)
            self.assertEqual(caught.exception.code, 404)
            caught.exception.close()
        self.assertEqual(server.private_key(), self.key)
        self.assertEqual(self.raw("literata.woff2")[0], "font/woff2")

    def test_lookup_shows_one_meaning_and_does_not_save(self):
        bank = self.ask("look?q=bank")
        self.assertIn("financial institution", bank["meaning"])
        self.assertTrue(bank["example"] and bank["others"] and bank["advice"]["title"])
        self.assertEqual(self.history(), [])

    def test_saved_lookup_uses_the_entry_and_keeps_the_typed_form(self):
        self.assertTrue(self.ask("save?q=Mice.", "POST")["saved"])
        self.assertFalse(self.ask("save?q=qzxv", "POST")["saved"])
        self.assertEqual(self.history(), [("mouse", "mice")])
        self.assertEqual(self.ask("recent"), {"owned": 0, "words": [
            {"word": "mouse", "meaning": self.ask("look?q=mouse")["meaning"], "stage": ""}]})

    def test_saving_needs_a_post(self):
        with self.assertRaises(HTTPError) as caught:
            self.raw("save?q=bank")
        caught.exception.close()
        self.assertEqual(self.history(), [])

    def test_choosing_a_rare_word_and_undoing_it(self):
        self.assertFalse(self.ask("look?q=fox")["advice"]["worth"])  # The small dictionary has no frequencies.
        self.assertTrue(self.ask("want?q=fox&yes=1", "POST")["advice"]["worth"])
        self.assertTrue(self.ask("look?q=fox")["advice"]["chosen"])
        self.assertFalse(self.ask("want?q=fox&yes=0", "POST")["advice"]["worth"])

    def test_practise_from_lookup_to_review(self):
        self.assertTrue(self.ask("practise")["empty"])
        self.ask("save?q=bank", "POST")
        self.assertEqual(self.ask("practise")["type"], "done")  # The small dictionary has no frequencies.
        self.ask("want?q=bank&yes=1", "POST")
        new = self.ask("practise")
        self.assertEqual((new["type"], new["word"]), ("new", "bank"))
        other = new["others"][0]
        send = f"answer?id=1&q=bank&answer=learn&front=new&seconds=4&age=120&sense={other['sense']}"
        for _ in range(2):  # A phone that lost the reply sends it again.
            self.assertTrue(self.ask(send, "POST")["saved"])
        self.assertEqual(self.ask("look?q=bank")["advice"]["stage"], "learning")
        self.assertEqual(self.ask("recent")["words"][0]["stage"], "learning")
        review = self.ask("practise")
        self.assertEqual((review["front"], review["meaning"], review["example"]),
                         ("word", other["meaning"], other["example"]))
        self.assertEqual(self.ask("practise?last=bank")["type"], "done")
        self.assertTrue(self.ask(f"meaning?q=bank&sense={new['sense']}", "POST")["saved"])
        self.assertEqual(self.ask("practise")["meaning"], new["meaning"])
        self.assertTrue(self.ask("answer?id=2&q=bank&answer=got&front=word", "POST")["saved"])
        self.assertEqual(self.ask("practise")["type"], "done")

    def test_answers_need_a_post(self):
        with self.assertRaises(HTTPError) as caught:
            self.raw("answer?id=1&q=bank&answer=learn&front=new")
        caught.exception.close()
        self.assertFalse(self.ask("answer?id=1&q=bank&answer=nonsense&front=new", "POST")["saved"])

    def test_odd_input_gets_a_calm_answer(self):
        for text in ("", "%20", "123", "%F0%9F%98%80", "a" * 500, "%27%22%3Cb%3E", "%00"):
            self.assertIsNone(self.ask(f"look?q={text}")["word"], text)

    def test_many_requests_at_once(self):
        with ThreadPoolExecutor(16) as pool:
            answers = list(pool.map(lambda word: self.ask(f"look?q={word}")["word"], ["bank", "fox", "ran", "mice"] * 20))
        self.assertEqual(answers, ["bank", "fox", "run", "mouse"] * 20)

    def test_sound_types_and_missing_sound(self):
        with patch.object(self.app, "sound", return_value=b"OggS..."):
            self.assertEqual(self.raw("sound?q=bank")[0], "audio/ogg")
        with self.assertRaises(HTTPError) as caught:
            self.raw("sound?q=bank")
        self.assertEqual(caught.exception.code, 404)
        caught.exception.close()

    def test_housekeeping_survives_a_failed_job(self):
        self.ask("save?q=bank", "POST")
        with patch.object(self.app, "copy_lemma", side_effect=OSError("no")), patch("builtins.print"):
            done = self.app.housekeeping()
        self.assertTrue(done[0].is_file())


if __name__ == "__main__":
    unittest.main()
