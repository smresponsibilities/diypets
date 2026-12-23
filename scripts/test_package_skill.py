import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from package_skill import build_skill_archive

class SkillArchiveTests(unittest.TestCase):
    def test_identical_bytes_despite_checkout_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            src = root / "skills" / "diypets-creator"
            src.mkdir(parents=True)
            file = src / "SKILL.md"
            file.write_text("skill content", encoding="utf-8")
            first, second = root / "first.skill", root / "second.skill"
            with patch("package_skill.ROOT", str(root)), patch("package_skill.SKILL_SRC", str(src)):
                build_skill_archive(str(first))
                os.utime(file, (1700000000, 1700000000))
                os.chmod(file, 0o755)
                build_skill_archive(str(second))
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as archive:
                self.assertEqual(archive.namelist(), ["diypets-creator/SKILL.md"])
                self.assertEqual(archive.read(archive.namelist()[0]), b"skill content")

if __name__ == "__main__":
    unittest.main()
