"""Make sure the dictionary data is on this computer.

Data from an earlier LexCore or Lemma install is used as it is and never changed.
Otherwise the data is downloaded, checked and built once, which takes about 10 minutes.
"""
import hashlib
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "engine")]

from lexcore import LexCore, data_path

BASE = ("lexicon.sqlite3", "metadata.sqlite3")


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(data):
    """Return the kind of data installed, after a real lookup."""
    with LexCore(data, use_senses=False) as reader:
        if not reader.lookup("dictionary", limit=1).get("groups"):
            raise ValueError("The dictionary could not find a test word")
        return reader.data_profile


def build(data, inputs=None):
    from builders import discovery, full, grammar, public

    data.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=data) as folder:
        stage = Path(folder)
        full.build(stage, inputs)
        # Other indexes are tied to these checksums, so the receipt comes first.
        (stage / "public.sha256").write_text(
            "".join(f"{checksum(stage / name)}  {name}\n" for name in BASE))
        discovery.build(stage)
        grammar.build(stage)
        check(stage)
        # The two base files are what prepare() looks for, so they go last.
        for name in ("public.sha256", "parents.sqlite3", "discovery.sqlite3", "grammar.json", *BASE):
            if (stage / name).exists():
                os.replace(stage / name, data / name)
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
        print("Dictionary: downloading and building it, about 10 minutes", flush=True)
        build(data)
    if check(data) == "oewn":
        print("Dictionary: this is the small version, without word frequencies, so advice on rare words will be poor")


if __name__ == "__main__":
    try:
        prepare()
    except (OSError, ValueError) as error:
        raise SystemExit(f"The dictionary is not ready. {error}") from error
