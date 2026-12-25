"""Everyword on this laptop: install, start, connect a phone, update, back up, restore."""
import argparse
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "dictionary/engine")]

from learning import backup, store
from omarchy import client
from web import qrcodegen, server
from web.server import SERVICE

PANEL_ID = "everyword.panel"
UFW_SETTINGS = Path("/etc/ufw/ufw.conf")
UNIT = """[Unit]
Description=Everyword phone page

[Service]
ExecStart="{python}" "{script}" serve
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
"""


def run(*command, **options):
    return subprocess.run(command, check=True, **options)


def config_home():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def lan_address():
    """Find this laptop's address on the home network. Nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
        except OSError:
            return None


def announces_name():
    """Check for Avahi, which lets a phone find the laptop by name."""
    return subprocess.run(["systemctl", "is-active", "--quiet", "avahi-daemon"]).returncode == 0


def draw(text):
    """Draw a QR code with two squares per letter, black on white in any theme."""
    code = qrcodegen.QrCode.encode_text(text, qrcodegen.QrCode.Ecc.LOW)
    edge = range(-2, code.get_size() + 2)
    for y in edge[::2]:
        row = "".join(" ▄▀█"[2 * code.get_module(x, y) + code.get_module(x, y + 1)] for x in edge)
        print(f"  \033[30;107m{row}\033[0m")


def link():
    here = lan_address()
    name = server.address(socket.gethostname().split(".")[0] + ".local") if announces_name() else None
    number = server.address(here) if here else None
    if not (name or number):
        raise SystemExit("This laptop is not on a network. Connect to Wi-Fi, then run: everyword link")
    print("\nScan this with your phone's camera and open it in Firefox:\n")
    draw(name or number)
    print(f"\n  {name or number}\n")
    if name and number:
        print(f"If that does not open, type this address instead:\n  {number}\n")
    print("The address contains your private key, so do not share it.")


def open_firewall():
    """Let phones on the network in, when this laptop uses the ufw firewall."""
    try:
        enabled = "ENABLED=yes" in UFW_SETTINGS.read_text().split()
    except OSError:
        return
    if enabled and shutil.which("ufw"):
        print("Firewall: your password may be needed to let your phone in")
        try:
            run("sudo", "ufw", "allow", f"{server.PORT}/tcp", "comment", "Everyword phone page",
                stdout=subprocess.DEVNULL)
        except (OSError, subprocess.CalledProcessError):
            print(f"Firewall: NOT opened, so your phone cannot connect yet. Run:\n"
                  f"  sudo ufw allow {server.PORT}/tcp")


def install():
    if os.geteuid() == 0:
        raise SystemExit("Run this as yourself, without sudo.")
    run(sys.executable, str(ROOT / "dictionary/prepare.py"))
    # A copy from before the update, in case the new version has a fault.
    backup.daily()
    unit = config_home() / "systemd/user" / SERVICE
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text(UNIT.format(python=sys.executable, script=ROOT / "everyword.py"))
    command = Path.home() / ".local/bin/everyword"
    command.parent.mkdir(parents=True, exist_ok=True)
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{ROOT / "everyword.py"}" "$@"\n')
    command.chmod(0o755)
    run("systemctl", "--user", "daemon-reload")
    run("systemctl", "--user", "enable", "--quiet", SERVICE)
    run("systemctl", "--user", "restart", SERVICE)
    if not server.wait_until_healthy():
        raise SystemExit(f"Everyword did not start. To see why: journalctl --user -u {SERVICE} -n 20")
    print("Everyword: running, and it starts by itself when you log in")
    install_panel()
    open_firewall()
    link()


def install_panel():
    """Put the panel on the Omarchy bar. Lemma, if it is there, is left alone."""
    if not shutil.which("omarchy-shell"):
        return
    source, target = ROOT / "omarchy/plugin", Path.home() / ".config/omarchy/plugins" / PANEL_ID
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.PIPE, "text": True}
    try:
        run("omarchy-plugin-validate", str(source), **quiet)
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent, prefix=".") as folder:
            fresh, old = Path(folder) / "new", Path(folder) / "old"
            shutil.copytree(source, fresh)
            if target.exists():
                target.rename(old)
            fresh.rename(target)
        run("omarchy-shell", "shell", "reloadPlugins", **quiet)
        # The bar takes a moment to notice a new panel. Asking again is harmless.
        for wait in (0.3, 0.5, 1, 2, 4):
            time.sleep(wait)
            put = subprocess.run(["omarchy-bar", "put", PANEL_ID], capture_output=True, text=True)
            if put.returncode == 0 and f"{PANEL_ID} is on the bar" in put.stdout + put.stderr:
                print("Omarchy panel: on the bar")
                return
        problem = put.stdout + put.stderr
    except (OSError, subprocess.CalledProcessError) as error:
        problem = getattr(error, "stderr", None) or str(error)
    print(f"Omarchy panel: NOT ready. {problem.strip()}\n  Everything else works. To try again: everyword install")


def update():
    run("git", "-C", str(ROOT), "pull", "--ff-only")
    # Start again so the new code does the rest.
    os.execv(sys.executable, [sys.executable, str(ROOT / "everyword.py"), "install"])


def restore(name):
    run("systemctl", "--user", "stop", SERVICE)
    try:
        print(f"Restored {backup.restore(name)}")
        print(f"The words from before are kept in {backup.folder() / 'before-restore.sqlite3'}")
    finally:
        run("systemctl", "--user", "start", SERVICE)


def status():
    print("Phone page:", "running" if server.healthy() else "NOT running. Try: everyword update")
    try:
        with store.connect() as db:
            total, words = db.execute("SELECT count(*), count(DISTINCT word) FROM lookups").fetchone()
        print(f"History: {total} lookups of {words} words, in {store.library()}")
    except (sqlite3.Error, RuntimeError) as error:
        print(f"History: CANNOT be opened ({error}). To put back the newest backup: everyword restore")
    copies = backup.backups()
    print(f"Backups: {len(copies)}, newest {copies[-1].stem if copies else 'none yet'}, in {backup.folder()}")


def main():
    if sys.argv[1:2] == ["panel"]:  # Used by the Omarchy panel. Its words can start with a dash.
        raise SystemExit(client.main(sys.argv[2:]))
    parser = argparse.ArgumentParser(prog="everyword", description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True, metavar="action")
    for name, text in (("link", "show the code that opens Everyword on your phone"),
                       ("status", "check that everything is working"),
                       ("update", "get the newest version"),
                       ("restore", "put back a backup"),
                       ("install", "set everything up, and repair it if needed"),
                       ("serve", "run the phone page (the laptop does this by itself)")):
        action = actions.add_parser(name, help=text)
        if name == "restore":
            action.add_argument("date", nargs="?", help="such as 2027-01-31. The newest if left out")
    args = parser.parse_args()
    if args.action == "serve":
        server.serve()
    elif args.action == "restore":
        restore(args.date)
    else:
        globals()[args.action]()


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"This step failed: {' '.join(map(str, error.cmd))}") from error
