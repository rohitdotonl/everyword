"""Install, link, backup and restore, with stand-ins for the system's own commands."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

from support import ROOT, HomeTest, sample
import everyword

# Starts and stops the real server the way systemd would, from the installed unit file.
SYSTEMCTL = """#!/bin/sh
echo "$@" >> "$HOME/systemctl.log"
case "$*" in
*restart*|*"--user start"*)
    eval "exec $(sed -n 's/^ExecStart=//p' "$HOME/.config/systemd/user/everyword.service")" < /dev/null > "$HOME/server.log" 2>&1 &
    echo $! > "$HOME/pid" ;;
*"--user stop"*) kill "$(cat "$HOME/pid")" ;;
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
        restored = self.run_it(command, "restore")
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertIn("Restored", restored.stdout)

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
