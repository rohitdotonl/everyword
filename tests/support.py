"""Shared setup: a small dictionary, and a temporary folder for the saved words."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "dictionary/engine"), str(ROOT / "dictionary/tests")]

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


def facts(pos, zipf, *tags):
    return {"pos": pos, "zipf": zipf, "tags": list(tags), "learners": False, "phrase": False}


class HomeTest(unittest.TestCase):
    """Give each test its own empty home, so real words are never touched."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "EVERYWORD_", "DICTIONARY_"))}
        environment = patch.dict(os.environ, dict(clean, HOME=folder.name), clear=True)
        environment.start()
        self.addCleanup(environment.stop)
