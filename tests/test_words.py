"""The answer for one word, and the advice under it."""
import unittest

from support import facts
from learning import words


class Advice(unittest.TestCase):
    def test_frequency_alone_does_not_decide(self):
        self.assertTrue(words.advice(facts("adj", 2.38), 1, False)["worth"])   # brusque
        self.assertTrue(words.advice(facts("adj", 2.71), 1, False)["worth"])   # wistful
        self.assertFalse(words.advice(facts("noun", 2.22), 1, False)["worth"])  # quire

    def test_labels_overrule_frequency(self):
        for tag, reason in (("archaic", "old-fashioned"), ("medicine", "specialist"), ("dialectal", "regions")):
            note = words.advice(facts("verb", 4, tag), 1, False)
            self.assertFalse(note["worth"])
            self.assertIn(reason, note["title"])

    def test_third_lookup_or_a_tap_is_enough(self):
        rare = facts("noun", 1)
        self.assertEqual([words.advice(rare, n, False)["worth"] for n in (1, 2, 3)], [False, False, True])
        chosen = words.advice(rare, 1, True)
        self.assertTrue(chosen["worth"] and chosen["tap"] and chosen["chosen"])

    def test_phrases_have_no_frequency(self):
        self.assertTrue(words.advice(dict(facts("idiom", 0), phrase=True), 1, False)["worth"])


class Choice(unittest.TestCase):
    def group(self, pos, *definitions):
        return {"pos": pos, "senses": [{"definition": d, "tags": [], "synonyms": []} for d in definitions]}

    def test_usual_kind_of_word_beats_an_odd_first_entry(self):
        groups = [self.group("noun", "Any member of a family of sharks."),
                  self.group("adj", "Extremely dirty and unpleasant.")]
        extra = [["wn", "adj", "morally degraded", [], ["seamy"], []], ["wn", "adj", "foul and dirty", [], [], []]]
        self.assertEqual(words.choose("xyzzy", groups, extra, False)[0]["pos"], "adj")
        self.assertEqual(words.choose("xyzzy", groups, extra, True)[0]["pos"], "noun")

    def test_usual_meaning_is_found_or_borrowed(self):
        groups = [self.group("adj", "Neat; eloquent.", "Causing distress; moving.")]
        extra = [["wn", "adj", "keenly distressing to the feelings", ["a poignant cry"], [], []]]
        self.assertEqual(words.choose("xyzzy", groups, extra, False)[1]["definition"], "Causing distress; moving.")
        del groups[0]["senses"][1]
        self.assertEqual(words.choose("xyzzy", groups, extra, False)[2], extra[0])


if __name__ == "__main__":
    unittest.main()
