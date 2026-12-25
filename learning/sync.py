"""Keep the laptop's file and the cloud's file the same.

The cloud's file is the main one. The laptop has a full copy, so the panel works
without the internet, and a list of its own changes that the cloud has not confirmed.
"""
from contextlib import closing
import json
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory

from . import backup, store

LIBRARY = "library"  # The setting that names a file, so an empty or older cloud never replaces your words.
OWN = {"changes", "received"}  # Not copied between the two files.


class Refused(RuntimeError):
    """The copy from the cloud was not used, because it could have lost words."""


def tables(db, schema="main"):
    return [name for name, in db.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type='table'") if name not in OWN]


def contents(data):
    """Return every saved row, to check that two copies hold the same."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(data)
        return {name: sorted(db.execute(f'SELECT * FROM "{name}"'), key=repr) for name in tables(db)}


def empty(db):
    """Say if there is nothing to lose here."""
    return not any(db.execute(f'SELECT 1 FROM "{name}" LIMIT 1').fetchone() for name in tables(db) if name != "settings")


def snapshot():
    with store.connect() as db:
        return db.serialize()


def rename():
    """Give this laptop's words a new name, before they replace what is in the cloud."""
    with store.connect() as db:
        db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (LIBRARY, secrets.randbits(60)))


# In the cloud

def receive(changes):
    """Make the laptop's changes, in order, each one once."""
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for key, name, details, moment in changes:
            if db.execute("INSERT OR IGNORE INTO received VALUES (?)", (key,)).rowcount:
                replay(db, name, details, moment)


def replace(data):
    """Put a laptop's whole file here. What was here before is kept beside the backups."""
    with TemporaryDirectory(dir=store.folder()) as folder:
        path = Path(folder) / "new.sqlite3"
        path.write_bytes(data)
        if not backup.healthy(path):
            raise ValueError("The file that arrived is damaged")
        with store.connect() as live:
            if not empty(live):
                backup.copy(store.library(), backup.folder() / "before-restore.sqlite3")
        with closing(sqlite3.connect(path)) as new, closing(sqlite3.connect(store.library(), timeout=10)) as live:
            if new.execute("PRAGMA user_version").fetchone()[0] != store.VERSION:
                raise ValueError("The file that arrived is from another version of Everyword")
            with new:
                # These are in the file already, so they must not be made again.
                new.execute("INSERT OR IGNORE INTO received SELECT id FROM changes")
                new.execute("DELETE FROM changes")
            new.backup(live)


# On the laptop

def replay(db, name, details, moment):
    positional, named = json.loads(details)
    store.SHARED[name](db, *positional, now=moment, **named)


def waiting():
    with store.connect() as db:
        return db.execute("SELECT id, name, details, changed_at FROM changes ORDER BY rowid").fetchall()


def adopt(data, *, joining=False):
    """Use the cloud's file here, then add back the changes it does not have yet."""
    with TemporaryDirectory(dir=store.folder()) as folder:
        path = Path(folder) / "cloud.sqlite3"
        path.write_bytes(data)
        if not backup.healthy(path):
            raise Refused("The copy from the cloud arrived damaged")
        with store.connect() as db:
            db.execute("ATTACH ? AS cloud", (str(path),))
            version, = db.execute("PRAGMA cloud.user_version").fetchone()
            if version != store.VERSION:
                raise Refused("The cloud has a newer Everyword. Run: everyword update" if version > store.VERSION
                              else "The cloud is still being updated")
            db.execute("BEGIN IMMEDIATE")
            if not joining:
                names = [db.execute(f"SELECT value FROM {side}.settings WHERE name=?", (LIBRARY,)).fetchone()
                         for side in ("main", "cloud")]
                answers = [db.execute(f"SELECT count(*) FROM {side}.answers").fetchone() for side in ("main", "cloud")]
                if names[0] != names[1] or answers[1] < answers[0]:  # Answers are never deleted.
                    raise Refused("The cloud has lost some of your words. They are safe on this laptop. "
                                  "To send them again: everyword cloud --keep laptop")
            for name in tables(db):
                db.execute(f'DELETE FROM main."{name}"')
                db.execute(f'INSERT INTO main."{name}" SELECT * FROM cloud."{name}"')
            db.execute("DELETE FROM changes WHERE id IN (SELECT id FROM cloud.received)")
            for name, details, moment in db.execute(
                    "SELECT name, details, changed_at FROM changes ORDER BY rowid").fetchall():
                replay(db, name, details, moment)
