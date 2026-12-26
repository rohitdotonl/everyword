"""Make sure the dictionary data is on this computer.

Data from an earlier LexCore or Lemma install is used as it is and never changed.
Otherwise a finished copy is downloaded from this project's private GitHub releases.
Without that copy, the data is built from its public sources, which takes about 10 minutes.
Those sources change and disappear, so the build may stop working one day.
"""
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import zlib

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "engine")]

from lexcore import LexCore, data_path

BASE = ("lexicon.sqlite3", "metadata.sqlite3")
# The two base files are what prepare() looks for, so they go last.
FILES = ("public.sha256", "parents.sqlite3", "discovery.sqlite3", "grammar.json", *BASE)
REPOSITORY = "rohitdotonl/everyword"
COPY = "dictionary-1"  # The release with the finished copy. Raise the number when the builders change.


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(data):
    """Return the kind of data installed, after a real lookup."""
    with LexCore(data, use_senses=False) as reader:
        if not reader.lookup("dictionary", limit=1).get("groups"):
            raise ValueError("The dictionary could not find a test word")
        return reader.data_profile


def publish(stage, data):
    """Check a finished dictionary, then put it in its place."""
    check(stage)
    for name in FILES:
        if (stage / name).exists():
            os.replace(stage / name, data / name)


def pack(data, target):
    """Write the finished dictionary to one file, for the release."""
    with tarfile.open(target, "w:gz", compresslevel=6) as archive:
        for name in FILES:
            archive.add(Path(data) / name, name)


def download(data):
    """Fetch the finished copy with GitHub's own command, which is already signed in. Return False if that fails."""
    if not shutil.which("gh"):
        return False
    data.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=data) as folder:
        stage = Path(folder)
        packed = stage / f"{COPY}.tar.gz"
        try:
            subprocess.run(["gh", "release", "download", COPY, "--repo", REPOSITORY,
                            "--pattern", packed.name, "--dir", folder], check=True)
            with tarfile.open(packed) as archive:
                for name in FILES:
                    archive.extract(name, stage, filter="data")
            for line in (stage / "public.sha256").read_text().splitlines():
                wanted, name = line.split()
                if checksum(stage / name) != wanted:
                    raise ValueError(f"{name} did not arrive whole")
            publish(stage, data)
        except (OSError, EOFError, KeyError, ValueError, sqlite3.Error, zlib.error, tarfile.TarError,
                subprocess.CalledProcessError) as error:
            print(f"Dictionary: the finished copy could not be used ({error})", flush=True)
            return False
    return True


def build(data, inputs=None):
    from builders import discovery, full, grammar

    data.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=data) as folder:
        stage = Path(folder)
        full.build(stage, inputs)
        # Other indexes are tied to these checksums, so the receipt comes first.
        (stage / "public.sha256").write_text(
            "".join(f"{checksum(stage / name)}  {name}\n" for name in BASE))
        discovery.build(stage)
        grammar.build(stage)
        publish(stage, data)


def credit(data):
    """Keep the sources' names and licences beside the dictionary."""
    from builders import public

    public.copy_notices(data)
    (data / "SOURCES.txt").write_bytes((ROOT / "SOURCES.txt").read_bytes())
    (data / "sources").mkdir(exist_ok=True)
    for path in (ROOT / "docs/sources").glob("*.txt"):
        (data / "sources" / path.name).write_bytes(path.read_bytes())


def prepare(data=None):
    data = Path(data or data_path())
    present = [(data / name).is_file() for name in BASE]
    if any(present) and not all(present):
        raise SystemExit(f"The dictionary in {data} is incomplete. Move that folder away and try again.")
    if all(present):
        print("Dictionary: using the one already on this computer")
    else:
        print("Dictionary: downloading the finished copy", flush=True)
        if not download(data):
            print("Dictionary: building it from its sources instead, about 10 minutes", flush=True)
            build(data)
        credit(data)
    if check(data) == "oewn":
        print("Dictionary: this is the small version, without word frequencies, so advice on rare words will be poor")


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["--pack"]:
            pack(data_path(), sys.argv[2])
        else:
            prepare()
    except (OSError, ValueError) as error:
        raise SystemExit(f"The dictionary is not ready. {error}") from error
