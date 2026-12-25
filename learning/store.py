"""Your words: one SQLite file, kept outside the repository.

Every lookup is kept as its own row, so later steps can work from the full history.
"""
from contextlib import closing, contextmanager
from functools import wraps
import json
import os
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

VERSION = 4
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
        source TEXT NOT NULL         -- "phone", "laptop" or "lemma"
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
    """
    CREATE TABLE IF NOT EXISTS spellings (  -- how a bookmark is written, when not in small letters
        word TEXT PRIMARY KEY, spelling TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS readings (   -- the meaning a sentence pointed to. The sentence is not kept
        word TEXT PRIMARY KEY, sense_id TEXT NOT NULL, read_at INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS removed (    -- so the Lemma copy does not bring back what was removed here
        kind TEXT NOT NULL,          -- "lookup" or "bookmark"
        word TEXT NOT NULL,          -- "" means every word
        removed_at INTEGER NOT NULL,
        PRIMARY KEY (kind, word)
    );
    CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
    """,
    """
    CREATE TABLE IF NOT EXISTS changes (    -- on the laptop: what the cloud has not confirmed yet
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,          -- the function below that made the change
        details TEXT NOT NULL,       -- what it was given, as JSON
        changed_at INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS received (   -- in the cloud: changes already made, so sending twice saves once
        id TEXT PRIMARY KEY
    );
    """,
)
SHARED = {}  # The changes a laptop can send to the cloud, by name.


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


def cloud_file():
    """Where this laptop keeps the cloud's address and key. It exists only while the cloud is in use."""
    return folder() / "cloud.json"


def shared(change):
    """Mark a change that the laptop also sends to the cloud. It waits in the file until the cloud has it."""
    SHARED[change.__name__] = change

    @wraps(change)
    def make(db, *details, now=None, **named):
        now = int(time.time() if now is None else now)
        change(db, *details, now=now, **named)
        if cloud_file().exists():
            db.execute("INSERT INTO changes VALUES (?,?,?,?)",
                       (uuid4().hex, change.__name__, json.dumps([details, named]), now))
    return make


@shared
def record(db, word, query, *, source="phone", now):
    """Save one lookup, replacing the half-typed word it grew out of.

    The phone looks words up while you type. The laptop waits for Enter, so nothing there is half-typed.
    """
    last = db.execute("SELECT id, query, looked_up, source FROM lookups ORDER BY id DESC LIMIT 1").fetchone()
    if source == "phone" and last and last[3] == source and now - last[2] <= TYPING_GAP and query != last[1] and query.startswith(last[1]):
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


def recent(db, limit=8):
    return [word for word, in db.execute(
        "SELECT word FROM lookups GROUP BY word ORDER BY max(looked_up) DESC, max(id) DESC LIMIT ?", (limit,))]


def wanted(db, word):
    return db.execute("SELECT 1 FROM wanted WHERE word=?", (word,)).fetchone() is not None


@shared
def want(db, word, yes, *, now):
    if yes:
        db.execute("INSERT OR IGNORE INTO wanted VALUES (?,?)", (word, now))
    else:
        db.execute("DELETE FROM wanted WHERE word=?", (word,))


@shared
def forget(db, word=None, *, now):
    """Remove one word from the history, or every word. Bookmarks and cards stay.

    Lookups made after `now` stay too: this can reach the cloud long after it was asked for.
    """
    chosen, values = ("", ()) if word is None else (" AND word=?", (word,))
    db.execute(f"DELETE FROM lookups WHERE looked_up <= ?{chosen}", (now, *values))
    db.execute(f"DELETE FROM readings WHERE read_at <= ?{chosen}", (now, *values))
    note_removal(db, "lookup", word or "", now)


@shared
def note_reading(db, word, sense, *, now):
    """Remember which meaning a sentence pointed to, for the word's flashcard."""
    db.execute("INSERT OR REPLACE INTO readings VALUES (?,?,?)", (word, sense, now))


def note_removal(db, kind, word, now):
    db.execute("INSERT OR REPLACE INTO removed VALUES (?,?,?)", (kind, word, now))


def removals(db, kind):
    """Return a check: was this word removed after this moment?"""
    found = dict(db.execute("SELECT word, removed_at FROM removed WHERE kind=?", (kind,)))
    return lambda word, moment: moment <= max(found.get(word, -1), found.get("", -1))


def bookmarks(db):
    """Return (spelling, sense ID or None) for each bookmark, newest first."""
    return db.execute("""SELECT coalesce(s.spelling, b.word), nullif(b.sense_id, '')
        FROM bookmarks b LEFT JOIN spellings s ON s.word = b.word
        ORDER BY b.saved_at DESC, b.rowid DESC""").fetchall()


def bookmarked(db, word):
    return db.execute("SELECT 1 FROM bookmarks WHERE word=?", (word,)).fetchone() is not None


@shared
def bookmark(db, word, sense=None, spelling=None, *, now):
    """Bookmark a word. One that is already there keeps its meaning."""
    db.execute("INSERT OR IGNORE INTO bookmarks VALUES (?,?,?)", (word, sense, now))
    if spelling and spelling != word:
        db.execute("INSERT OR IGNORE INTO spellings SELECT word, ? FROM bookmarks WHERE word=? AND sense_id IS ?",
                   (spelling, word, sense))


@shared
def remove_bookmark(db, word, *, now):
    db.execute("DELETE FROM bookmarks WHERE word=? AND saved_at <= ?", (word, now))
    db.execute("DELETE FROM spellings WHERE word NOT IN (SELECT word FROM bookmarks)")
    note_removal(db, "bookmark", word, now)


def setting(db, name, default):
    row = db.execute("SELECT value FROM settings WHERE name=?", (name,)).fetchone()
    return row[0] if row else default


@shared
def change_setting(db, name, value, *, now):
    db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (name, value))
