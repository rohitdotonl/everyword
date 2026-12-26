"""Getting the dictionary on a new laptop, with a stand-in for GitHub's own command."""
import os
import shutil
import sys
import unittest
from unittest.mock import patch

from support import ROOT, HomeTest, sample

sys.path.insert(0, str(ROOT / "dictionary"))
import prepare


class Prepare(HomeTest):
    def setUp(self):
        super().setUp()
        source = self.home / "source"
        shutil.copytree(sample(), source)
        for name in prepare.FILES:
            if not (source / name).exists():
                (source / name).write_text("{}")
        (source / "public.sha256").write_text(
            "".join(f"{prepare.checksum(source / name)}  {name}\n" for name in prepare.BASE))
        self.packed = self.home / "release" / f"{prepare.COPY}.tar.gz"
        self.packed.parent.mkdir()
        prepare.pack(source, self.packed)
        self.data = self.home / "dictionary"
        tools = self.home / "tools"
        tools.mkdir()
        gh = tools / "gh"
        gh.write_text(f'#!/bin/sh\necho "$@" > "$HOME/gh.log"\ncp "{self.packed.parent}"/* "$9"\n')
        gh.chmod(0o755)
        os.environ["PATH"] = f"{tools}:{os.environ['PATH']}"

    def prepare(self):
        with patch("builtins.print"), patch.object(prepare, "build") as build:
            self.data.mkdir(exist_ok=True)  # As the real build does.
            build.side_effect = lambda data: [shutil.copy(self.home / "source" / name, data) for name in prepare.FILES]
            prepare.prepare(self.data)
        return build.called

    def test_the_finished_copy_is_used(self):
        self.assertFalse(self.prepare())
        self.assertIn(f"release download {prepare.COPY} --repo {prepare.REPOSITORY}", (self.home / "gh.log").read_text())
        self.assertTrue(all((self.data / name).is_file() for name in (*prepare.FILES, "SOURCES.txt")))
        self.assertFalse([path for path in self.data.iterdir() if path.name.startswith("tmp")])
        self.packed.unlink()
        self.assertFalse(self.prepare())  # It is here now, so nothing is fetched or built.

    def test_a_missing_or_broken_copy_is_built_instead(self):
        whole = self.packed.read_bytes()
        for bad in (None, b"", b"not an archive", whole[:len(whole) // 2]):
            with self.subTest(size=bad and len(bad)):
                shutil.rmtree(self.data, ignore_errors=True)
                self.packed.unlink(missing_ok=True)
                if bad is not None:
                    self.packed.write_bytes(bad)
                self.assertTrue(self.prepare())

    def test_a_changed_file_is_refused(self):
        source = self.home / "source"
        with (source / "lexicon.sqlite3").open("ab") as file:
            file.write(b"x")
        prepare.pack(source, self.packed)
        self.assertTrue(self.prepare())

    def test_without_the_github_command_it_is_built(self):
        with patch.object(prepare.shutil, "which", return_value=None):
            self.assertTrue(self.prepare())


if __name__ == "__main__":
    unittest.main()
