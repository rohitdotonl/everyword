"""Copy words from Lemma. Its file is opened read-only and never changed."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3

from . import store


def library():
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(base) / "omarchy-dictionary/library.sqlite3"


def read(path):
    """Return (query, seconds) lookups and (word, sense ID, seconds, spelling) bookmarks."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        lookups, bookmarks = [], []
        if "history" in tables:
            lookups = db.execute("SELECT query, looked_up / 1000000000 FROM history ORDER BY looked_up").fetchall()
        if {"saved", "saved_readings"} <= tables:
            bookmarks = db.execute("""SELECT s.word, r.sense_id, s.saved_at / 1000000000, r.spelling
                FROM saved s LEFT JOIN saved_readings r ON r.word = s.word""").fetchall()
        elif "saved" in tables:
            bookmarks = db.execute("SELECT word, NULL, saved_at / 1000000000, NULL FROM saved").fetchall()
    return lookups, bookmarks


def copy(db, resolve, path=None):
    """Add what is new and return how many lookups were added.

    Safe to repeat: Lemma keeps one time per word, and each time is copied once.
    What you removed in Everyword stays removed, unless you look it up or save it in Lemma again.
    `resolve` turns a typed word into its dictionary entry, or None.
    """
    path = path or library()
    if not path.is_file():
        return 0
    lookups, bookmarks = read(path)
    known = set(db.execute("SELECT query, looked_up FROM lookups WHERE source='lemma'"))
    # Finding the entries takes a while the first time, so do it before anything here is locked.
    found = [(resolve(query) or query, query, moment) for query, moment in lookups if (query, moment) not in known]
    removed = store.removals(db, "lookup")
    found = [row for row in found if not removed(row[0], row[2])]
    for word, query, moment in found:
        store.record(db, word, query, source="lemma", now=moment)
    removed = store.removals(db, "bookmark")
    for word, sense, moment, spelling in bookmarks:
        if not removed(word, moment):
            store.bookmark(db, word, sense, spelling, now=moment)
    return len(found)
