"""The weekly copy on GitHub, and the panel's warning, with a stand-in for GitHub's own command."""
import os
import sys
from threading import Barrier, Thread
import time
import unittest
from unittest.mock import patch

from support import HomeTest
import everyword
from learning import backup, offsite, store, sync, watch

DAY = watch.DAY

# Keeps files in a folder, and answers like "gh api" does.
GH = """#!{python}
import base64, json, os, sys
from pathlib import Path
home = Path(os.environ["HOME"])
root, args = home / "github", sys.argv[1:]
if (home / "signed-out").exists():
    sys.exit("To get started with GitHub CLI, please run:  gh auth login")
assert args.pop(0) == "api"
options = {{}}
place = None
while args:
    part = args.pop(0)
    if part == "--silent": continue
    if part.startswith("-"): options.setdefault(part, []).append(args.pop(0))
    else: place = part
def say(text): print(text); sys.exit()
def missing(): sys.exit("gh: Not Found (HTTP 404)")
if place == "user": say("rohit")
if place == "user/repos":
    assert "private=true" in options["-F"]
    root.mkdir(); (home / "private").write_text("true"); sys.exit()
assert place.startswith("repos/rohit/everyword-words")
if not root.exists(): missing()
rest = place.removeprefix("repos/rohit/everyword-words").removeprefix("/contents").strip("/")
if not rest:
    if place.endswith("contents"): say("\\n".join(path.name for path in root.iterdir()))
    say((home / "private").read_text())
file = root / rest
if options.get("-X") == ["PUT"]:
    body = json.load(sys.stdin)
    if file.exists() and "sha" not in body: sys.exit("gh: Invalid request.\\n\\nsha wasn't supplied. (HTTP 422)")
    with (home / "sent").open("a") as log: log.write("x")
    file.write_bytes(base64.b64decode(body["content"])); sys.exit()
if not file.exists(): missing()
if "-H" in options: sys.stdout.buffer.write(file.read_bytes())
else: say("abc123")
"""


class WithGitHub(HomeTest):
    def setUp(self):
        super().setUp()
        tools = self.home / "tools"
        tools.mkdir()
        (tools / "gh").write_text(GH.format(python=sys.executable))
        (tools / "gh").chmod(0o755)
        os.environ["PATH"] = f"{tools}:{os.environ['PATH']}"
        self.remote = self.home / "github"

    def save(self, word):
        with store.connect() as db:
            store.record(db, word, word, source="laptop")

    def words(self):
        with store.connect() as db:
            return {word for word, in db.execute("SELECT word FROM lookups")}


class WeeklyCopy(WithGitHub):
    def test_a_copy_is_made_once_a_week_and_can_be_restored(self):
        self.assertIsNone(offsite.weekly())  # Nothing to keep yet, so no repository either.
        self.assertFalse(self.remote.exists())
        self.save("bank")
        first = offsite.weekly()
        self.assertEqual([path.name for path in self.remote.iterdir()], [first])
        self.save("fox")
        self.assertIsNone(offsite.weekly())
        offsite.copy()  # Again on the same day replaces that day's copy.
        self.assertEqual(len(list(self.remote.iterdir())), 1)
        os.utime(offsite.marker(), (time.time() - 8 * DAY,) * 2)
        with patch.object(offsite, "date") as day:
            day.today.return_value = "2099-01-01"
            self.save("wistful")
            self.assertEqual(offsite.weekly(), "2099-01-01.sqlite3.gz")
        # A new laptop, with nothing but GitHub.
        for path in sorted(store.folder().rglob("*"), reverse=True):
            path.rmdir() if path.is_dir() else path.unlink()
        with patch.object(everyword, "run"), patch("builtins.print") as shown:
            everyword.restore(None, github=True)
        self.assertIn("2099-01-01", str(shown.call_args_list))
        self.assertEqual(self.words(), {"bank", "fox", "wistful"})

    def test_two_at_once_send_one_copy(self):
        """The installer and the service it just started both find that a copy is due."""
        self.save("bank")
        start, problems = Barrier(2), []

        def send():
            start.wait()
            try:
                offsite.copy_if_due()
            except Exception as error:
                problems.append(error)

        both = [Thread(target=send) for _ in range(2)]
        for one in both:
            one.start()
        for one in both:
            one.join()
        self.assertEqual(problems, [])
        self.assertEqual((self.home / "sent").read_text(), "x")

    def test_words_never_go_to_a_public_repository(self):
        self.remote.mkdir()
        (self.home / "private").write_text("false")
        self.save("bank")
        with self.assertRaisesRegex(offsite.Failed, "not private"):
            offsite.copy()
        self.assertEqual(list(self.remote.iterdir()), [])

    def test_a_failure_is_said_and_stops_nothing(self):
        self.save("bank")
        (self.home / "signed-out").touch()
        with patch("builtins.print") as shown:
            self.assertIsNone(offsite.weekly())
            everyword.weekly_copy()
        self.assertIn("gh auth login", str(shown.call_args_list))
        self.assertFalse(offsite.marker().exists())
        (self.home / "signed-out").unlink()
        self.assertTrue(offsite.weekly())

    def test_a_damaged_copy_does_not_replace_your_words(self):
        self.save("bank")
        name = offsite.copy()
        (self.remote / name).write_bytes(b"broken")
        with patch.object(everyword, "run"), self.assertRaises(offsite.Failed):
            everyword.restore(None, github=True)
        self.assertEqual(self.words(), {"bank"})


class Warnings(WithGitHub):
    def setUp(self):
        super().setUp()
        self.save("bank")
        backup.daily()
        offsite.copy()
        store.cloud_file().write_text("{}")
        watch.synced().touch()
        self.now = time.time()

    def opened(self, *days):
        return [watch.trouble(self.now + day * DAY) for day in days][-1]

    def at(self, path, day):
        os.utime(path, (self.now + day * DAY,) * 2)

    def fresh(self, *but, day):
        for name, path in (("sync", watch.synced()), ("backup", backup.backups()[-1]), ("copy", offsite.marker())):
            if name not in but:
                self.at(path, day)

    def test_coming_back_after_a_break_is_not_a_problem(self):
        self.assertIsNone(self.opened(0, 30))
        self.fresh(day=30.01)
        self.assertIsNone(self.opened(30.02, 60))

    def test_each_job_that_stopped_is_named_and_the_line_goes_away(self):
        for job in ("sync", "backup", "copy"):
            with self.subTest(job):
                self.fresh(day=0)
                (store.folder() / "watch.json").unlink(missing_ok=True)
                for day in (10, 11, 11.01, 12):
                    self.fresh(job, day=day)
                    found = watch.trouble(self.now + (day + 0.001) * DAY)
                    self.assertEqual(found, job if day == 12 else None)
                self.fresh(day=12.01)
                self.assertIsNone(self.opened(12.02))

    def test_no_sync_is_expected_without_the_cloud(self):
        store.cloud_file().unlink()
        self.assertNotIn("sync", watch.expected())


if __name__ == "__main__":
    unittest.main()
