"""Everyword on this laptop: install, start, connect a phone, update, back up, restore."""
import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "dictionary/engine")]

from learning import backup, store
from web import qrcodegen

SERVICE = "everyword.service"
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
    from web import server
    key, address = server.private_key(), lan_address()
    name = f"http://{socket.gethostname().split('.')[0]}.local:{server.PORT}/{key}/"
    number = f"http://{address}:{server.PORT}/{key}/" if address else None
    if not announces_name():
        name = None
    if not (name or number):
        raise SystemExit("This laptop is not on a network. Connect to Wi-Fi, then run: everyword link")
    print("\nScan this with your phone's camera and open it in Firefox:\n")
    draw(name or number)
    print(f"\n  {name or number}\n")
    if name and number:
        print(f"If that does not open, type this address instead:\n  {number}\n")
    print("The address contains your private key, so do not share it.")


def healthy():
    from web import server
    try:
        with build_opener(ProxyHandler({})).open(
                f"http://127.0.0.1:{server.PORT}/{server.private_key()}/recent", timeout=3) as answer:
            return answer.status == 200
    except (URLError, OSError):
        return False


def open_firewall():
    """Let phones on the network in, when this laptop uses the ufw firewall."""
    from web import server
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
    for _ in range(40):
        if healthy():
            break
        time.sleep(0.5)
    else:
        raise SystemExit(f"Everyword did not start. To see why: journalctl --user -u {SERVICE} -n 20")
    print("Everyword: running, and it starts by itself when you log in")
    open_firewall()
    link()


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
    print("Phone page:", "running" if healthy() else "NOT running. Try: everyword update")
    with store.connect() as db:
        total, words = db.execute("SELECT count(*), count(DISTINCT word) FROM lookups").fetchone()
    print(f"History: {total} lookups of {words} words, in {store.library()}")
    copies = backup.backups()
    print(f"Backups: {len(copies)}, newest {copies[-1].stem if copies else 'none yet'}, in {backup.folder()}")


def main():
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
        from web import server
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
