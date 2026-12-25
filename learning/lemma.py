"""Copy words from Lemma. Its file is opened read-only and never changed."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3


def library():
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(base) / "omarchy-dictionary/library.sqlite3"


def read(path):
    """Return (query, seconds) lookups and (word, sense ID, seconds) bookmarks."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        lookups, bookmarks = [], []
        if "history" in tables:
            lookups = db.execute("SELECT query, looked_up / 1000000000 FROM history ORDER BY looked_up").fetchall()
        if {"saved", "saved_readings"} <= tables:
            bookmarks = db.execute("""SELECT s.word, r.sense_id, s.saved_at / 1000000000
                FROM saved s LEFT JOIN saved_readings r ON r.word = s.word""").fetchall()
        elif "saved" in tables:
            bookmarks = db.execute("SELECT word, NULL, saved_at / 1000000000 FROM saved").fetchall()
    return lookups, bookmarks


def copy(db, resolve, path=None):
    """Add what is new and return how many lookups were added.

    Safe to repeat: Lemma keeps one time per word, and each time is copied once.
    `resolve` turns a typed word into its dictionary entry, or None.
    """
    path = path or library()
    if not path.is_file():
        return 0
    lookups, bookmarks = read(path)
    added = 0
    known = set(db.execute("SELECT query, looked_up FROM lookups WHERE source='lemma'"))
    for query, moment in lookups:
        if (query, moment) not in known:
            db.execute("INSERT INTO lookups(word, query, looked_up, source) VALUES (?,?,?,'lemma')",
                       (resolve(query) or query, query, moment))
            added += 1
    db.executemany("INSERT OR IGNORE INTO bookmarks(word, sense_id, saved_at) VALUES (?,?,?)", bookmarks)
    return added
