"""Move into a running cloud with the full dictionary, and time it. GitHub runs this on the real image.

    python3 tests/try_cloud.py http://127.0.0.1:10000 KEY
"""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "dictionary/engine")]

from learning import store, sync
from web import cloud, link

root, key = sys.argv[1:]


def ask(name, method="GET"):
    start = time.perf_counter()
    cookie = {"Cookie": f"{cloud.COOKIE}={cloud.pass_for(key)}"}
    with urlopen(Request(f"{root}/{name}", method=method, headers=cookie), timeout=30) as answer:
        body = answer.read()
    return (time.perf_counter() - start) * 1000, body


with TemporaryDirectory() as home:
    os.environ["XDG_DATA_HOME"] = home
    far = link.Cloud(root, key)
    for _ in range(100):
        try:
            far.hello()
            break
        except link.Unreachable:
            time.sleep(0.2)
    start = time.perf_counter()
    far.send_dictionary()
    print(f"dictionary sent and opened in {time.perf_counter() - start:.0f} s")
    with store.connect() as db:
        for number in range(20_000):  # Several years of reading
            store.record(db, f"word{number % 7000}", f"word{number % 7000}", source="laptop", now=1_700_000_000 + 60 * number)
    assert link.move_in(far) == "laptop"
    print(f"moved {len(sync.snapshot()) / 1e6:.1f} MB of words")
    words = ["run", "set", "take", "wistful", "sullen", "bank", "ephemeral", "lurch", "brusque", "ephemerol"]
    times = [ask(f"look?q={word}")[0] for word in words]
    print("look-ups, in ms:", *(f"{ms:.0f}" for ms in times))
    assert max(times) < 1000
    ms, body = ask("look?q=wistful")
    assert json.loads(body)["advice"]["worth"], body
    ask("save?q=wistful", "POST")
    print(f"practise: {ask('practise')[0]:.0f} ms")
    start = time.perf_counter()
    far.sync()
    print(f"fetching a changed copy: {time.perf_counter() - start:.1f} s")
    start = time.perf_counter()
    far.sync()
    print(f"asking when nothing changed: {time.perf_counter() - start:.2f} s")
    with store.connect() as db:
        assert store.recent(db, 1) == ["wistful"]
    assert ask("sound?q=wistful&voice=laptop")[1][:4] == b"RIFF"
    print("the cloud works")
