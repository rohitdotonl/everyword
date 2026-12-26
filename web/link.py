"""The laptop's side of the cloud: send its changes, fetch the newest copy, and move in or out."""
import gzip
import json
import os
from http.client import HTTPException
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from learning import backup, store, sync, watch
from lexcore import data_path

from .cloud import DICTIONARY, checksum

EVERY = 60    # seconds between checks for words from the phone
GLANCE = 3    # seconds between checks for words from the panel, which are sent at once
BATCH = 500
PART = 8 * 1024 * 1024


class Unreachable(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    """The key must never follow a redirect to another address."""

    def redirect_request(self, *args):
        return None


class Cloud:
    def __init__(self, address, key):
        self.address, self.key, self.tag = address.rstrip("/"), key, None

    @classmethod
    def saved(cls):
        """Return the cloud this laptop uses, or None."""
        try:
            return cls(**json.loads(store.cloud_file().read_text()))
        except FileNotFoundError:
            return None

    def remember(self):
        path = store.cloud_file()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.unlink(missing_ok=True)
        with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            json.dump({"address": self.address, "key": self.key}, file)
        part.replace(path)

    def call(self, method, name, body=None, *, headers=(), timeout=15):
        request = Request(f"{self.address}/sync/{name}", body, dict(headers, Authorization=f"Bearer {self.key}"),
                          method=method)
        try:
            with build_opener(NoRedirect).open(request, timeout=timeout) as answer:
                return answer.headers, answer.read()
        except HTTPError as error:
            with error:
                if error.code == 304:
                    return error.headers, None
                if error.code == 401:
                    raise Unreachable("The cloud does not accept this laptop's key") from None
                try:
                    reason = json.loads(error.read())["error"]
                except (ValueError, KeyError, TypeError, OSError):
                    reason = f"error {error.code}"
            raise Unreachable(f"The cloud could not do it: {reason}") from None
        except (URLError, OSError, HTTPException) as error:
            raise Unreachable(f"Can't reach the cloud: {getattr(error, 'reason', error)}") from None

    def hello(self):
        try:
            return json.loads(self.call("GET", "hello")[1])
        except ValueError:
            raise Unreachable("That address is not Everyword") from None

    def sign_in(self, practise=False):
        """Return an address that signs a browser in, once."""
        code = json.loads(self.call("POST", "code", b"", timeout=6)[1])["code"]
        return f"{self.address}/in{'?to=practise' if practise else ''}#{code}"

    def send(self):
        changes = sync.waiting()
        for start in range(0, len(changes), BATCH):
            self.call("POST", "changes", json.dumps(changes[start:start + BATCH]).encode())
        return len(changes)

    def fetch(self):
        """Return the cloud's file, or None when it is the one fetched last time."""
        headers, data = self.call("GET", "library", headers={"If-None-Match": self.tag} if self.tag else {}, timeout=60)
        self.tag, fresh = headers.get("ETag") or self.tag, data is not None
        return gzip.decompress(data) if fresh else None

    def send_dictionary(self, tell=lambda done: None):
        """Send the dictionary files the cloud does not have. After a break it goes on where it stopped."""
        files = [Path(data_path()) / name for name in DICTIONARY]
        sums = {path.name: checksum(path) for path in files if path.is_file()}
        there = json.loads(self.call("GET", "dictionary", timeout=120)[1])
        missing = [path for path in files if path.name in sums and there.get(path.name) != sums[path.name]]
        total, done = sum(path.stat().st_size for path in missing) or 1, 0

        def put(name, start, part):
            for wait in (1, 5, 20, None):
                try:
                    return json.loads(self.call("PUT", f"dictionary/{name}", part, headers={"X-Start": str(start)},
                                                timeout=300)[1])["size"]
                except Unreachable:
                    if wait is None:
                        raise
                    time.sleep(wait)

        for path in missing:
            size = path.stat().st_size
            with path.open("rb") as file:
                at = put(path.name, 0, b"")  # Asks how much is there already.
                if at > size:
                    at = 0
                while at < size:
                    file.seek(at)
                    at = put(path.name, at, file.read(PART))
                    tell((done + at) / total)
            done += size
        self.call("POST", "dictionary", json.dumps({
            "sums": sums, "times": {path.name: path.stat().st_mtime_ns for path in files if path.name in sums},
        }).encode(), timeout=300)

    def sync(self):
        """Send what is waiting, then use the newest copy."""
        self.send()
        try:
            if data := self.fetch():
                sync.adopt(data)
        except Exception:
            self.tag = None  # Not used, so ask for it again.
            raise
        watch.synced().touch()

    def give(self):
        """Replace the cloud's words with this laptop's, and prove that every row arrived."""
        sync.rename()
        data = sync.snapshot()
        self.call("PUT", "library", gzip.compress(data), timeout=120)
        self.tag = None
        if sync.contents(self.fetch()) != sync.contents(data):
            raise Unreachable("The copy in the cloud is not the same as the one here")


def move_in(cloud, keep=None):
    """Start using the cloud. Return "laptop" or "cloud": whose words are now in both places.

    The laptop's page must be off. If anything fails, the laptop goes on alone as before.
    """
    there = cloud.hello()
    if not there["ready"]:
        raise SystemExit("The cloud does not have the dictionary yet. Run: everyword cloud")
    if there["version"] != store.VERSION:
        raise SystemExit("The cloud and this laptop have different versions. Run: everyword update")
    with store.connect() as db:
        nothing_here = sync.empty(db)
    if not there["empty"] and not nothing_here and keep is None:
        raise SystemExit("Both the cloud and this laptop have words already. Choose which to keep:\n"
                         "  everyword cloud --keep cloud\n  everyword cloud --keep laptop\n"
                         "The others are kept in a backup.")
    if there["empty"]:
        keep = "laptop"
    elif nothing_here:
        keep = "cloud"
    backup.copy(store.library(), backup.folder() / "before-cloud.sqlite3")
    with store.connect() as db:
        db.execute("DELETE FROM changes")  # Any left from an earlier time are in the file itself.
    # From here on the panel's changes are also kept in a list, so none is missed during the move.
    earlier = store.cloud_file().read_bytes() if store.cloud_file().exists() else None
    cloud.remember()
    try:
        if keep == "laptop":
            cloud.give()
        else:
            cloud.tag = None  # Ask for the file even if it was fetched before.
            sync.adopt(cloud.fetch(), joining=True)
    except BaseException:
        if earlier is None:
            store.cloud_file().unlink()
        else:
            store.cloud_file().write_bytes(earlier)
        raise
    return keep


def follow(cloud):
    """Keep this laptop and the cloud the same, for as long as it runs."""
    seen, due, trouble = None, 0, None
    while True:
        try:
            changed = store.library().stat().st_mtime_ns
        except FileNotFoundError:
            changed = None
        if changed != seen and not trouble or time.monotonic() >= due:
            try:
                cloud.sync()
                problem = None
            except Exception as error:  # Being offline is normal. Everything waits, and nothing is lost.
                problem = str(error) or type(error).__name__
            if problem != trouble:
                print(f"Everyword cloud: {problem or 'connected'}", flush=True)
            trouble, due = problem, time.monotonic() + EVERY
            # A word saved during the sync is sent with the next check, at most a minute later.
            seen = store.library().stat().st_mtime_ns if store.library().exists() else None
        time.sleep(GLANCE)


def check_address(text):
    url = urlsplit(text if "://" in text else "https://" + text)
    if url.scheme != "https" or not url.hostname:
        raise SystemExit("The address must start with https://")
    return f"https://{url.netloc}"
