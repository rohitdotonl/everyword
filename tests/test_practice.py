"""The Practise rules, on a pretend dictionary and a clock the test controls."""
from datetime import datetime
import sqlite3
import unittest

from support import HomeTest, facts
from learning import backup, practice, store

DAY = practice.DAY
START = int(datetime(2027, 3, 1, 18).timestamp())


class Words:
    """A dictionary where every word exists. `rare` ones are not worth learning yet."""

    def __init__(self, rare=(), scores=None):
        self.rare, self.scores = rare, scores or {}

    def frequency(self, words):
        return {word: self.scores[word] for word in words if word in self.scores}

    def entry(self, word, sense=""):
        zipf = 1 if word in self.rare else self.scores.get(word, 2.7)
        return {"word": word, "sense": sense, "shown": word, "kind": "noun", "ipa": "", "others": [],
                "meaning": f"The meaning of {word}{sense}.", "example": f"One {word} here.", "recorded": False,
                "facts": facts("noun", zipf)}

    def card(self, word, sense=""):
        return dict(self.entry(word, sense), forms=[word], spare=[], compare={"word": "like", "meaning": "Similar."},
                    sentences=[f"One {word} here.", f"Two {word} there.", f"Three {word} left.", f"Four {word} gone."])


class PracticeTest(HomeTest):
    def setUp(self):
        super().setUp()
        self.words, self.now, self.count = Words(), START, 0

    def look_up(self, *words, at=None, times=1):
        with store.connect() as db:
            for word in words:
                for n in range(times):
                    store.record(db, word, word, now=(at or self.now - DAY) + n * 3600)

    def next(self, last=""):
        with store.connect() as db:
            return practice.following(db, self.words, last=last, now=self.now)

    def tap(self, shown, choice, key=None, seconds=5):
        self.count += 1
        with store.connect() as db:
            return practice.answer(db, self.words, key or str(self.count), shown["word"], choice,
                                   front=shown["front"], sense=shown["sense"], seconds=seconds, now=self.now)

    def session(self, choose=lambda shown: "got", seconds=5):
        """Practise until nothing is left or 10 minutes pass. Return what was shown."""
        seen, last, end = [], "", self.now + 600
        while self.now < end and (shown := self.next(last))["type"] != "done":
            choice = "learn" if shown["type"] == "new" else choose(shown)
            self.now += seconds
            self.tap(shown, choice, seconds=seconds)
            seen.append((shown["type"], shown["front"], shown["word"], choice))
            last = shown["word"]
        return seen

    def new(self, seen):
        return [word for kind, _, word, _ in seen if kind == "new"]

    def card(self, word):
        with store.connect() as db:
            return practice.load(db, word)

    def change(self, sql, *values):
        with store.connect() as db:
            db.execute(sql, values)


class NewWords(PracticeTest):
    def test_five_a_day_and_missed_days_add_none(self):
        self.look_up(*(f"word{n}" for n in range(40)))
        self.assertEqual(len(self.new(self.session())), 5)
        self.assertEqual(self.new(self.session()), [])
        self.now += 30 * DAY
        self.assertEqual(len(self.new(self.session())), 5)

    def test_skips_count_towards_the_five(self):
        self.look_up(*"abcdefg")
        for _ in range(5):
            self.tap(self.next(), "skip")
        self.assertEqual(self.next()["type"], "done")

    def test_the_day_ends_at_night_not_at_midnight(self):
        self.look_up(*(f"word{n}" for n in range(12)))
        self.now = int(datetime(2027, 3, 1, 23, 50).timestamp())
        self.session()
        self.now = int(datetime(2027, 3, 2, 0, 30).timestamp())
        self.assertEqual(self.new(self.session()), [])
        self.now = int(datetime(2027, 3, 2, 9).timestamp())
        self.assertEqual(len(self.new(self.session())), 5)

    def test_bookmarks_then_repeats_then_the_most_useful(self):
        self.words = Words(scores={"often": 3.5, "seldom": 2.6, "the": 7})
        self.look_up("the", "seldom", "often")
        self.look_up("twice", times=2)
        self.change("INSERT INTO bookmarks VALUES ('saved', 'abc', 5)")
        seen = self.session()
        self.assertEqual(self.new(seen), ["saved", "twice", "often", "seldom", "the"])
        self.assertEqual(self.card("saved")["entry"]["sense"], "abc")

    def test_look_it_up_words_wait_for_three_lookups_or_a_tap(self):
        self.words = Words(rare=("quire", "firkin", "corbel"))
        self.look_up("quire", times=2)
        self.look_up("firkin", times=3)
        self.look_up("corbel")
        self.assertEqual(self.new(self.session()), ["firkin"])
        self.change("INSERT INTO wanted VALUES ('corbel', ?)", self.now)
        self.assertEqual(self.new(self.session()), ["corbel"])

    def test_skipped_word_returns_after_three_more_lookups(self):
        self.look_up("dour", times=5, at=self.now - DAY)
        self.tap(self.next(), "skip")
        self.now += DAY
        self.look_up("dour", times=2, at=self.now)
        self.now += DAY
        self.assertEqual(self.next()["type"], "done")
        self.look_up("dour", at=self.now)
        self.assertEqual(self.next()["word"], "dour")

    def test_reviews_that_fill_the_session_leave_no_room_that_day(self):
        self.look_up(*(f"word{n:03}" for n in range(200)))
        for _ in range(12):
            self.session()
            self.now += DAY
        self.now += 60 * DAY
        seen = self.session(seconds=12)
        self.assertGreater(len(seen), 40)
        self.assertEqual(self.new(seen), [])
        self.assertEqual(self.new(self.session()), [])

    def test_nothing_looked_up_yet(self):
        self.assertTrue(self.next()["empty"])


class Reviews(PracticeTest):
    def learn(self, word="dour"):
        self.look_up(word)
        shown = self.next()
        self.assertEqual((shown["type"], shown["word"]), ("new", word))
        self.tap(shown, "learn")

    def test_new_word_is_asked_once_more_then_days_later(self):
        self.look_up("dour", "glib")
        seen = self.session()
        self.assertEqual([(kind, word) for kind, _, word, _ in seen],
                         [("new", "dour"), ("new", "glib"), ("review", "dour"), ("review", "glib")])
        self.now += DAY
        self.assertEqual(self.session(), [])
        self.now += DAY
        self.assertEqual(len(self.session()), 2)

    def test_missed_word_comes_back_in_the_same_session_but_not_at_once(self):
        self.look_up("dour", "glib")
        self.session()
        self.now += 3 * DAY
        answers = iter(["not", "got", "got"])
        seen = [word for _, _, word, _ in self.session(lambda shown: next(answers))]
        self.assertEqual(len(seen), 3)
        self.assertEqual(seen[0], seen[2])
        self.assertNotEqual(seen[0], seen[1])

    def test_closing_halfway_loses_nothing_and_sending_twice_counts_once(self):
        self.look_up(*"abcde")
        shown = self.next()
        for _ in range(2):
            self.assertTrue(self.tap(shown, "learn", key="same"))
        # The page closes here. A fresh start carries on with the next word.
        self.assertEqual(self.next()["word"], "b")
        self.now += 60
        review = self.next()
        for _ in range(3):
            self.tap(review, "not", key="miss")
        self.assertEqual(self.card("a")["misses"], 1)
        with store.connect() as db:
            self.assertEqual(db.execute("SELECT id, answer FROM answers").fetchall(),
                             [("same", "learn"), ("miss", "not")])

    def test_late_answer_from_a_phone_is_accepted(self):
        self.learn()
        self.now += 60
        shown = self.next()
        self.tap(shown, "got")
        self.now -= 30
        self.tap(shown, "not")
        self.assertEqual(self.card("dour")["misses"], 1)

    def test_common_word_turns_around_and_never_shows_the_word(self):
        self.words = Words(scores={"dour": 3.4})
        self.learn()
        fronts = set()
        for _ in range(80):
            for _, front, _, _ in self.session():
                fronts.add(front)
                if front in ("meaning", "gap"):
                    self.assertTrue(self.card("dour")["turned"])
            self.now += DAY
        self.assertIn("word", fronts)
        self.assertTrue(fronts & {"meaning", "gap"})
        card = self.card("dour")
        cues = set()
        for day in (0, 1):
            card["timing"].last_review = practice.moment(START + day * DAY)
            shown = practice.question(card, START)
            cues.add(shown["front"])
            self.assertNotIn("dour", str(shown["cue"]))
        self.assertEqual(cues, {"meaning", "gap"})

    def test_uncommon_word_does_not_turn_around(self):
        self.learn()
        for _ in range(80):
            self.assertLessEqual({front for _, front, _, _ in self.session()}, {"word"})
            self.now += DAY

    def test_owned_after_a_new_sentence_at_about_ninety_days(self):
        self.learn()
        for day in range(200):
            if day == 88:
                self.assertIsNotNone(self.card("dour"))
            for _, front, _, _ in self.session():
                if front == "test":
                    self.assertTrue(89 <= day <= 110, day)
                    self.assertIsNone(self.card("dour"))
                    self.assertEqual(self.next()["owned"], 1)
                    return
            self.now += DAY
        self.fail("never tested")

    def test_failed_test_uses_another_sentence_next_time(self):
        self.learn()
        tested = []
        for _ in range(400):
            while (shown := self.next())["type"] == "review":
                self.assertNotIn(shown["example"], tested[-1:] if shown["front"] == "test" else [])
                if shown["front"] == "test":
                    tested.append("".join(shown["cue"].values()))
                self.tap(shown, "not" if shown["front"] == "test" and len(tested) == 1 else "got")
                self.now += 61
            self.now += DAY
        self.assertEqual(tested, ["Two dour there.", "Four dour gone."])

    def test_practice_never_shows_the_sentence_kept_for_the_test(self):
        self.learn()
        entry = self.card("dour")["entry"]
        self.assertFalse(set(entry["sentences"]) & set(entry["unseen"]))

    def test_fourth_miss_changes_the_card_and_offers_to_drop_it(self):
        self.learn()
        for miss in range(1, 6):
            self.now += 61
            shown = self.next()
            self.assertEqual(shown["drop"], miss == 5)
            self.assertEqual(shown["example"], "Three dour left." if miss == 5 else "One dour here.")
            self.assertEqual(bool(shown["compare"]), miss == 5)
            if miss < 5:
                self.tap(shown, "not")
        self.tap(shown, "drop")
        self.assertIsNone(self.card("dour"))
        self.assertEqual(self.next()["type"], "done")
        self.now += DAY
        self.look_up("dour", times=3, at=self.now)
        self.now += DAY
        self.assertEqual(self.next()["type"], "new")

    def test_changing_the_meaning_keeps_the_timing(self):
        self.learn()
        before = self.card("dour")
        with store.connect() as db:
            self.assertTrue(practice.change_meaning(db, self.words, "dour", "xyz"))
            self.assertFalse(practice.change_meaning(db, self.words, "nothing", "xyz"))
        after = self.card("dour")
        self.assertEqual(after["entry"]["meaning"], "The meaning of dourxyz.")
        self.assertEqual((after["due"], after["timing"]), (before["due"], before["timing"]))

    def test_nonsense_is_refused(self):
        with store.connect() as db:
            for key, word, choice, front in (("", "a", "got", "word"), ("1", "", "got", "word"),
                                             ("1", "a", "hack", "word"), ("1", "a", "got", "hack")):
                self.assertFalse(practice.answer(db, self.words, key, word, choice, front=front))
            self.assertEqual(db.execute("SELECT count(*) FROM answers").fetchone()[0], 0)


class ExistingFile(PracticeTest):
    def old_file(self):
        """Write the file exactly as step 1 left it."""
        store.library().parent.mkdir(parents=True)
        db = sqlite3.connect(store.library())
        db.executescript(store.STEPS[0] + f"""
            INSERT INTO lookups(word, query, looked_up, source) VALUES
                ('run', 'ran', {START - 9 * DAY}, 'lemma'), ('dour', 'dour', {START - DAY}, 'phone');
            INSERT INTO bookmarks VALUES ('bank', 'abc', 5);
            INSERT INTO wanted VALUES ('quire', 6);
            PRAGMA user_version=1;""")
        before = self.contents(db)
        db.close()
        return before

    def contents(self, db):
        return [db.execute(f"SELECT * FROM {name}").fetchall() for name in ("lookups", "bookmarks", "wanted")]

    def test_history_from_step_one_survives_and_is_offered(self):
        before = self.old_file()
        with store.connect() as db:
            self.assertEqual(self.contents(db), before)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], store.VERSION)
        self.words = Words(rare=("quire",))
        self.assertEqual(self.new(self.session()), ["bank", "quire", "dour", "run"])

    def test_backup_from_step_one_can_be_put_back(self):
        before = self.old_file()
        backup.daily()
        self.session()
        backup.restore()
        with store.connect() as db:
            self.assertEqual(self.contents(db), before)


if __name__ == "__main__":
    unittest.main()
