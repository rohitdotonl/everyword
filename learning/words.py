"""Turn a full dictionary entry into one short answer, and say if the word is worth learning."""
import re

from lexcore import core
from lexcore.study import alternatives
from lexcore.text import LOW_PRIORITY, STOP

KINDS = {"adj": "adjective", "adv": "adverb", "prep": "preposition", "conj": "conjunction", "det": "determiner",
         "pron": "pronoun", "intj": "exclamation", "name": "name", "phrasal": "phrasal verb", "num": "number"}

OLD = {"archaic", "obsolete", "dated", "historical"}
LOCAL = {"dialectal", "regional"}
SPECIALIST = core.SPECIALIZED - LOW_PRIORITY - LOCAL

# How common a word must be, on the Zipf scale: 3 is once per million words, 2 is once
# per ten million. Rare nouns are mostly names for things (quire, halberd, transept).
# Rare adjectives and verbs mostly describe people and actions, so they get a lower bar.
RARE_NOUN = 2.4
RARE_NOUN_FOR_LEARNERS = 2.1  # when a learner's word list or dictionary includes it
RARE_OTHER = 1.5
REPEATS = 3

OLD_STYLE = re.compile(r"\b(?:yea|nay|unto|o'er|'?tis|'?twas)\b", re.I)


def stems(text):
    """Compare glosses by word beginnings, so "distress" matches "distressing"."""
    return {word[:5] for word in re.findall(r"[a-z]{4,}", text.casefold()) if word not in STOP}


def meaning(sense):
    """Prefer plain wording when the dictionary has it."""
    return ((sense.get("explanation") or {}).get("text") or sense.get("learnerDefinition")
            or sense.get("displayDefinition") or sense.get("summary") or sense["definition"])


def ordinary(sense):
    if re.search(r"\b(?:spelling|form) of ", sense["definition"]):
        return False
    return not sense.get("inflection") and not (LOW_PRIORITY | {"alternative", "alt-of"}).intersection(sense["tags"])


def choose(word, groups, extra, common):
    """Pick the main meaning of a word looked up without a sentence.

    LexCore orders common words well. For uncommon ones it can lead with an odd
    meaning, such as a shark for "squalid". Keep its choice when WordNet or the
    learner's dictionary knows that meaning too. Otherwise look for one that WordNet lists first, or borrow its wording.
    """
    group, sense = groups[0], groups[0]["senses"][0]
    wordnet = [row for row in extra if row[0] == "wn"]
    if common or not wordnet or sense.get("explanation"):
        return group, sense, None
    kinds = {row[1]: None for row in extra}
    circular = re.search(rf"\b{re.escape(word[:max(4, len(word) - 2)])}", sense["definition"], re.I)
    if group["pos"] not in kinds or circular:
        for other in groups:
            if other["pos"] in kinds and other["pos"] != group["pos"]:
                group, sense = other, other["senses"][0]
                break
    # Units of weight or number come first in WordNet for a few words, such as "scruple".
    rows = [row for row in wordnet if row[1] == group["pos"]]
    rows = [row for row in rows if " unit " not in row[2]] or rows
    if not rows:
        return group, sense, None
    known = set().union(*(stems(row[2]) for row in rows))
    if ordinary(sense) and (sense.get("learnerDefinition") or known & stems(sense["definition"])):
        return group, sense, None
    for sense in group["senses"]:
        if ordinary(sense) and stems(rows[0][2]) & stems(sense["definition"]):
            return group, sense, None
    return group, group["senses"][0], rows[0]


def sentence_case(text):
    return text[:1].upper() + text[1:]


def examples(word, sense, guide, sentences):
    """List short modern sentences, best first. None is better than a confusing one."""
    if guide:
        lines = guide[3]
    else:
        lines = [line for line in core.reading_examples(sense)
                 if not any(core.example_quality(line, sense["exampleSources"], display=True)[:2])
                 and not OLD_STYLE.search(line)]
    # Everyday sentences are not tied to a meaning, so they come last.
    everyday = [line for line in sentences if re.search(rf"\b{re.escape(word)}", line, re.I)]
    return list(dict.fromkeys(sentence_case(line) for line in [*lines, *everyday]))


def spare_examples(sense, pos, extra):
    """List longer or plainer sentences, good enough to test a word but not to introduce it."""
    known = stems(sense["definition"])
    lines = [line for line in core.reading_examples(sense)
             if not core.example_quality(line, sense["exampleSources"], display=True)[0]]
    for row in extra:
        if row[1] == pos and known & stems(row[2]):
            lines += [line for line in row[3] if len(line) <= 160 and not core.LESS_READABLE.search(line)]
    return list(dict.fromkeys(sentence_case(line) for line in lines
                              if len(line.split()) >= 4 and not OLD_STYLE.search(line)))


def whole(forms):
    """Match any form of a word, but not inside a longer one."""
    pattern = "|".join(re.escape(form) for form in sorted(forms, key=len, reverse=True))
    return re.compile(rf"(?<![\w-])(?:{pattern})(?![\w-])", re.I)


def split(sentence, forms):
    """Cut a sentence around the word: (before, word, after). None unless it is there exactly once."""
    found = list(whole(forms).finditer(sentence))
    if len(found) != 1:
        return None
    start, end = found[0].span()
    return sentence[:start], sentence[start:end], sentence[end:]


def pick(groups, sense_id):
    """Find one exact meaning, or None when the dictionary does not have it."""
    return next(((g, s) for g in groups for s in g["senses"] if sense_id and s.get("id") == sense_id), None)


def find(reader, query, sense_id="", card=False):
    """Look a word up and keep only what one phone screen needs.

    `sense_id` asks for that meaning instead of the main one. `card` adds what a
    flashcard needs for later: more sentences, the word's forms and a similar word.
    """
    result = reader.lookup(query, example_limit=None)
    groups = [group for group in result.get("groups", []) if group["senses"]]
    if not groups:
        return {"word": None, "suggestions": result.get("suggestions", [])[:4]}
    word = result["key"]
    extra, sentences, _, _ = core.supplement(reader.db, word)
    zipf = result.get("zipf") or 0
    group, sense, guide = choose(word, groups, extra, zipf >= 4)
    if sense_id != sense.get("id") and (other := pick(groups, sense_id)):
        group, sense, guide, sentences = *other, None, []  # Everyday sentences suit the main meaning only.
    text, tags = meaning(sense), sense["tags"]
    if guide:
        # WordNet writes its labels in front, as in "(archaic) in truth".
        label, text = re.fullmatch(r"(?:\((\w+)\) )?(.*)", guide[2], re.S).groups()
        tags = [label] if label else []
    text = text[:1].upper() + text[1:].rstrip(" .;") + "."
    others = [(g, s) for g in groups for s in g["senses"][:4] if s is not sense and ordinary(s)]
    # Show another kind of word before a third shade of the same one.
    others.sort(key=lambda pair: pair[0]["senses"].index(pair[1]))
    regions = sorted(sense.get("regions") or [], key=lambda row: row["region"] != "UK")
    forms = [word, *result.get("inflections", [])]
    marks = ",".join("?" * len(forms))
    lines = examples(word, sense, guide, sentences)
    best, = reader.db.execute(f"SELECT max(zipf) FROM frequency WHERE word IN ({marks})", forms).fetchone()
    found = {
        "word": word,
        "sense": "" if guide else sense.get("id", ""),
        "shown": group.get("spelling") or result["word"],
        "closest": result["match"] == "correction",
        "kind": KINDS.get(group["pos"], group["pos"]),
        "ipa": next((row["ipa"] for row in regions if row["ipa"]), ""),
        "meaning": text,
        "example": next(iter(lines), ""),
        "others": [{"kind": KINDS.get(g["pos"], g["pos"]), "meaning": meaning(s), "sense": s.get("id", ""),
                    "example": next(iter(examples(word, s, None, [])), "")} for g, s in others[:5]],
        "recorded": any(row["recording"] for row in regions),
        "recordings": [row["recording"] for row in regions if row["recording"]],
        "facts": {
            "pos": group["pos"],
            "zipf": (best or 0) / 100,
            "tags": tags,
            "learners": bool(group.get("level") or any(row[0] == "simple" for row in extra)),
            "phrase": " " in word,
        },
    }
    if card:
        found["forms"] = list(dict.fromkeys([found["shown"], *forms]))
        found["sentences"] = lines[:1] + [line for line in lines[1:] if split(line, found["forms"])][:7]
        spare = [] if guide else spare_examples(sense, group["pos"], extra)
        found["spare"] = [line for line in spare if line not in lines and split(line, found["forms"])][:4]
        similar = [] if guide else alternatives(reader, word, group["pos"], sense, forms)
        found["compare"] = {"word": similar[0]["word"], "meaning": sentence_case(similar[0]["definition"])} \
            if similar else None
    return found


def frequency(reader, wanted):
    """Return {word: Zipf score} for the words that have one."""
    found = {}
    for start in range(0, len(wanted), 500):
        some = wanted[start:start + 500]
        marks = ",".join("?" * len(some))
        found.update(reader.db.execute(f"SELECT word, max(zipf) / 100.0 FROM frequency WHERE word IN ({marks}) GROUP BY word", some))
    return found


def drawback(facts):
    """Say why a word is not worth learning yet, or return an empty string."""
    tags = set(facts["tags"])
    if tags & OLD:
        return "old-fashioned"
    if tags & LOCAL:
        return "used only in some regions"
    if tags & SPECIALIST:
        return "a specialist word"
    if facts["phrase"]:
        return ""  # Phrases have no frequency. Being in the dictionary is the best sign.
    bar = RARE_OTHER
    if facts["pos"] in ("noun", "name"):
        bar = RARE_NOUN_FOR_LEARNERS if facts["learners"] else RARE_NOUN
    return "very rare" if facts["zipf"] < bar else ""


def advice(facts, times, chosen):
    """Return the note under a word. `times` counts this lookup too."""
    reason = drawback(facts)
    if not reason:
        return {"worth": True, "title": "Worth learning", "detail": "", "tap": False, "chosen": False}
    if chosen:
        return {"worth": True, "title": "Worth learning", "detail": "You chose it. Tap to undo.",
                "tap": True, "chosen": True}
    if times >= REPEATS:
        return {"worth": True, "title": "Worth learning", "detail": f"It is {reason}, but you keep meeting it.",
                "tap": False, "chosen": False}
    return {"worth": False, "title": f"Just look it up: {reason}", "detail": "Tap to learn it anyway.",
            "tap": True, "chosen": False}
