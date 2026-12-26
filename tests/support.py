"""Shared setup: a small dictionary, and a temporary folder for the saved words."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "dictionary/engine"), str(ROOT / "dictionary/tests")]

from lexcore import LexCore, data_path

_sample = None


def sample():
    """Build the 80-word test dictionary once per run."""
    global _sample
    if _sample is None:
        import sample as builder
        from builders import discovery
        _sample = TemporaryDirectory()
        builder.build(_sample.name)
        discovery.build(_sample.name)
    return _sample.name


def full_dictionary():
    """Return the folder of the full dictionary, or None when it is not installed."""
    try:
        with LexCore(data_path(), use_senses=False) as reader:
            return data_path() if reader.data_profile == "enriched" else None
    except Exception:
        return None


FULL = full_dictionary()  # Looked up now, because each test gets its own empty home.


def panel_data():
    return FULL or sample()


def facts(pos, zipf, *tags):
    return {"pos": pos, "zipf": zipf, "tags": list(tags), "learners": False, "phrase": False}


class HomeTest(unittest.TestCase):
    """Give each test its own empty home, so real words are never touched."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "EVERYWORD_", "DICTIONARY_", "GH_", "GITHUB_TOKEN"))}
        environment = patch.dict(os.environ, dict(clean, HOME=folder.name), clear=True)
        environment.start()
        self.addCleanup(environment.stop)
