"""Check the answers against the full dictionary. Skipped when only the test one is there."""
import statistics
import time
import unittest

import support  # Makes the project's folders importable.
from learning import practice, words
from lexcore import LexCore, data_path

WORTH = """wistful brusque sullen lurch ephemeral furtive languid gaunt morose petulant taciturn sardonic
garrulous truculent querulous insouciant pernicious obsequious sycophant squalid dour deft glib quell cower
wince cajole berate chide loathe trudge saunter unkempt ominous solace reverie mirth qualm hubris zeal tedium
ennui quandary conundrum ubiquitous poignant mundane capricious recalcitrant dearth paucity bereft""".split()
LOOK_UP_ONLY = """quire firkin puncheon halberd gambeson trebuchet cuirass transept corbel spandrel mullion
fetlock bowsprit capstan halyard gunwale barouche methinks forsooth betwixt whilom eftsoons varlet prithee quoth
phospholipid estoppel gneiss xylem""".split()
KINDS = {"squalid": "adjective", "dour": "adjective", "glib": "adjective", "recalcitrant": "adjective",
         "cajole": "verb", "slay": "verb", "balk": "verb", "wistful": "adjective", "quire": "noun"}


def full_dictionary():
    try:
        with LexCore(data_path(), use_senses=False) as reader:
            return reader.data_profile == "enriched"
    except Exception:
        return False


@unittest.skipUnless(full_dictionary(), "needs the full dictionary")
class RealWords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = LexCore(use_senses=False)
        cls.addClassCleanup(cls.reader.close)

    def find(self, word):
        return words.find(self.reader, word)

    def test_advice(self):
        for group, expected in ((WORTH, True), (LOOK_UP_ONLY, False)):
            wrong = [w for w in group if (not words.drawback(self.find(w)["facts"])) != expected]
            self.assertEqual(wrong, [], f"expected worth learning: {expected}")

    def test_main_meaning_has_the_usual_kind(self):
        self.assertEqual({word: self.find(word)["kind"] for word in KINDS}, KINDS)

    def test_reported_meanings(self):
        for word, clue in (("scruple", "hesita"), ("poignant", "affect"), ("dearth", "insuffic"), ("banal", "boring"),
                           ("ran", "foot"), ("give up", "stop")):
            self.assertIn(clue, self.find(word)["meaning"].lower(), word)

    def test_cards_have_what_practise_needs(self):
        tested, slowest = [], 0
        for word in WORTH:
            start = time.perf_counter()
            found = words.find(self.reader, word, card=True)
            slowest = max(slowest, time.perf_counter() - start)
            entry = practice.new_entry(found)
            self.assertEqual(entry["example"], next(iter(entry["sentences"]), ""), word)
            for line in entry["unseen"]:
                self.assertTrue(words.split(line, entry["forms"]), (word, line))
            tested += [word] if entry["unseen"] else []
            again = words.find(self.reader, word, found["sense"])
            self.assertEqual((again["meaning"], again["example"]), (found["meaning"], found["example"]), word)
            if entry["unseen"]:
                print(f"{word}: {entry['example']} | {entry['unseen'][0]}")
        print(f"\nNew sentence for the 90-day test: {len(tested)} of {len(WORTH)} words. "
              f"Without one: {' '.join(sorted(set(WORTH) - set(tested)))}. Slowest card: {slowest:.2f}s")
        self.assertGreater(len(tested), len(WORTH) / 2)
        self.assertLess(slowest, 1)

    def test_answers_are_quick(self):
        times = []
        for word in WORTH + LOOK_UP_ONLY:
            start = time.perf_counter()
            self.find(word)
            times.append(time.perf_counter() - start)
        self.assertLess(statistics.median(times), 0.1)
        self.assertLess(max(times), 0.5)


if __name__ == "__main__":
    unittest.main()
