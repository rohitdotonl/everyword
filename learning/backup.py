"""Daily copies of your words, and a way to put one back."""
from contextlib import closing
from datetime import date
import os
from pathlib import Path
import shutil
import sqlite3

from . import store

DAILY = 30
MONTHLY = 24


def folder():
    return store.folder() / "backups"


def healthy(path):
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            return (db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                    and db.execute("SELECT count(*) FROM lookups").fetchone() is not None)
    except sqlite3.Error:
        return False


def copy(source, target):
    """Copy a live database safely, check the copy, then give it its real name."""
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    part.unlink(missing_ok=True)
    part.touch(mode=0o600)
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as old, \
            closing(sqlite3.connect(part)) as new:
        old.backup(new)
    if not healthy(part):
        part.unlink()
        raise RuntimeError(f"The copy of {source} is damaged, so it was not kept")
    os.replace(part, target)


def backups():
    return sorted(folder().glob("????-??-??.sqlite3"))


def daily(today=None):
    """Make today's copy unless it exists. Keep 30 days, then one a month for two years."""
    target = folder() / f"{today or date.today()}.sqlite3"
    if target.exists() or not store.library().is_file():
        return None
    copy(store.library(), target)
    older = backups()[:-DAILY]
    first = {}
    for path in older:
        first.setdefault(path.name[:7], path)
    keep = set(list(first.values())[-MONTHLY:])
    for path in older:
        if path not in keep:
            path.unlink()
    return target


def restore(name=None, source=None):
    """Replace your words with a backup, the newest by default, or with another file. Stop the server first."""
    if not source:
        choices = backups()
        source = folder() / f"{name}.sqlite3" if name else (choices[-1] if choices else None)
        if source not in choices:
            raise SystemExit("No such backup. Available: " + (", ".join(p.stem for p in choices) or "none yet"))
    if not healthy(source):
        raise SystemExit(f"{source} is damaged. Choose an older one.")
    current = store.library()
    if current.exists():
        # A plain file copy also works when the current file is damaged.
        shutil.copy2(current, folder() / "before-restore.sqlite3")
    for extra in ("-journal", "-wal", "-shm"):
        current.with_name(current.name + extra).unlink(missing_ok=True)
    copy(source, current)
    return source
