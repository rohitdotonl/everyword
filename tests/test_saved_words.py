"""History, the Lemma copy and backups."""
from datetime import date, timedelta
import sqlite3
import unittest

from support import HomeTest
from learning import backup, lemma, store

HOUR = 3600


class History(HomeTest):
    def test_every_lookup_is_kept_and_repeats_within_minutes_are_one_visit(self):
        with store.connect() as db:
            for moment in (0, 60, 5 * HOUR, 30 * HOUR):
                store.record(db, "quire", "quire", now=moment)
            self.assertEqual(db.execute("SELECT count(*) FROM lookups").fetchone()[0], 4)
            self.assertEqual(store.visits(db, "quire"), 3)
            self.assertEqual(store.visits(db, "quire", including=30 * HOUR + 5), 3)
            self.assertEqual(store.visits(db, "quire", including=60 * HOUR), 4)

    def test_half_typed_word_is_replaced(self):
        with store.connect() as db:
            store.record(db, "wist", "wist", now=100)
            store.record(db, "wistful", "wistful", now=105)
            store.record(db, "run", "run", now=200)
            store.record(db, "run", "running", now=900)
            self.assertEqual([r[0] for r in db.execute("SELECT query FROM lookups")], ["wistful", "run", "running"])

    def test_recent_words_are_newest_first_without_repeats(self):
        with store.connect() as db:
            for moment, word in enumerate(("bank", "fox", "bank")):
                store.record(db, word, word, now=moment)
            self.assertEqual(store.recent(db), ["bank", "fox"])

    def test_words_from_an_older_version_stay(self):
        store.library().parent.mkdir(parents=True)
        with sqlite3.connect(store.library()) as old:
            old.executescript("".join(store.STEPS[:2]) + """
                INSERT INTO lookups(word, query, looked_up, source) VALUES ('run', 'ran', 100, 'phone');
                INSERT INTO bookmarks VALUES ('bank', 'abc', 100);
                INSERT INTO wanted VALUES ('quire', 100);
                PRAGMA user_version=2;""")
        old.close()
        with store.connect() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], store.VERSION)
            self.assertEqual((store.recent(db), store.bookmarks(db), store.wanted(db, "quire")),
                             (["run"], [("bank", "abc")], True))

    def test_file_is_private_and_a_newer_file_is_refused(self):
        with store.connect() as db:
            store.want(db, "quire", True)
            db.execute("PRAGMA user_version=99")
        self.assertEqual(store.library().stat().st_mode & 0o777, 0o600)
        with self.assertRaises(RuntimeError), store.connect():
            pass


class Lemma(HomeTest):
    def setUp(self):
        super().setUp()
        self.path = lemma.library()
        self.path.parent.mkdir(parents=True)
        self.lemma = sqlite3.connect(self.path)
        self.addCleanup(self.lemma.close)
        self.lemma.executescript("""
            CREATE TABLE history(id INTEGER PRIMARY KEY, query TEXT NOT NULL, looked_up INTEGER NOT NULL);
            CREATE TABLE saved(word TEXT PRIMARY KEY, saved_at INTEGER NOT NULL);
            CREATE TABLE saved_readings(word TEXT PRIMARY KEY, spelling TEXT NOT NULL, sense_id TEXT NOT NULL);
            INSERT INTO history(query, looked_up) VALUES ('wistful', 1700000000123456789), ('ran', 1700000100000000000);
            INSERT INTO saved VALUES ('bank', 1700000000000000000), ('fox', 1700000000000000000);
            INSERT INTO saved_readings VALUES ('bank', 'bank', 'abc');
        """)

    def copy(self):
        with store.connect() as db:
            return lemma.copy(db, {"ran": "run"}.get)

    def test_words_and_bookmarks_arrive_once(self):
        before = self.path.read_bytes()
        self.assertEqual([self.copy(), self.copy()], [2, 0])
        self.assertEqual(self.path.read_bytes(), before)
        with store.connect() as db:
            self.assertEqual(db.execute("SELECT word, query, looked_up FROM lookups").fetchall(),
                             [("wistful", "wistful", 1700000000), ("run", "ran", 1700000100)])
            self.assertEqual(db.execute("SELECT word, sense_id FROM bookmarks ORDER BY word").fetchall(),
                             [("bank", "abc"), ("fox", None)])

    def test_a_later_lemma_lookup_is_added(self):
        self.copy()
        self.lemma.execute("UPDATE history SET looked_up=1700900000000000000 WHERE query='wistful'")
        self.lemma.commit()
        self.assertEqual(self.copy(), 1)
        with store.connect() as db:
            self.assertEqual(store.visits(db, "wistful"), 2)

    def test_no_lemma_is_fine(self):
        self.path.unlink()
        self.assertEqual(self.copy(), 0)


class Backups(HomeTest):
    def add(self, word):
        with store.connect() as db:
            store.record(db, word, word)

    def words(self):
        with store.connect() as db:
            return store.recent(db)

    def test_one_copy_a_day_can_be_put_back(self):
        self.assertIsNone(backup.daily())
        self.add("wistful")
        self.assertTrue(backup.daily().is_file())
        self.assertIsNone(backup.daily())
        self.add("mistake")
        backup.restore()
        self.assertEqual(self.words(), ["wistful"])
        self.assertTrue(backup.healthy(backup.folder() / "before-restore.sqlite3"))

    def test_restore_rescues_a_broken_file(self):
        self.add("wistful")
        backup.daily()
        store.library().write_bytes(b"broken")
        backup.restore()
        self.assertEqual(self.words(), ["wistful"])

    def test_damaged_or_missing_backup_changes_nothing(self):
        self.add("wistful")
        backup.daily(date(2027, 1, 1)).write_bytes(b"broken")
        for name in ("2027-01-01", "2020-01-01", None):
            with self.assertRaises(SystemExit):
                backup.restore(name)
        self.assertEqual(self.words(), ["wistful"])

    def test_old_copies_thin_out_to_one_a_month(self):
        self.add("wistful")
        for day in range(100):
            backup.daily(date(2027, 1, 1) + timedelta(day))
        names = [path.stem for path in backup.backups()]
        self.assertEqual(names[:3], ["2027-01-01", "2027-02-01", "2027-03-01"])
        self.assertEqual(len(names), 33)


if __name__ == "__main__":
    unittest.main()
