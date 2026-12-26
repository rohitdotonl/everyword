"""Everyword on this laptop: install, start, connect a phone, update, back up, restore."""
import argparse
from datetime import date, timedelta
from getpass import getpass
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "dictionary/engine")]

from learning import backup, offsite, store, sync
from omarchy import client
from web import link as clouds
from web import qrcodegen, server
from web.server import SERVICE

PANEL_ID = "everyword.panel"
UFW_SETTINGS = Path("/etc/ufw/ufw.conf")
UNIT = """[Unit]
Description=Everyword

[Service]
Environment="PATH={path}"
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
    if cloud := clouds.Cloud.saved():
        address = cloud.sign_in()
        print("\nScan this with your phone's camera and open it in Firefox:\n")
        draw(address)
        print(f"\n  {address}\n")
        print("It signs in one phone or browser, once, in the next 10 minutes. For another one, run this again.")
        return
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
    unit.write_text(UNIT.format(python=sys.executable, script=ROOT / "everyword.py",
                                path=os.environ.get("PATH", os.defpath).replace("%", "%%")))
    command = Path.home() / ".local/bin/everyword"
    command.parent.mkdir(parents=True, exist_ok=True)
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{ROOT / "everyword.py"}" "$@"\n')
    command.chmod(0o755)
    run("systemctl", "--user", "daemon-reload")
    run("systemctl", "--user", "enable", "--quiet", SERVICE)
    run("systemctl", "--user", "restart", SERVICE)
    in_cloud = store.cloud_file().exists()
    if not (running() if in_cloud else server.wait_until_healthy()):
        raise SystemExit(f"Everyword did not start. To see why: journalctl --user -u {SERVICE} -n 20")
    print("Everyword: running, and it starts by itself when you log in")
    install_panel()
    weekly_copy()
    if not in_cloud:  # Phones on the Wi-Fi connect to this laptop.
        open_firewall()
        link()


def weekly_copy():
    """Send the weekly copy if it is time, and say how it went."""
    try:
        if offsite.due():
            offsite.copy()
        if offsite.marker().exists():
            print(f"Weekly copy: newest {offsite.marker().read_text()[:10]}, in your private GitHub repository {offsite.REPOSITORY}")
        else:
            print("Weekly copy: starts when you have words")
    except (offsite.Failed, sqlite3.Error, OSError, RuntimeError) as error:
        print(f"Weekly copy: NOT made. {error}\n  Everything else works. If GitHub is signed out, run: gh auth login")


def running():
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", SERVICE]).returncode == 0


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


def cloud(address=None, keep=None, off=False):
    """Move to the cloud, repair the connection, or come back to the laptop."""
    saved = clouds.Cloud.saved()
    if off:
        if not saved:
            raise SystemExit("Everyword is on this laptop already.")
        saved.sync()  # Bring the newest words here first, or stop.
        run("systemctl", "--user", "stop", SERVICE)
        try:
            store.cloud_file().unlink()
        finally:
            run("systemctl", "--user", "start", SERVICE)
        print("Everyword is on this laptop again, with all your words. To connect your phone: everyword link\n"
              "The cloud still has its copy, but it is no longer kept up to date.")
        return
    if address:
        there = clouds.Cloud(clouds.check_address(address), getpass("Paste the key (it stays invisible), then Enter: ").strip())
    elif saved:
        there = saved
    else:
        raise SystemExit("Add the address of your cloud, such as: everyword cloud https://everyword-abcd.onrender.com")
    ready = there.hello()["ready"]
    print("Sending the dictionary. This is needed once, and takes a few minutes")
    try:
        there.send_dictionary(lambda done: print(f"\r  {done:.0%}", end="", flush=True))
        print("\r  done")
    except clouds.Unreachable as error:
        if not ready:
            raise
        print(f"\r  The cloud keeps the dictionary it has. {error}")
    if saved and saved.address == there.address and not keep:
        there.remember()
        there.sync()
        print("The cloud and this laptop have the same words")
    else:
        run("systemctl", "--user", "stop", SERVICE)
        try:
            kept = clouds.move_in(there, keep)
        finally:
            run("systemctl", "--user", "start", SERVICE)
        print("Your words are in the cloud. Every row was compared and is the same" if kept == "laptop"
              else "This laptop now has the words from the cloud")
        print(f"A copy from before is in {backup.folder() / 'before-cloud.sqlite3'}")
    run("systemctl", "--user", "restart", SERVICE)  # So it uses the key given just now.
    link()


def bring_back(cloud):
    """Replace a damaged file on this laptop with the cloud's words, which are the newest."""
    run("systemctl", "--user", "stop", SERVICE)
    try:
        broken, kept = store.library(), backup.folder() / "damaged.sqlite3"
        kept.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        broken.replace(kept)
        for extra in ("-journal", "-wal", "-shm"):
            broken.with_name(broken.name + extra).unlink(missing_ok=True)
        clouds.move_in(cloud, "cloud")
    finally:
        run("systemctl", "--user", "start", SERVICE)
    print(f"The words on this laptop were damaged, so they came back from the cloud. The damaged file is {kept}")


def restore(name, github=False):
    source = None
    if github:
        name, source = offsite.fetch()
    cloud = clouds.Cloud.saved()
    if cloud and store.library().exists() and not backup.healthy(store.library()):
        bring_back(cloud)
        if not (name or source):
            return
    if cloud:
        cloud.sync()  # So the copy kept from before is complete. Without the cloud, stop here.
    run("systemctl", "--user", "stop", SERVICE)
    try:
        backup.restore(name, source)
        print(f"Restored the words from {name or backup.backups()[-1].stem}")
        if cloud:
            with store.connect() as db:
                db.execute("DELETE FROM changes")  # From before the restore.
            cloud.give()
            print("The cloud has the same words now")
        print(f"The words from before are kept in {backup.folder() / 'before-restore.sqlite3'}")
    finally:
        run("systemctl", "--user", "start", SERVICE)


def status():
    if cloud := clouds.Cloud.saved():
        print("Laptop:", "running" if running() else "NOT running. Try: everyword update")
        try:
            cloud.sync()
            print(f"Cloud: connected, and it has the same words as this laptop, at {cloud.address}")
            newest = cloud.hello().get("backup")
            late = not newest or newest < str(date.today() - timedelta(days=2))
            print(f"Backups in the cloud: {'NOT up to date, ' if late else ''}newest {newest or 'none yet'}")
        except (clouds.Unreachable, sync.Refused) as error:
            print(f"Cloud: NOT up to date. {error}\n  Changes waiting on this laptop: {len(sync.waiting())}")
    else:
        print("Phone page:", "running" if server.healthy() else "NOT running. Try: everyword update")
    try:
        with store.connect() as db:
            total, words = db.execute("SELECT count(*), count(DISTINCT word) FROM lookups").fetchone()
        print(f"History: {total} lookups of {words} words, in {store.library()}")
    except (sqlite3.Error, RuntimeError) as error:
        print(f"History: CANNOT be opened ({error}). To put back the newest backup: everyword restore")
    copies = backup.backups()
    print(f"Backups: {len(copies)}, newest {copies[-1].stem if copies else 'none yet'}, in {backup.folder()}")
    weekly_copy()


def serve():
    """Run the phone page, or keep up with the cloud when that is in use."""
    cloud = clouds.Cloud.saved()
    if not cloud:
        return server.serve()
    app = server.Everyword()

    def every_hour():
        while True:
            app.housekeeping()
            offsite.weekly()
            time.sleep(3600)

    threading.Thread(target=every_hour, daemon=True).start()
    clouds.follow(cloud)


def main():
    if sys.argv[1:2] == ["panel"]:  # Used by the Omarchy panel. Its words can start with a dash.
        raise SystemExit(client.main(sys.argv[2:]))
    parser = argparse.ArgumentParser(prog="everyword", description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True, metavar="action")
    for name, text in (("link", "show the code that opens Everyword on your phone"),
                       ("status", "check that everything is working"),
                       ("cloud", "move to the cloud, so the phone works when the laptop is off"),
                       ("update", "get the newest version"),
                       ("restore", "put back a backup"),
                       ("install", "set everything up, and repair it if needed"),
                       ("serve", "keep Everyword running (the laptop does this by itself)")):
        action = actions.add_parser(name, help=text)
        if name == "restore":
            action.add_argument("date", nargs="?", help="such as 2027-01-31. The newest if left out")
            action.add_argument("--github", action="store_true", help="use the newest weekly copy from GitHub")
        if name == "cloud":
            action.add_argument("address", nargs="?", help="such as https://everyword-abcd.onrender.com")
            action.add_argument("--keep", choices=("cloud", "laptop"), help="whose words to keep, when both have some")
            action.add_argument("--off", action="store_true", help="go back to using only this laptop")
    args = parser.parse_args()
    if args.action == "serve":
        serve()
    elif args.action == "cloud":
        cloud(args.address, args.keep, args.off)
    elif args.action == "restore":
        restore(args.date, args.github)
    else:
        globals()[args.action]()


if __name__ == "__main__":
    try:
        main()
    except (clouds.Unreachable, sync.Refused, offsite.Failed) as error:
        raise SystemExit(str(error)) from error
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"This step failed: {' '.join(map(str, error.cmd))}") from error
