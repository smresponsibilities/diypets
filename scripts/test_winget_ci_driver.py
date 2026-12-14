import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from winget_ci_driver import EXES, hashes, with_driver


class DriverTransaction(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.install, self.driver, self.out = (root / n for n in ("installed [app]", "driver files", "evidence"))
        self.install.mkdir()
        self.driver.mkdir()
        for name in EXES:
            (self.install / name).write_bytes(name.encode())
        self.names = ("opengl32.dll", "driver [one].dll", "driver two.dll")
        for name in self.names:
            (self.driver / name).write_bytes(b"abc")
        self.before = hashes(self.install, EXES)

    def run_action(self, action):
        return with_driver(self.install, self.driver, self.out, action)

    def assert_clean(self):
        self.assertFalse(any((self.install / n).exists() for n in self.names))

    def test_success(self):
        def action():
            self.assertEqual(hashes(self.install, self.names), hashes(self.driver, self.names))
            return 42
        self.assertEqual(self.run_action(action), 42)
        self.assert_clean()
        for name in ("installed-executable-hashes.json", "installed-executable-hashes-after.json"):
            self.assertEqual(json.loads((self.out / name).read_text()), self.before)
        self.assertEqual(json.loads((self.out / "ci-software-gl.json").read_text()),
                         dict.fromkeys(self.names, hashlib.sha256(b"abc").hexdigest()))

    def test_capture_failure(self):
        def action():
            raise RuntimeError("capture failed")
        with self.assertRaisesRegex(RuntimeError, "capture failed"):
            self.run_action(action)
        self.assert_clean()
        self.assertEqual(hashes(self.install, EXES), self.before)

    def test_collision(self):
        path = self.install / "OPENGL32.DLL"
        path.write_bytes(b"packaged")
        with self.assertRaisesRegex(ValueError, "Refusing"):
            self.run_action(lambda: self.fail("unexpected capture"))
        self.assertEqual(path.read_bytes(), b"packaged")

    def test_mutation(self):
        with self.assertRaisesRegex(RuntimeError, "Installed executable changed"):
            self.run_action(lambda: (self.install / EXES[0]).write_bytes(b"changed"))
        self.assert_clean()

    def test_missing_executable(self):
        (self.install / EXES[0]).unlink()
        with self.assertRaisesRegex(ValueError, "Missing regular file"):
            self.run_action(lambda: self.fail("unexpected capture"))
        self.assert_clean()

    def test_missing_driver(self):
        (self.driver / self.names[0]).unlink()
        with self.assertRaisesRegex(ValueError, "Missing software OpenGL"):
            self.run_action(lambda: self.fail("unexpected capture"))
        self.assert_clean()


if __name__ == "__main__":
    unittest.main()
