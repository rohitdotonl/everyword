"""Everyword in the cloud: the same page behind a sign-in, and the laptop's side door.

A phone signs in once with a code from the laptop that works once, for ten minutes.
The laptop itself uses the key. Run with: python -m web.cloud
"""
import gzip
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import shutil
import threading
import time

from learning import backup, store, sync
from lexcore import data_path

from . import server
from .server import Handler

COOKIE = "__Host-everyword"
STAY = 400 * 24 * 3600  # Browsers allow no longer. Each visit starts it again.
CODE_LIFE = 10 * 60
LARGEST = 64 * 1024 * 1024
ROOM = 100 * 1024 * 1024  # Kept free on the disk, so a new dictionary never stops your words from being saved.
SIGN_IN = server.PAGE.with_name("signin.html")
# The parts of the dictionary that the page uses. The sentence models, and the index for
# finding a word from its description, are only for the panel and stay on the laptop.
DICTIONARY = ("public.sha256", "release.sha256", "grammar.json", "clusters.sqlite3", "parents.sqlite3",
              "metadata.sqlite3", "lexicon.sqlite3")
NEEDED = {"lexicon.sqlite3", "metadata.sqlite3"}


class Codes:
    """The sign-in codes that still work. They are forgotten when the server restarts."""

    def __init__(self):
        self.lock, self.ends = threading.Lock(), {}

    def make(self):
        code = secrets.token_urlsafe(16)
        now = time.monotonic()
        with self.lock:
            self.ends = {old: end for old, end in self.ends.items() if end > now}
            self.ends[code] = now + CODE_LIFE
        return code

    def use(self, code):
        with self.lock:
            return self.ends.pop(code, 0) > time.monotonic()


CODES = Codes()


def checksum(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


class Dictionary:
    """The dictionary's files, which the laptop sends once. They stay on the disk through every update."""

    def __init__(self):
        self.lock = threading.Lock()
        self.folder = Path(data_path())
        self.incoming = self.folder.with_name("dictionary-incoming")

    def ready(self):
        return all((self.folder / name).is_file() for name in NEEDED)

    def sums(self):
        """Say what is here already, so nothing is sent twice."""
        return {name: checksum(self.folder / name) for name in DICTIONARY if (self.folder / name).is_file()}

    def add(self, name, start, part):
        """Add the next part of a file. Return how much of it is here, so a broken upload can go on."""
        if name not in DICTIONARY:
            raise ValueError("That is not part of the dictionary")
        with self.lock:
            self.incoming.mkdir(parents=True, exist_ok=True)
            path = self.incoming / name
            path.touch()
            size = path.stat().st_size
            if part and start == 0:
                size = 0
            if part and start == size:
                if shutil.disk_usage(self.incoming).free < len(part) + ROOM:
                    shutil.rmtree(self.incoming)
                    raise ValueError("There is no room for another dictionary")
                with path.open("r+b") as file:
                    file.truncate(size)
                    file.seek(size)
                    file.write(part)
                size += len(part)
            return size

    def finish(self, sums, times):
        """Check every file, then use them together. The dictionary compares some file times, so keep them."""
        if not NEEDED <= sums.keys() <= set(DICTIONARY):
            raise ValueError("Part of the dictionary is missing")
        with self.lock:
            here = self.sums()
            fresh = [name for name in DICTIONARY if name in sums and here.get(name) != sums[name]]
            for name in fresh:
                path = self.incoming / name
                if not path.is_file() or checksum(path) != sums[name]:
                    path.unlink(missing_ok=True)
                    raise ValueError(f"{name} did not arrive whole")
            self.folder.mkdir(parents=True, exist_ok=True)
            for name in fresh:
                os.utime(self.incoming / name, ns=(times[name], times[name]))
                os.replace(self.incoming / name, self.folder / name)
            for name in set(DICTIONARY) - sums.keys():
                (self.folder / name).unlink(missing_ok=True)
            return bool(fresh)


def pass_for(key):
    """What a signed-in phone keeps. A new key makes every old one useless."""
    return hmac.new(key.encode(), b"signed in", hashlib.sha256).hexdigest()


def same(given, wanted):
    return hmac.compare_digest(given.encode(), wanted.encode())


class CloudHandler(Handler):
    def reply(self, *args, extra=(), **options):
        super().reply(*args, extra=(*extra, ("Strict-Transport-Security", "max-age=31536000"),
                                    ("X-Frame-Options", "DENY")), **options)

    def signed_in(self):
        for part in ("; ".join(self.headers.get_all("Cookie", []))).split("; "):
            name, _, value = part.partition("=")
            if name == COOKIE and same(value, pass_for(self.server.key)):
                return True
        return False

    def stay_signed_in(self):
        return ("Set-Cookie", f"{COOKIE}={pass_for(self.server.key)}; Max-Age={STAY}; "
                              "Path=/; Secure; HttpOnly; SameSite=Lax"),

    def handle_request(self):
        path = self.path.partition("?")[0]
        if not path.startswith("/sync/"):
            return super().handle_request()
        if not same(self.headers.get("Authorization", ""), f"Bearer {self.server.key}"):
            self.close_connection = True  # The body, if any, is left unread.
            return self.reply({"error": "Wrong key"}, status=401)
        length = self.headers.get("Content-Length", "0")
        if not length.isdecimal() or int(length) > LARGEST or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            return self.reply({"error": "Too much was sent"}, status=413)
        body = self.rfile.read(int(length))
        try:
            self.sync(self.command, path.removeprefix("/sync/"), body)
        except ValueError as error:
            self.reply({"error": str(error)}, status=400)
        except Exception as error:
            print(f"Everyword problem: {type(error).__name__}: {error}", flush=True)
            self.reply({"error": "Something went wrong in the cloud"}, status=500)

    do_GET = do_POST = do_HEAD = do_PUT = handle_request

    def sync(self, method, name, body):
        if (method, name) == ("GET", "hello"):
            with store.connect() as db:
                return self.reply({"empty": sync.empty(db), "version": store.VERSION,
                                   "ready": self.server.app is not None,
                                   "backup": max((path.stem for path in backup.backups()), default=None)})
        if (method, name) == ("GET", "dictionary"):
            return self.reply(self.server.dictionary.sums())
        if (method, name) == ("POST", "dictionary"):
            if self.server.dictionary.finish(**json.loads(body)) or not self.server.app:
                self.server.open_dictionary()
            return self.reply({"saved": True})
        if method == "PUT" and name.startswith("dictionary/"):
            size = self.server.dictionary.add(name.partition("/")[2], int(self.headers.get("X-Start", "0")), body)
            return self.reply({"size": size})
        if (method, name) == ("POST", "code"):
            return self.reply({"code": CODES.make()})
        if (method, name) == ("POST", "changes"):
            sync.receive(json.loads(body))
            return self.reply({"saved": True})
        if (method, name) == ("PUT", "library"):
            sync.replace(gzip.decompress(body))
            return self.reply({"saved": True})
        if (method, name) == ("GET", "library"):
            data = sync.snapshot()
            tag = f'"{hashlib.sha256(data).hexdigest()}"'
            if self.headers.get("If-None-Match") == tag:
                return self.reply(b"", status=304)
            return self.reply(gzip.compress(data, 5), "application/octet-stream", extra=[("ETag", tag)])
        self.reply({"error": "Not found"}, status=404)

    def admit(self, path):
        name = path[1:]
        if name in ("icon.svg", "literata.woff2"):
            return name
        if name == "health":  # For Render. A lookup proves that the dictionary and the words open.
            if self.server.app:
                self.server.app.look("dictionary")
            return self.reply({"ok": True, "ready": self.server.app is not None})
        if name == "in" and self.command == "POST":
            # The code is sent as a header, which other websites cannot do.
            if CODES.use(self.headers.get("X-Code", "")):
                return self.reply({"in": True}, extra=self.stay_signed_in())
            return self.reply({"in": False}, status=403)
        if self.server.app and self.signed_in():
            if name == "in":
                goal = "/#practise" if self.path.endswith("?to=practise") else "/"
                return self.reply(b"", status=303, extra=[("Location", goal)])
            if name == "":
                page = server.PAGE.read_bytes().replace(b"<html ", b"<html data-cloud ", 1)
                return self.reply(page, "text/html; charset=utf-8", extra=self.stay_signed_in())
            return name
        if name in ("", "in"):
            return self.reply(SIGN_IN.read_bytes(), "text/html; charset=utf-8")
        self.reply({"error": "Signed out"}, status=401)


class CloudServer(server.Server):
    def __init__(self, key, **options):
        self.dictionary = Dictionary()
        super().__init__(None, key, handler=CloudHandler, **options)
        if self.dictionary.ready():
            self.open_dictionary()

    def open_dictionary(self):
        """Start answering, or change to the dictionary that just arrived."""
        first, self.app = self.app is None, server.Everyword()
        if first:
            threading.Thread(target=self.every_hour, daemon=True).start()

    def every_hour(self):
        while True:
            self.app.housekeeping()
            time.sleep(3600)


def main():
    key = os.environ.get("EVERYWORD_KEY", "")
    if len(key) < 32:
        raise SystemExit("EVERYWORD_KEY is missing or too short, so anyone could get in. Everyword did not start.")
    page = CloudServer(key, host="0.0.0.0")
    print("Everyword is ready" if page.app else "Waiting for the dictionary. On the laptop, run: everyword cloud", flush=True)
    page.serve_forever()


if __name__ == "__main__":
    main()
