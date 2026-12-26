"""Notice when syncing or copying has quietly stopped, so the panel can say so.

A laptop that was closed for a week has not synced either, and that is fine. So this counts
only days on which the panel was opened and the job had still not been done since.
"""
import json
import time

from . import backup, offsite, store, sync

DAYS = 3
DAY = 24 * 3600


def synced():
    """Its time says when this laptop and the cloud last had the same words."""
    return store.folder() / "synced"


def moment(path):
    try:
        return path.stat().st_mtime
    except FileNotFoundError:
        return 0


def expected():
    """Return each job, and the time after which it should have been done again."""
    jobs = {}
    if store.cloud_file().exists():
        jobs["sync"] = moment(synced())
    with store.connect() as db:
        words = not sync.empty(db)
    if words:
        copies = backup.backups()
        jobs["backup"] = moment(copies[-1]) + DAY if copies else 0
        jobs["copy"] = moment(offsite.marker()) + offsite.WEEK
    return jobs


def trouble(now=None):
    """Note that the panel was opened. Return the first job that has stopped, or None."""
    now = time.time() if now is None else now
    path = store.folder() / "watch.json"
    try:
        before = json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        before = {}
    noted = {}
    for job, since in expected().items():
        noted[job] = [day for day in before.get(job, []) if day > since]
        today = time.localtime(now)[:3]
        if now > since and all(time.localtime(day)[:3] != today for day in noted[job]):
            noted[job].append(now)
    if noted != before:
        path.write_text(json.dumps(noted))
    return next((job for job, days in noted.items() if len(days) >= DAYS), None)
