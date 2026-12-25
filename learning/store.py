"""Your words: one SQLite file, kept outside the repository.

Every lookup is kept as its own row, so later steps can work from the full history.
"""
from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3
import time

VERSION = 2
# Looking at the same word again within this time is one visit, not a new one.
VISIT_GAP = 10 * 60
# A longer spelling this soon after a shorter one means the first was half-typed.
TYPING_GAP = 30

# One entry per version of the file. Never edit an old one: add the next.
# Each must be harmless to repeat, because two connections can arrive here together.
STEPS = (
    """
    CREATE TABLE IF NOT EXISTS lookups (
        id INTEGER PRIMARY KEY,
        word TEXT NOT NULL,          -- the dictionary entry, such as "run"
        query TEXT NOT NULL,         -- what was typed, such as "ran"
        looked_up INTEGER NOT NULL,  -- seconds since 1970
        source TEXT NOT NULL         -- "phone" or "lemma"
    );
    CREATE INDEX IF NOT EXISTS lookups_word ON lookups(word, looked_up);
    CREATE INDEX IF NOT EXISTS lookups_time ON lookups(looked_up);
    CREATE TABLE IF NOT EXISTS bookmarks (
        word TEXT PRIMARY KEY, sense_id TEXT, saved_at INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS wanted (
        word TEXT PRIMARY KEY, wanted_at INTEGER NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS answers (  -- every tap in Practise, kept for good
        id TEXT PRIMARY KEY,         -- made by the page, so sending twice saves once
        word TEXT NOT NULL,
        answer TEXT NOT NULL,        -- "learn", "skip", "drop", "got" or "not"
        front TEXT NOT NULL,         -- what was asked: "new", "word", "meaning", "gap" or "test"
        seconds INTEGER NOT NULL,    -- time spent on it
        answered_at INTEGER NOT NULL
    );
    CREATE INDEX IF NOT EXISTS answers_word ON answers(word, answered_at);
    CREATE INDEX IF NOT EXISTS answers_time ON answers(answered_at);
    CREATE TABLE IF NOT EXISTS cards (
        word TEXT PRIMARY KEY,
        entry TEXT NOT NULL,         -- the card's own copy of the meaning and sentences, as JSON
        learned_at INTEGER NOT NULL,
        timing TEXT NOT NULL,        -- what the review timing (fsrs) remembers, as JSON
        due INTEGER NOT NULL,
        misses INTEGER NOT NULL DEFAULT 0,
        turned INTEGER NOT NULL DEFAULT 0,  -- 1 once it asks for the word, not the meaning
        owned_at INTEGER             -- set when the word is owned and leaves practice
    );
    """,
)


def folder():
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(base) / "everyword"


def library():
    return folder() / "everyword.sqlite3"


@contextmanager
def connect():
    """Open the file, creating it if needed. Commit on success, undo on an error."""
    path = library()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        found = db.execute("PRAGMA user_version").fetchone()[0]
        if found > VERSION:
            raise RuntimeError("Your words were saved by a newer Everyword. Update this copy first.")
        for step in range(found, VERSION):
            db.executescript(f"BEGIN IMMEDIATE; {STEPS[step]} PRAGMA user_version={step + 1}; COMMIT;")
        yield db


def record(db, word, query, *, source="phone", now=None):
    """Save one lookup, replacing the half-typed word it grew out of."""
    now = int(time.time() if now is None else now)
    last = db.execute("SELECT id, query, looked_up, source FROM lookups ORDER BY id DESC LIMIT 1").fetchone()
    if last and last[3] == source and now - last[2] <= TYPING_GAP and query != last[1] and query.startswith(last[1]):
        db.execute("DELETE FROM lookups WHERE id=?", (last[0],))
    db.execute("INSERT INTO lookups(word, query, looked_up, source) VALUES (?,?,?,?)",
               (word, query, now, source))


def occasions(moments):
    """Count separate visits in a sorted list of times, so refreshing a page adds nothing."""
    count, previous = 0, None
    for moment in moments:
        if previous is None or moment - previous >= VISIT_GAP:
            count += 1
        previous = moment
    return count


def visits(db, word, *, including=None):
    """Count the separate occasions a word was looked up.

    `including` adds a lookup that is on screen but not saved yet.
    """
    moments = [row[0] for row in db.execute(
        "SELECT looked_up FROM lookups WHERE word=? ORDER BY looked_up", (word,))]
    return occasions(moments + ([] if including is None else [including]))


def recent(db, limit=12):
    return [word for word, in db.execute(
        "SELECT word FROM lookups GROUP BY word ORDER BY max(looked_up) DESC, max(id) DESC LIMIT ?", (limit,))]


def wanted(db, word):
    return db.execute("SELECT 1 FROM wanted WHERE word=?", (word,)).fetchone() is not None


def want(db, word, yes, *, now=None):
    if yes:
        db.execute("INSERT OR IGNORE INTO wanted VALUES (?,?)", (word, int(time.time() if now is None else now)))
    else:
        db.execute("DELETE FROM wanted WHERE word=?", (word,))
