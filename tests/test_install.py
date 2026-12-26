"""Install, link, backup and restore, with stand-ins for the system's own commands."""
import gzip
import os
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

from support import ROOT, HomeTest, sample
import everyword
from learning import store

# Starts and stops the real server the way systemd would, from the installed unit file.
SYSTEMCTL = """#!/bin/sh
echo "$@" >> "$HOME/systemctl.log"
case "$*" in
*restart*|*"--user start"*)
    [ -e "$HOME/pid" ] && kill "$(cat "$HOME/pid")" 2> /dev/null
    eval "exec $(sed -n 's/^ExecStart=//p' "$HOME/.config/systemd/user/everyword.service")" < /dev/null > "$HOME/server.log" 2>&1 &
    echo $! > "$HOME/pid" ;;
*"--user stop"*) kill "$(cat "$HOME/pid")" ;;
*is-active*everyword*) kill -0 "$(cat "$HOME/pid")" ;;
esac
"""


class Install(HomeTest):
    def setUp(self):
        super().setUp()
        tools = self.home / "tools"
        tools.mkdir()
        (tools / "systemctl").write_text(SYSTEMCTL)
        (tools / "systemctl").chmod(0o755)
        with socket.socket() as probe:
            probe.bind(("", 0))
            port = probe.getsockname()[1]
        os.environ.update(PATH=f"{tools}:{os.environ['PATH']}", EVERYWORD_PORT=str(port), DICTIONARY_DATA=sample())
        # Never the real Omarchy commands: they would change the bar of the laptop running the tests.
        self.omarchy('echo "$2 is on the bar"')
        self.addCleanup(self.stop)

    def stop(self):
        if (self.home / "pid").exists():
            subprocess.run(["systemctl", "--user", "stop", "everyword.service"], check=False)

    def run_it(self, *command):
        return subprocess.run(command, capture_output=True, text=True, timeout=60)

    @unittest.skipIf(os.geteuid() == 0 and not os.environ.get("CI"), "the installer refuses to run as root")
    def test_install_then_use_every_command(self):
        for _ in range(2):  # Running it again must be harmless.
            self.stop()
            done = self.run_it(sys.executable, str(ROOT / "everyword.py"), "install")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(".local:", done.stdout)
        self.assertIn("\u2588", done.stdout)
        command = str(self.home / ".local/bin/everyword")
        self.assertIn("running", self.run_it(command, "status").stdout)
        database = self.home / ".local/share/everyword/everyword.sqlite3"
        self.assertTrue(database.is_file())
        # The server makes the first backup by itself, moments after it starts.
        for _ in range(50):
            if copies := list(database.parent.glob("backups/????-??-??.sqlite3")):
                break
            everyword.time.sleep(0.1)
        self.assertTrue(copies)
        database.write_bytes(b"broken")
        self.assertIn("everyword restore", self.run_it(command, "status").stdout)
        restored = self.run_it(command, "restore")
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertIn("Restored", restored.stdout)

    @unittest.skipIf(os.geteuid() == 0 and not os.environ.get("CI"), "the installer refuses to run as root")
    def test_move_to_the_cloud_and_back(self):
        """With the real cloud server as its own program, and the laptop's service running."""
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        far = self.home / "far"
        remote = subprocess.Popen([sys.executable, "-m", "web.cloud"], cwd=ROOT, stdout=subprocess.DEVNULL, env=dict(
            os.environ, EVERYWORD_KEY="k" * 40, EVERYWORD_PORT=str(port), XDG_DATA_HOME=str(far),
            DICTIONARY_DATA=str(far / "dictionary"), PYTHONPATH=f"{ROOT}:{ROOT / 'dictionary/engine'}"))
        self.addCleanup(remote.wait)
        self.addCleanup(remote.terminate)
        home = f"http://127.0.0.1:{port}"
        cloud = everyword.clouds.Cloud(home, "k" * 40)

        def soon(check):
            for _ in range(150):
                try:
                    if check():
                        return
                except everyword.clouds.Unreachable:
                    pass
                everyword.time.sleep(0.1)
            self.fail("it took too long")

        def save(word):
            with store.connect() as db:
                store.record(db, word, word, source="laptop")

        def words(data):
            return {row[1] for row in everyword.sync.contents(data)["lookups"]}

        soon(cloud.hello)
        self.assertEqual(self.run_it(sys.executable, str(ROOT / "everyword.py"), "install").returncode, 0)
        command = str(self.home / ".local/bin/everyword")
        save("bank")
        with patch.object(everyword.clouds, "check_address", return_value=home), \
                patch.object(everyword, "getpass", return_value="k" * 40), patch("builtins.print") as shown:
            everyword.cloud("somewhere")
        self.assertIn("/in#", str(shown.call_args_list))
        self.assertEqual(words(cloud.fetch()), {"bank"})
        save("fox")  # The laptop's service sends it by itself.
        soon(lambda: words(gzip.decompress(cloud.call("GET", "library")[1])) == {"bank", "fox"})
        status = self.run_it(command, "status").stdout
        self.assertIn("Laptop: running", status)
        self.assertIn("same words", status)
        self.assertIn("/in#", self.run_it(command, "link").stdout)
        self.assertEqual(self.run_it(command, "install").returncode, 0)
        restored = self.run_it(command, "restore")
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertEqual(everyword.sync.contents(everyword.sync.snapshot())["lookups"],
                         everyword.sync.contents(cloud.fetch())["lookups"])
        # A damaged file on the laptop comes back from the cloud, which has the newest words.
        for word in ("bank", "fox"):  # The backup was from before these.
            save(word)
        soon(lambda: words(gzip.decompress(cloud.call("GET", "library")[1])) == {"bank", "fox"})
        store.library().write_bytes(b"broken")
        repaired = self.run_it(command, "restore")
        self.assertEqual(repaired.returncode, 0, repaired.stderr)
        self.assertIn("came back from the cloud", repaired.stdout)
        with store.connect() as db:
            self.assertEqual(set(store.recent(db)), {"bank", "fox"})
        self.assertIn("same words", self.run_it(command, "status").stdout)
        back = self.run_it(command, "cloud", "--off")
        self.assertEqual(back.returncode, 0, back.stderr)
        soon(lambda: "Phone page: running" in self.run_it(command, "status").stdout)
        self.assertFalse(store.cloud_file().exists())
        # The cloud disappears for good while in use. The manual says how to go on without it.
        with patch.object(everyword.clouds, "check_address", return_value=home), \
                patch.object(everyword, "getpass", return_value="k" * 40), patch("builtins.print"):
            everyword.cloud("somewhere", keep="laptop")
        remote.terminate()
        remote.wait()
        self.assertNotEqual(self.run_it(command, "cloud", "--off").returncode, 0)
        store.cloud_file().rename(store.folder() / "cloud-old.json")
        self.assertEqual(self.run_it(command, "install").returncode, 0)
        status = self.run_it(command, "status").stdout
        self.assertIn("Phone page: running", status)
        self.assertIn("2 lookups of 2 words", status)

    def omarchy(self, bar):
        """Stand-ins for Omarchy's commands. `bar` is what "omarchy-bar put" does."""
        for name, script in (("omarchy-plugin-validate", ""), ("omarchy-shell", ""), ("omarchy-bar", bar)):
            (self.home / "tools" / name).write_text(f'#!/bin/sh\necho "{name} $@" >> "$HOME/omarchy.log"\n{script}\n')
            (self.home / "tools" / name).chmod(0o755)

    def test_panel_is_installed_and_updated_beside_lemma(self):
        plugins = self.home / ".config/omarchy/plugins"
        (plugins / "lexcore.lemma").mkdir(parents=True)
        (plugins / "lexcore.lemma/manifest.json").write_text("Lemma's own")
        for _ in range(2):
            with patch("builtins.print") as shown:
                everyword.install_panel()
            self.assertIn("on the bar", shown.call_args.args[0])
            (plugins / "everyword.panel/left-over.qml").touch()
        everyword.install_panel()
        self.assertEqual(sorted(path.name for path in plugins.iterdir()), ["everyword.panel", "lexcore.lemma"])
        self.assertEqual((plugins / "lexcore.lemma/manifest.json").read_text(), "Lemma's own")
        self.assertEqual({path.name for path in (plugins / "everyword.panel").iterdir()},
                         {path.name for path in (ROOT / "omarchy/plugin").iterdir()})
        self.assertIn("omarchy-shell shell reloadPlugins", (self.home / "omarchy.log").read_text())

    def test_a_panel_problem_does_not_stop_the_install(self):
        self.omarchy('echo "no bar here" >&2; exit 1')
        with patch.object(everyword.time, "sleep"), patch("builtins.print") as shown:
            everyword.install_panel()
        self.assertIn("NOT ready. no bar here", shown.call_args.args[0])

    def test_no_omarchy_is_fine(self):
        with patch.dict(os.environ, PATH=str(self.home)):
            everyword.install_panel()
        self.assertFalse((self.home / ".config/omarchy").exists())

    def test_firewall_is_opened_only_when_in_use(self):
        settings = self.home / "ufw.conf"
        with patch.object(everyword, "UFW_SETTINGS", settings), patch("builtins.print"), \
                patch.object(everyword.shutil, "which", return_value="/usr/bin/ufw"), \
                patch.object(everyword, "run") as run:
            everyword.open_firewall()
            settings.write_text("# comment\nENABLED=no\n")
            everyword.open_firewall()
            run.assert_not_called()
            settings.write_text("ENABLED=yes\nLOGLEVEL=low\n")
            everyword.open_firewall()
            self.assertEqual(run.call_args.args[:3], ("sudo", "ufw", "allow"))


if __name__ == "__main__":
    unittest.main()
