"""The phone page: a small web server that runs on the laptop.

Only addresses that contain the private key get an answer, because other people
can be on the same Wi-Fi.
"""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import threading
import time
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import ProxyHandler, build_opener

from learning import backup, lemma, offsite, practice, store, words
from lexcore import LexCore, audio, normalized

PORT = int(os.environ.get("EVERYWORD_PORT") or 8765)
SERVICE = "everyword.service"
PAGE = Path(__file__).with_name("page.html")
ICON = Path(__file__).with_name("icon.svg")
FONT = Path(__file__).with_name("literata.woff2")
SOUNDS = {b"Ogg": "audio/ogg", b"RIF": "audio/wav", b"ID3": "audio/mpeg"}


def private_key():
    """Read the secret part of the address, making it on first use."""
    path = store.folder() / "key"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with path.open("x") as file:
            path.chmod(0o600)
            file.write(secrets.token_urlsafe(16))
    except FileExistsError:
        pass
    return path.read_text().strip()


def address(host="127.0.0.1"):
    return f"http://{host}:{PORT}/{private_key()}/"


def healthy():
    """Check that the page answers."""
    try:
        with build_opener(ProxyHandler({})).open(address() + "recent", timeout=3) as answer:
            return answer.status == 200
    except (URLError, OSError):
        return False


def wait_until_healthy(seconds=20):
    end = time.monotonic() + seconds
    while not healthy():
        if time.monotonic() > end:
            return False
        time.sleep(0.3)
    return True


def ensure_running():
    """Start the page if it is off, and say if it answers."""
    if healthy():
        return True
    subprocess.run(["systemctl", "--user", "start", SERVICE], stderr=subprocess.DEVNULL)
    return wait_until_healthy(10)


class Everyword:
    """What the page can ask for, separate from how the web delivers it."""

    def __init__(self, data=None):
        # The dictionary must stay on one thread. Web requests arrive on many.
        self.thread = ThreadPoolExecutor(1, thread_name_prefix="dictionary")
        self.reader = self.thread.submit(lambda: LexCore(data, use_senses=False)).result()
        self.entry = lru_cache(maxsize=2000)(self._entry)
        self.entry("dictionary")

    def close(self):
        self.thread.submit(self.reader.close).result()
        self.thread.shutdown()

    def _entry(self, query, sense=""):
        return self.thread.submit(words.find, self.reader, query, sense).result()

    def card(self, query, sense=""):
        """Look a word up with everything a flashcard keeps."""
        return self.thread.submit(words.find, self.reader, query, sense, card=True).result()

    def frequency(self, wanted):
        """Return how common each word is, on the Zipf scale."""
        return self.thread.submit(words.frequency, self.reader, wanted).result()

    def resolve(self, query):
        """Give the entry a typed word belongs to, so "ran" and "run" count together."""
        return self.entry(normalized(query)).get("word")

    def look(self, query):
        found = self.entry(normalized(query))
        if not found.get("word"):
            return found
        with store.connect() as db:
            return self.advised(db, found)

    def advised(self, db, found):
        word = found["word"]
        if stage := practice.stage(db, word):
            title = "You own this word" if stage == "owned" else "You are learning this word"
            return dict(found, advice={"worth": True, "title": title, "detail": "", "tap": False,
                                       "chosen": False, "stage": stage})
        times = store.visits(db, word, including=time.time())
        return dict(found, advice=words.advice(found["facts"], times, store.wanted(db, word)))

    def save(self, query):
        key = normalized(query)
        found = self.entry(key)
        if not found.get("word"):
            return {"saved": False}
        with store.connect() as db:
            store.record(db, found["word"], key)
        return {"saved": True}

    def want(self, query, yes):
        found = self.entry(normalized(query))
        if not found.get("word"):
            return found
        with store.connect() as db:
            store.want(db, found["word"], yes)
            return self.advised(db, found)

    def recent(self):
        with store.connect() as db:
            lately = [(word, practice.stage(db, word)) for word in store.recent(db)]
            owned = practice.owned(db)
        return {"words": [{"word": word, "meaning": self.entry(word).get("meaning", ""), "stage": stage}
                          for word, stage in lately], "owned": owned}

    def practise(self, last):
        with store.connect() as db:
            return practice.following(db, self, last=last)

    def answer(self, options):
        """Save one tap from Practise. `age` is how many seconds ago it was made."""
        age, seconds = (min(int(options.get(name) or 0), limit)
                        for name, limit in (("age", 30 * practice.DAY), ("seconds", 600)))
        with store.connect() as db:
            return {"saved": practice.answer(
                db, self, options.get("id"), options.get("q"), options.get("answer"),
                front=options.get("front", "word"), sense=options.get("sense", ""),
                seconds=max(0, seconds), now=time.time() - max(0, age))}

    def change_meaning(self, word, sense):
        with store.connect() as db:
            return {"saved": practice.change_meaning(db, self, word, sense)}

    def sound(self, query, laptop_voice):
        """Return a recording, or speech made on the laptop, or None."""
        found = self.entry(normalized(query))
        if not found.get("word"):
            return None
        if not laptop_voice:
            return next(filter(None, map(audio.fetch, found["recordings"])), None)
        try:
            return audio.synthesize(found["shown"], "UK", found["ipa"])
        except (OSError, ValueError, subprocess.SubprocessError):
            return None

    def housekeeping(self):
        """Back up once a day, and bring over words looked up in Lemma since last time."""
        done = []
        for job in (self.copy_lemma, backup.daily):
            try:
                done.append(job())
            except Exception as error:  # One failed job must not stop the other, or lookups.
                print(f"Everyword housekeeping problem: {error}", flush=True)
        return done

    def copy_lemma(self):
        with store.connect() as db:
            return lemma.copy(db, self.resolve)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 120

    def log_message(self, *args):
        """Keep looked-up words and the key out of the system log."""

    def reply(self, body, kind="application/json", status=200, cache="no-store", extra=()):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_request(self):
        # Read the body first. Leftover bytes would be taken for the next request.
        length = self.headers.get("Content-Length", "0")
        if not length.isdecimal() or int(length) > 4096 or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            return self.reply({"error": "Too much was sent"}, status=413)
        self.rfile.read(int(length))
        url = urlsplit(self.path)
        name = self.admit(url.path)
        if name is None:
            return
        options = {name: values[0] for name, values in parse_qs(url.query).items()}
        try:
            answer = self.route(self.command, name, options)
        except Exception as error:
            print(f"Everyword problem: {type(error).__name__}: {error}", flush=True)
            return self.reply({"error": "Something went wrong"}, status=500)
        if answer is None:
            return self.reply({"error": "Not found"}, status=404)
        self.reply(*answer)

    def admit(self, path):
        """Return what is asked for, or answer "Not found" when the private key is missing."""
        _, key, *rest = path.split("/", 2) + [""]
        if hmac.compare_digest(key.encode(), self.server.key.encode()):
            return rest[0]
        self.reply({"error": "Not found"}, status=404)

    do_GET = do_POST = do_HEAD = handle_request

    def route(self, method, name, options):
        app, query = self.server.app, options.get("q", "")
        if method == "POST":
            if name == "save":
                return app.save(query),
            if name == "want":
                return app.want(query, options.get("yes") == "1"),
            if name == "answer":
                return app.answer(options),
            if name == "meaning":
                return app.change_meaning(query, options.get("sense", "")),
            return None
        if name == "":
            return PAGE.read_bytes(), "text/html; charset=utf-8"
        if name == "icon.svg":
            return ICON.read_bytes(), "image/svg+xml"
        if name == "literata.woff2":
            return FONT.read_bytes(), "font/woff2", 200, "private, max-age=31536000"
        if name == "look":
            return app.look(query),
        if name == "recent":
            return app.recent(),
        if name == "practise":
            return app.practise(options.get("last", "")),
        if name == "sound" and (payload := app.sound(query, options.get("voice") == "laptop")):
            return payload, SOUNDS.get(payload[:3], "audio/mpeg")
        return None


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, app, key, port=PORT, host="::", handler=Handler):
        self.app, self.key = app, key
        self.address_family = socket.AF_INET6 if ":" in host else socket.AF_INET
        super().__init__((host, port), handler)

    def server_bind(self):
        if self.address_family == socket.AF_INET6:
            # Answer old-style (IPv4) and new-style (IPv6) addresses alike.
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()

    def handle_error(self, request, address):
        """A phone that goes to sleep mid-request is normal, not an error."""


def serve():
    app = Everyword()
    host = "::" if socket.has_dualstack_ipv6() else "0.0.0.0"
    server = Server(app, private_key(), host=host)

    def every_hour():
        while True:
            app.housekeeping()
            offsite.weekly()
            time.sleep(3600)

    threading.Thread(target=every_hour, daemon=True).start()
    print(f"Everyword is ready on port {PORT}", flush=True)
    server.serve_forever()
