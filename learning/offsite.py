"""A weekly copy of your words, outside this laptop and the cloud.

It goes to a second private repository on GitHub, with GitHub's own command, which is
already signed in here. Each copy is a new file, so a bad copy never replaces a good one.
"""
import base64
from datetime import date
import fcntl
import gzip
import json
import shutil
import subprocess
import time

from . import backup, store, sync

REPOSITORY = "everyword-words"
WEEK = 7 * 24 * 3600


class Failed(RuntimeError):
    pass


def gh(*command, data=None):
    if not shutil.which("gh"):
        raise Failed("GitHub's command, gh, is not on this laptop")
    try:
        done = subprocess.run(["gh", *command], input=data, stdin=None if data else subprocess.DEVNULL,
                              capture_output=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Failed(f"GitHub did not answer: {error}") from error
    if done.returncode:
        reason = " ".join(done.stderr.decode(errors="replace").split())
        raise Failed(f"GitHub said: {reason or 'no reason'}")
    return done.stdout


def ask(path, field):
    """Return one field, or None when there is nothing at that address."""
    try:
        return gh("api", path, "--jq", field).decode().strip()
    except Failed as error:
        if "HTTP 404" in str(error):
            return None
        raise


def repository(create=False):
    """Find the private repository. Never use one that others can see."""
    path = f"repos/{ask('user', '.login')}/{REPOSITORY}"
    private = ask(path, ".private")
    if private is None:
        if not create:
            raise Failed(f"There is no {REPOSITORY} repository in your GitHub account")
        gh("api", "user/repos", "-f", f"name={REPOSITORY}", "-F", "private=true",
           "-f", "description=Weekly copies of my Everyword words. Made by Everyword. Keep this private.")
        private = ask(path, ".private")
    if private != "true":
        raise Failed(f"The repository {REPOSITORY} is not private, so your words were not sent")
    return path


def read(path, name):
    return gh("api", "-H", "Accept: application/vnd.github.raw", f"{path}/contents/{name}")


def marker():
    """Its time says when the last copy was made."""
    return store.folder() / "copied"


def copy(today=None):
    """Send a copy now, and read it back. Return its name, or None when there are no words yet."""
    with store.connect() as db:
        if sync.empty(db):
            return None
        data = gzip.compress(db.serialize(), mtime=0)
    name = f"{today or date.today()}.sqlite3.gz"
    path = repository(create=True)
    body = {"message": f"Words on {name[:10]}", "content": base64.b64encode(data).decode()}
    if there := ask(f"{path}/contents/{name}", ".sha"):
        body["sha"] = there
    gh("api", "-X", "PUT", f"{path}/contents/{name}", "--input", "-", "--silent", data=json.dumps(body).encode())
    if read(path, name) != data:
        raise Failed("The copy on GitHub is not the same as the one here")
    marker().write_text(name)
    return name


def copy_if_due():
    """Send a copy when the last one is a week old. One at a time: the installer and the service can both ask."""
    path = store.folder() / "copying"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # The second one waits here, and then finds that nothing is due.
        return copy() if due() else None


def due():
    try:
        return time.time() - marker().stat().st_mtime > WEEK
    except FileNotFoundError:
        return True


def weekly():
    """For the service. If it fails, the next hour tries again."""
    try:
        return copy_if_due()
    except Exception as error:  # This must never stop the sync or the phone page.
        print(f"Everyword weekly copy: {error}", flush=True)
    return None


def fetch():
    """Bring the newest copy here. Return the file, ready to be restored."""
    path = repository()
    names = sorted(name for name in (ask(f"{path}/contents", ".[].name") or "").split() if name.endswith(".sqlite3.gz"))
    if not names:
        raise Failed("There is no copy on GitHub yet")
    target = backup.folder() / "from-github.sqlite3"
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        data = gzip.decompress(read(path, names[-1]))
    except (OSError, EOFError) as error:
        raise Failed(f"{names[-1]} on GitHub is damaged") from error
    target.touch(mode=0o600)
    target.write_bytes(data)
    return names[-1][:10], target
