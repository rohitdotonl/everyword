"""Losslessly repack an enriched v2 lexicon in a fresh staging file."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import random
import sqlite3
from tempfile import TemporaryDirectory
import zlib

from lexcore import codec


def train(db):
    # Sample across the file without loading the full dictionary into memory.
    samples = [zlib.decompress(row[0]) for row in db.execute(
        "select entry from entries where rowid % 97 = 0 order by rowid limit 16000")]
    if not samples:
        samples = [zlib.decompress(row[0]) for row in db.execute(
            "select entry from entries order by rowid limit 96")]
    if not samples:
        raise ValueError("Empty lexicon")
    try:
        from compression import zstd
    except ImportError:
        pass
    else:
        if len(samples) >= 1000 and sum(map(len, samples)) >= 1_000_000:
            return zstd.train_dict(samples, 32768).dict_content
    # Python 3.11–3.13 and small fixtures. Both paths use standard zlib at runtime.
    # Nearby records often have very similar forms. Spread the seed across the file.
    subset = random.Random(1027).sample(samples, min(160, len(samples)))
    return b"".join(subset)[-32768:]


def encode(db, dictionary):
    template = zlib.compressobj(6, zlib.DEFLATED, 15, 6, zdict=dictionary)
    for rowid, blob in db.execute("select rowid,entry from entries order by rowid"):
        stream = template.copy()
        yield stream.compress(zlib.decompress(blob)) + stream.flush(), rowid


def verify(old, new):
    if new.execute("pragma integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Invalid packed lexicon")
    decode = codec.decoder(new)
    sql = "select rowid,key,word,entry from entries order by rowid"
    for before, after in zip(old.execute(sql), new.execute(sql), strict=True):
        if before[:3] != after[:3] or zlib.decompress(before[3]) != decode(after[3]):
            raise ValueError(f"Entry mismatch at row {before[0]}")
    for name in ("forms", "usage_hints", "supplements", "combinations"):
        sql = f"select * from {name} order by 1,2"
        if any(a != b for a, b in zip(old.execute(sql), new.execute(sql), strict=True)):
            raise ValueError(f"Changed table: {name}")


def prepare(source, candidate):
    """Only publish a fully checked file. Never open the source for writing."""
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as old:
        if old.execute("pragma user_version").fetchone()[0] != 2 or old.execute(
                "select 1 from sqlite_master where name='reading_list'").fetchone():
            raise ValueError("Expected an enriched version 2 lexicon")
        if candidate.exists():
            raise FileExistsError(candidate)
        dictionary = train(old)
        with TemporaryDirectory(dir=candidate.parent) as work:
            tmp = Path(work) / "lexicon.sqlite3"
            with closing(sqlite3.connect(tmp)) as new:
                old.backup(new)
                new.executescript("""
                    pragma journal_mode=off;
                    pragma synchronous=off;
                    pragma cache_size=-64000;
                    create table entry_codec(id integer primary key, dictionary blob, sha256 text);
                    pragma user_version=3;
                """)
                new.execute("insert into entry_codec values(1,?,?)",
                            (dictionary, hashlib.sha256(dictionary).hexdigest()))
                new.executemany("update entries set entry=? where rowid=?", encode(old, dictionary))
                new.commit()
                new.execute("vacuum")
                verify(old, new)
            candidate.hardlink_to(tmp)
