"""Practise: which card comes next, and what an answer changes.

Nothing here remembers a session. Each answer is saved at once and the next card is
worked out from the file, so the page can be closed at any moment.
"""
from datetime import datetime, timedelta, timezone
import json
import time

from . import store, words
from .fsrs import Card, Rating, Scheduler, State

NEW_A_DAY = 5
RETURN_AFTER = 3        # lookups that bring back a skipped or dropped word
HARD = 4                # misses before a card is shown differently, and may be dropped
FULL = 9 * 60           # this many seconds of reviews fill a 10-minute session
NIGHT = 4 * 3600        # a practice day ends at 4 in the morning, not at midnight
DAY = 24 * 3600
AHEAD = 10 * 60         # a word just learned or missed may come back this much early
COMMON = 3              # Zipf scale: words you could use yourself, so they turn around
TOO_COMMON = 4.5        # a reader most likely knows these, so they are offered last
TURN_AT = 7             # days a word must be likely to stick before it turns around
TEST_AFTER = 90 * DAY
TEST_AT = 21            # days a word must be likely to stick before it is tested
REST = 14 * DAY         # the least time between a review and the test

# A new or missed word is asked once more in the same session. Then FSRS picks the days.
TIMING = Scheduler(learning_steps=[timedelta(minutes=1)], relearning_steps=[timedelta(minutes=1)])
FRONTS = {"new", "word", "meaning", "gap", "test"}
FIELDS = "word, entry, learned_at, timing, due, misses, turned"


def moment(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc)


def day_start(now):
    """Return when the current practice day began, in this laptop's time zone."""
    night = datetime.fromtimestamp(now - NIGHT).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((night + timedelta(seconds=NIGHT)).timestamp())


def read(row):
    word, entry, learned_at, timing, due, misses, turned = row
    return {"word": word, "entry": json.loads(entry), "learned_at": learned_at, "timing": Card.from_json(timing),
            "due": due, "misses": misses, "turned": turned}


def load(db, word):
    row = db.execute(f"SELECT {FIELDS} FROM cards WHERE word=? AND owned_at IS NULL", (word,)).fetchone()
    return read(row) if row else None


def owned(db):
    return db.execute("SELECT count(*) FROM cards WHERE owned_at IS NOT NULL").fetchone()[0]


def stage(db, word):
    """Say if a word is being learned, is owned, or is neither ("")."""
    row = db.execute("SELECT owned_at FROM cards WHERE word=?", (word,)).fetchone()
    return "" if not row else "learning" if row[0] is None else "owned"


# Choosing the next card

def next_review(db, now, last):
    """Pick a review, or None. Never the card just answered: that would test nothing."""
    today_ends = day_start(now) + DAY
    short, days = [], []
    for row in db.execute(f"SELECT {FIELDS} FROM cards WHERE owned_at IS NULL AND due < ? AND word != ? ORDER BY due",
                          (today_ends, last)):
        card = read(row)
        (days if card["timing"].state == State.Review else short).append(card)
    if short and short[0]["due"] <= now:
        return short[0]
    if days:
        # After a break, first save the words that are still remembered.
        return max(days, key=lambda card: TIMING.get_card_retrievability(card["timing"], moment(now)))
    return None


def next_repeat(db, now, last):
    """Pick a word learned or missed moments ago, when nothing else is left."""
    for row in db.execute(f"SELECT {FIELDS} FROM cards WHERE owned_at IS NULL AND due <= ? AND word != ? ORDER BY due",
                          (now + AHEAD, last)):
        card = read(row)
        if card["timing"].state != State.Review:
            return card
    return None


def offers_left(db, now):
    """Count the new words still allowed today. Days that were missed add nothing."""
    today = day_start(now)
    offered, = db.execute("SELECT count(*) FROM answers WHERE front='new' AND answered_at >= ?", (today,)).fetchone()
    reviewed, = db.execute("SELECT total(seconds) FROM answers WHERE front!='new' AND answered_at >= ?",
                           (today,)).fetchone()
    return 0 if reviewed >= FULL else max(0, NEW_A_DAY - offered)


def candidates(db, frequency):
    """Yield (word, chosen meaning, visits, tapped to learn), the best first.

    Bookmarks lead, then words looked up more than once, then the most useful of the rest.
    The chosen meaning is the bookmarked one, or else the one your last sentence pointed to.
    `frequency` gives the Zipf score of each word in a list.
    """
    history = {}
    for word, at in db.execute("SELECT word, looked_up FROM lookups ORDER BY looked_up"):
        history.setdefault(word, []).append(at)
    bookmarks = {word: (sense or "", at) for word, sense, at in
                 db.execute("SELECT word, sense_id, saved_at FROM bookmarks")}
    wanted = dict(db.execute("SELECT word, wanted_at FROM wanted"))
    readings = dict(db.execute("SELECT word, sense_id FROM readings"))
    refused = dict(db.execute("SELECT word, max(answered_at) FROM answers WHERE answer IN ('skip', 'drop') GROUP BY word"))
    known = {word for word, in db.execute("SELECT word FROM cards")}
    found = []
    for word in (history.keys() | bookmarks.keys() | wanted.keys()) - known:
        moments, no = history.get(word, []), refused.get(word)
        sense, saved = bookmarks.get(word, ("", None))
        tapped = word in wanted
        if no is not None:
            moments = [at for at in moments if at > no]
            tapped = tapped and wanted[word] > no
            saved = saved if saved and saved > no else None
            if store.occasions(moments) < RETURN_AFTER and not tapped and not saved:
                continue
        found.append((word, sense or readings.get(word, ""), store.occasions(moments), tapped, saved is not None))
    scores = frequency([row[0] for row in found])

    def order(row):
        word, _, visits, tapped, saved = row
        score = scores.get(word, 0)
        return (not saved, not tapped, visits < 2, -visits, score > TOO_COMMON, -score, word)

    for word, sense, visits, tapped, saved in sorted(found, key=order):
        yield word, sense, visits, tapped or saved


def next_offer(db, now, dictionary):
    if not offers_left(db, now):
        return None
    seen = {word for word, in db.execute("SELECT word FROM cards")}
    for word, sense, visits, chosen in candidates(db, dictionary.frequency):
        entry = dictionary.entry(word, sense)
        # A Lemma bookmark can be a form, such as "ran", of a word that is already a card.
        if entry.get("word") and entry["word"] not in seen and words.advice(entry["facts"], visits, chosen)["worth"]:
            return entry | {"asked": word}
    return None


def following(db, dictionary, *, last="", now=None):
    """Return what the Practise screen shows next."""
    now = int(time.time() if now is None else now)
    if card := next_review(db, now, last):
        return question(card, now)
    if entry := next_offer(db, now, dictionary):
        return {"type": "new", "front": "new", **entry}
    if card := next_repeat(db, now, last):
        return question(card, now)
    return {"type": "done", "owned": owned(db),
            "empty": not db.execute("SELECT 1 FROM cards UNION ALL SELECT 1 FROM answers LIMIT 1").fetchone()}


# What a card shows

def new_entry(found):
    """Keep a copy of the meaning, and set every second sentence aside for the 90-day test."""
    keep = ("word", "sense", "shown", "kind", "ipa", "meaning", "example", "others", "recorded", "forms", "compare")
    lines = found["sentences"]
    return {**{name: found[name] for name in keep}, "zipf": found["facts"]["zipf"],
            "sentences": lines[::2], "unseen": lines[1::2] + found["spare"]}


def cut(sentence, forms, hint=False):
    parts = words.split(sentence, forms)
    if not parts:
        return None
    before, word, after = parts
    return {"before": before, "word": word[0] + "____" if hint else word, "after": after}


def question(card, now):
    """Turn a card into a question. The answer is sent along, and the page hides it."""
    entry, timing = card["entry"], card["timing"]
    front, cue = "word", None
    settled = timing.state == State.Review
    hard = card["misses"] >= HARD
    example = entry["example"]
    if hard and len(entry["sentences"]) > 1:
        example = entry["sentences"][1 + (card["misses"] // HARD - 1) % (len(entry["sentences"]) - 1)]
    if settled and now - card["learned_at"] >= TEST_AFTER and timing.stability >= TEST_AT:
        front = "test"
        cue = next(filter(None, (cut(line, entry["forms"]) for line in entry["unseen"])), None)
    elif card["turned"]:
        front = "meaning"
        # Take turns between the meaning and a sentence with a gap.
        if timing.last_review and timing.last_review.toordinal() % 2 and (cue := cut(example, entry["forms"], True)):
            front = "gap"
        else:
            cue = {"text": words.whole(entry["forms"]).sub("____", entry["meaning"])}
    shown = {name: entry[name] for name in ("word", "sense", "shown", "kind", "ipa", "meaning", "others", "recorded")}
    return {"type": "review", "front": front, "cue": cue, **shown,
            "example": example, "compare": entry["compare"] if hard else None,
            "drop": hard and card["misses"] % HARD == 0}


# Saving an answer

def answer(db, dictionary, key, word, choice, *, front="word", sense="", seconds=0, now=None):
    """Save one tap and return True. Sending the same `key` again changes nothing."""
    now = int(time.time() if now is None else now)
    if choice not in ("learn", "skip", "drop", "got", "not") or front not in FRONTS or not (key and word):
        return False
    if db.execute("SELECT 1 FROM answers WHERE id=?", (key,)).fetchone():
        return True
    db.execute("INSERT INTO answers VALUES (?,?,?,?,?,?)", (key, word, choice, front, seconds, now))
    if choice == "learn":
        learn(db, dictionary, word, sense, now)
    elif choice == "drop":
        db.execute("DELETE FROM cards WHERE word=? AND owned_at IS NULL", (word,))
    elif choice in ("got", "not") and (card := load(db, word)):
        review(db, card, choice == "got", front, now)
    return True


def learn(db, dictionary, word, sense, now):
    found = dictionary.card(word, sense)
    if not found.get("word"):
        return
    entry = new_entry(found)
    due = now + int(TIMING.learning_steps[0].total_seconds())
    db.execute("INSERT OR IGNORE INTO cards(word, entry, learned_at, timing, due) VALUES (?,?,?,?,?)",
               (entry["word"], json.dumps(entry, ensure_ascii=False), now,
                Card(card_id=now, due=moment(due)).to_json(), due))


def review(db, card, got, front, now):
    entry, misses, turned, owned_at = card["entry"], card["misses"], card["turned"], None
    last = card["timing"].last_review
    # An answer kept on the phone can arrive after a later one.
    at = max(moment(now), last) if last else moment(now)
    timing, _ = TIMING.review_card(card["timing"], Rating.Good if got else Rating.Again, at)
    due = int(timing.due.timestamp())
    if got:
        if front == "test":
            owned_at = now
        if timing.state == State.Review:
            if timing.stability >= TURN_AT and entry["zipf"] >= COMMON:
                turned = 1
            # Do not let a long gap push the test far beyond 90 days.
            due = min(due, max(card["learned_at"] + TEST_AFTER, now + REST))
    else:
        misses += 1
        if misses % HARD == 0:
            turned = 0  # Back to the easier question.
        if front == "test":
            # That sentence is no longer new.
            used = next((line for line in entry["unseen"] if cut(line, entry["forms"])), None)
            if used:
                entry["unseen"].remove(used)
                entry["sentences"].append(used)
    db.execute("UPDATE cards SET entry=?, timing=?, due=?, misses=?, turned=?, owned_at=? WHERE word=?",
               (json.dumps(entry, ensure_ascii=False), timing.to_json(), due, misses, turned, owned_at, card["word"]))


def change_meaning(db, dictionary, word, sense):
    """Give a card another meaning of the same word. Its timing stays."""
    if not load(db, word):
        return False
    entry = new_entry(dictionary.card(word, sense))
    db.execute("UPDATE cards SET entry=? WHERE word=?", (json.dumps(entry, ensure_ascii=False), word))
    return True
