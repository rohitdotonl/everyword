"""The cloud: sign-in, the move, and two copies that stay the same."""
import json
import os
from pathlib import Path
import sqlite3
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from support import HomeTest, sample
from learning import backup, practice, store, sync
from omarchy import client
from web import cloud, link

KEY = "k" * 43 + "="


class Stay(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Cloud(HomeTest):
    """The cloud runs in this process too, so each side gets its own folder for its words."""

    def setUp(self):
        super().setUp()
        self.laptop, self.far = self.home / "laptop", self.home / "cloud"
        os.environ["DICTIONARY_DATA"] = str(self.far / "dictionary")
        mine = threading.local()
        self.mine = mine
        folder = patch.object(store, "folder", lambda: (self.far if getattr(mine, "cloud", False) else self.laptop) / "everyword")
        folder.start()
        self.addCleanup(folder.stop)

        class Handler(cloud.CloudHandler):
            def handle_request(self):
                mine.cloud = True
                super().handle_request()
            do_GET = do_POST = do_HEAD = do_PUT = handle_request

        with patch.object(cloud, "CloudHandler", Handler), patch.object(cloud.CloudServer, "every_hour"):
            self.server = cloud.CloudServer(KEY, port=0, host="127.0.0.1")
        self.server.every_hour = lambda: None
        self.addCleanup(self.stop)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.root = f"http://127.0.0.1:{self.server.server_port}"
        self.cloud = link.Cloud(self.root, KEY)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        if self.server.app:
            self.server.app.close()

    def dictionary(self):
        with patch.object(link, "data_path", return_value=Path(sample())):
            self.cloud.send_dictionary()

    def move(self, **options):
        self.dictionary()
        return link.move_in(self.cloud, **options)

    def visit(self, path, method="GET", signed=True, **headers):
        if signed:
            headers["Cookie"] = f"other=1; {cloud.COOKIE}={cloud.pass_for(KEY)}"
        request = Request(f"{self.root}/{path}", method=method, headers=headers)
        try:
            with build_opener(Stay).open(request, timeout=5) as answer:
                return answer.status, answer.headers, answer.read()
        except HTTPError as error:
            with error:
                return error.code, error.headers, error.read()

    def there(self, change):
        """Do something directly in the cloud's file."""
        self.mine.cloud = True
        try:
            with store.connect() as db:
                return change(db)
        finally:
            self.mine.cloud = False

    def here(self, change):
        with store.connect() as db:
            return change(db)

    def assertSame(self):
        self.assertEqual(self.here(rows), self.there(rows))

    # Sign-in

    def test_nothing_opens_without_signing_in(self):
        self.dictionary()
        for path in ("look?q=bank", "recent", "practise", "sound?q=bank", KEY + "/recent"):
            self.assertEqual(self.visit(path, signed=False)[0], 401, path)
        self.assertEqual(self.visit("save?q=bank", "POST", signed=False)[0], 401)
        self.assertEqual(self.there(store.recent), [])
        self.assertIn(b"everyword link", self.visit("", signed=False)[2])
        for name, method in (("hello", "GET"), ("library", "GET"), ("library", "PUT"), ("changes", "POST"), ("code", "POST")):
            self.assertEqual(self.visit("sync/" + name, method)[0], 401, name)  # A phone's sign-in is not the key.
        self.assertEqual(self.visit("health", signed=False)[0], 200)

    def test_a_code_signs_in_once(self):
        self.dictionary()
        address, code = self.cloud.sign_in().split("#")
        self.assertTrue(address.endswith("/in"))
        self.assertIn(b"Sign in on this phone", self.visit("in", signed=False)[2])
        status, headers, _ = self.visit("in", "POST", signed=False, **{"X-Code": code})
        self.assertEqual(status, 200)
        cookie = headers["Set-Cookie"]
        for part in ("__Host-", "Secure", "HttpOnly", "SameSite=Lax"):
            self.assertIn(part, cookie)
        self.assertEqual(self.visit("recent", signed=False, Cookie=cookie.split(";")[0])[0], 200)
        for used in (code, "", "wrong"):
            self.assertEqual(self.visit("in", "POST", signed=False, **{"X-Code": used})[0], 403)
        self.assertEqual(self.visit("in?to=practise")[1]["Location"], "/#practise")
        code = self.cloud.sign_in().split("#")[1]
        with patch.object(cloud.time, "monotonic", return_value=cloud.time.monotonic() + cloud.CODE_LIFE + 1):
            self.assertFalse(cloud.CODES.use(code))

    def test_the_page_knows_it_is_in_the_cloud(self):
        self.dictionary()
        self.assertIn(b"<html data-cloud lang", self.visit("")[2])
        self.assertEqual(json.loads(self.visit("look?q=bank")[2])["word"], "bank")
        self.assertEqual(self.visit("save?q=bank", "POST")[0], 200)
        self.assertEqual(self.there(store.recent), ["bank"])

    def test_no_start_without_a_key(self):
        for key in ("", "short"):
            with patch.dict(os.environ, EVERYWORD_KEY=key), self.assertRaises(SystemExit):
                cloud.main()

    # The dictionary

    def test_dictionary_goes_on_after_a_break_and_is_checked(self):
        self.assertFalse(self.cloud.hello()["ready"])
        call, parts = self.cloud.call, []

        def shaky(method, name, body=None, **options):
            if method == "PUT" and body:
                parts.append(name)
                if len(parts) == 3:
                    raise link.Unreachable("gone")
            return call(method, name, body, **options)

        with patch.object(link, "PART", 50_000), patch.object(self.cloud, "call", shaky), \
                patch.object(link.time, "sleep"):
            self.dictionary()
        self.assertTrue(self.cloud.hello()["ready"])
        for name in cloud.DICTIONARY:
            old, new = Path(sample()) / name, self.far / "dictionary" / name
            self.assertEqual(old.exists(), new.exists(), name)
            if old.exists():
                self.assertEqual((old.read_bytes(), old.stat().st_mtime_ns), (new.read_bytes(), new.stat().st_mtime_ns))
        with patch.object(self.cloud, "call", side_effect=call) as calls:
            self.dictionary()
        self.assertNotIn("PUT", [made.args[0] for made in calls.call_args_list])
        with self.assertRaises(link.Unreachable):
            self.cloud.call("PUT", "dictionary/..%2Fkey", b"x")

    def test_a_damaged_dictionary_is_not_used(self):
        real = cloud.checksum
        with patch.object(link, "checksum", lambda path: "0" * 64 if path.name == "lexicon.sqlite3" else real(path)), \
                self.assertRaises(link.Unreachable):
            self.dictionary()
        self.assertFalse(self.cloud.hello()["ready"])

    def test_a_dictionary_that_does_not_fit_leaves_room_for_words(self):
        full = type("Usage", (), {"free": cloud.ROOM})
        with patch.object(cloud.shutil, "disk_usage", return_value=full), patch.object(link.time, "sleep"), \
                self.assertRaisesRegex(link.Unreachable, "no room"):
            self.dictionary()
        self.assertFalse((self.far / "dictionary-incoming").exists())
        self.dictionary()
        self.assertTrue(self.cloud.hello()["ready"])

    def test_the_laptop_hears_about_the_clouds_backups(self):
        self.assertIsNone(self.cloud.hello()["backup"])
        (self.far / "everyword/backups").mkdir(parents=True)
        (self.far / "everyword/backups/2026-12-26.sqlite3").touch()
        self.assertEqual(self.cloud.hello()["backup"], "2026-12-26")

    # Moving

    def fill(self, db):
        store.record(db, "run", "ran", now=100)
        store.record(db, "bank", "bank", source="laptop", now=200)
        store.bookmark(db, "bank", "abc", "Bank", now=200)
        store.want(db, "fox", True, now=300)
        store.note_reading(db, "bank", "abc", now=200)
        store.change_setting(db, "panel_history", 1)
        db.execute("INSERT INTO answers VALUES ('1', 'bank', 'learn', 'new', 3, 300)")
        db.execute("INSERT INTO cards(word, entry, learned_at, timing, due) VALUES ('bank', '{}', 300, '{}', 360)")

    def test_everything_moves_and_comes_back(self):
        self.here(self.fill)
        self.assertEqual(self.move(), "laptop")
        self.assertSame()
        self.assertEqual(self.there(rows)["cards"][0][0], "bank")
        self.assertEqual(store.cloud_file().stat().st_mode & 0o777, 0o600)
        self.assertTrue(backup.healthy(backup.folder() / "before-cloud.sqlite3"))
        # A new laptop with no words gets them all.
        kept = self.there(rows)
        self.laptop = self.home / "new"
        self.assertEqual(self.move(), "cloud")
        self.assertEqual(self.here(rows), kept)

    def test_two_sets_of_words_need_a_choice(self):
        self.there(lambda db: store.record(db, "fox", "fox", now=5))
        self.here(self.fill)
        before = self.here(rows)
        with self.assertRaises(SystemExit):
            self.move()
        self.assertFalse(store.cloud_file().exists())
        self.assertEqual(self.here(rows), before)
        self.move(keep="laptop")
        self.assertEqual(self.there(store.recent), ["bank", "run"])
        with sqlite3.connect(self.far / "everyword/backups/before-restore.sqlite3") as old:
            self.assertEqual(store.recent(old), ["fox"])
        old.close()

    def test_a_failed_move_leaves_the_laptop_as_it_was(self):
        self.here(self.fill)
        self.dictionary()
        with patch.object(sync, "contents", side_effect=[1, 2]), self.assertRaises(link.Unreachable):
            link.move_in(self.cloud)
        self.assertFalse(store.cloud_file().exists())
        self.assertEqual(self.here(store.recent), ["bank", "run"])

    # Staying the same

    def test_phone_and_offline_laptop_meet(self):
        self.here(self.fill)
        self.move()
        # The laptop is offline and the phone goes on.
        self.here(lambda db: store.record(db, "quire", "quire", source="laptop", now=1000))
        self.here(lambda db: store.remove_bookmark(db, "bank", now=1001))
        self.there(lambda db: store.record(db, "wistful", "wistful", now=1500))
        self.there(lambda db: practice.answer(db, None, "2", "fox", "skip", front="new", now=1600))
        with patch.object(self.cloud, "call", side_effect=link.Unreachable("offline")), self.assertRaises(link.Unreachable):
            self.cloud.sync()
        self.assertEqual(self.here(store.recent)[0], "quire")
        self.assertEqual(len(sync.waiting()), 2)
        self.cloud.sync()
        self.assertSame()
        self.assertEqual(self.here(store.recent), ["wistful", "quire", "bank", "run"])
        self.assertEqual((sync.waiting(), self.here(store.bookmarks)), ([], []))
        self.assertEqual(self.here(lambda db: db.execute("SELECT count(*) FROM answers").fetchone()), (2,))

    def test_a_lost_reply_saves_once(self):
        self.move()
        self.here(lambda db: store.record(db, "quire", "quire", source="laptop", now=1000))
        self.cloud.send()
        self.cloud.sync()
        self.assertEqual(self.there(lambda db: db.execute("SELECT count(*) FROM lookups").fetchone()), (1,))
        self.assertSame()

    def test_a_change_made_during_the_sync_is_kept(self):
        self.move()
        fetch = self.cloud.fetch

        def slow():
            data = fetch()
            self.here(lambda db: store.record(db, "quire", "quire", source="laptop", now=1000))
            return data

        self.there(lambda db: store.record(db, "fox", "fox", now=900))
        with patch.object(self.cloud, "fetch", slow):
            self.cloud.sync()
        self.assertEqual(self.here(store.recent), ["quire", "fox"])
        self.cloud.sync()
        self.assertSame()

    def test_clearing_history_late_keeps_newer_words(self):
        self.here(self.fill)
        self.move()
        self.here(lambda db: store.forget(db, now=1000))
        self.there(lambda db: store.record(db, "wistful", "wistful", now=2000))
        self.cloud.sync()
        self.assertEqual(self.here(store.recent), ["wistful"])
        self.assertSame()

    def test_an_empty_or_older_cloud_never_wins(self):
        self.here(self.fill)
        self.move()
        before = self.here(rows)
        for damage in ("DELETE FROM answers", "DELETE FROM settings"):
            self.there(lambda db: db.execute(damage))
            with self.assertRaises(sync.Refused):
                self.cloud.sync()
            self.assertEqual(self.here(rows), before)
        self.move(keep="laptop")
        self.assertSame()

    def test_nothing_is_fetched_when_nothing_changed(self):
        self.move()
        self.cloud.sync()
        with patch.object(sync, "adopt") as adopt:
            self.cloud.sync()
        adopt.assert_not_called()

    def test_without_the_cloud_no_list_is_kept(self):
        self.here(self.fill)
        self.assertEqual(sync.waiting(), [])

    def test_panel_opens_practise_in_the_cloud(self):
        self.move()
        with patch("builtins.print") as shown:
            self.assertEqual(client.practise(), 0)
            self.assertRegex(shown.call_args.args[0], r"/in\?to=practise#.{20,}")
            with patch.object(link.Cloud, "call", side_effect=link.Unreachable("offline")):
                self.assertEqual(client.practise(), 1)


def rows(db):
    return sync.contents(db.serialize())


if __name__ == "__main__":
    unittest.main()
