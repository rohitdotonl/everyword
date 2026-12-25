"""Your words: one SQLite file, kept outside the repository.

Every lookup is kept as its own row, so later steps can work from the full history.
"""
from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3
import time

VERSION = 1
# Looking at the same word again within this time is one visit, not a new one.
VISIT_GAP = 10 * 60
# A longer spelling this soon after a shorter one means the first was half-typed.
TYPING_GAP = 30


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
        if found < VERSION:
            db.executescript(f"""
                BEGIN IMMEDIATE;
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
                PRAGMA user_version={VERSION};
                COMMIT;
            """)
        yield db


def record(db, word, query, *, source="phone", now=None):
    """Save one lookup, replacing the half-typed word it grew out of."""
    now = int(time.time() if now is None else now)
    last = db.execute("SELECT id, query, looked_up, source FROM lookups ORDER BY id DESC LIMIT 1").fetchone()
    if last and last[3] == source and now - last[2] <= TYPING_GAP and query != last[1] and query.startswith(last[1]):
        db.execute("DELETE FROM lookups WHERE id=?", (last[0],))
    db.execute("INSERT INTO lookups(word, query, looked_up, source) VALUES (?,?,?,?)",
               (word, query, now, source))


def visits(db, word, *, including=None):
    """Count separate occasions, so refreshing a page does not make a word look needed.

    `including` adds a lookup that is on screen but not saved yet.
    """
    moments = [row[0] for row in db.execute(
        "SELECT looked_up FROM lookups WHERE word=? ORDER BY looked_up", (word,))]
    if including is not None:
        moments.append(including)
    count, previous = 0, None
    for moment in moments:
        if previous is None or moment - previous >= VISIT_GAP:
            count += 1
        previous = moment
    return count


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
