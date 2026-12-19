"""Exercise source provenance in real temporary Git repositories."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import build_ubuntu_deb as b

class SourceTests(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(["git", *args], text=True, stderr=subprocess.PIPE).strip()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, cwd)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        Path("Cargo.toml").write_text('[package]\nversion = "0.4.4"\n')
        Path("src").mkdir()
        Path("src/main.rs").write_text("initial")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.git("switch", "-qc", "review")
        Path("src/main.rs").write_text("tested")
        self.git("commit", "-qam", "tested")
        self.source = self.git("rev-parse", "HEAD")
        self.tree = self.git("rev-parse", "HEAD^{tree}")
        self.git("switch", "-q", "main")
        self.git("merge", "--squash", "review")
        self.git("commit", "-qm", "approved squash")
        self.merge = self.git("rev-parse", "HEAD")
        self.assertNotEqual(self.merge, self.source)
        self.assertEqual(self.git("rev-parse", "HEAD^{tree}"), self.tree)
        self.patcher = patch.multiple(b, SOURCE=self.source, SOURCE_MERGE=self.merge, SOURCE_TREE=self.tree)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_squash_with_identical_tree(self):
        self.assertEqual(b.verify_source(), "0.4.4")

    def test_docs_only(self):
        Path("README.md").write_text("docs")
        self.git("add", ".")
        self.git("commit", "-qm", "docs")
        self.assertEqual(b.verify_source(), "0.4.4")

    def test_changed_source(self):
        Path("src/main.rs").write_text("changed")
        self.git("commit", "-qam", "drift")
        with self.assertRaises(subprocess.CalledProcessError):
            b.verify_source()

    def test_wrong_tree(self):
        with patch.object(b, "SOURCE_TREE", "0" * 40):
            with self.assertRaises(ValueError):
                b.verify_source()

    def test_unapproved_history(self):
        self.git("switch", "-q", "review")
        with self.assertRaises(subprocess.CalledProcessError):
            b.verify_source()

if __name__ == "__main__":
    unittest.main()
