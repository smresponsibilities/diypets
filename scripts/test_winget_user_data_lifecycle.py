import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import winget_user_data_lifecycle as gate


class TestLifecycle(unittest.TestCase):
    def test_nonhosted_is_rejected(self):
        with patch.dict(gate.os.environ, {}, clear=True), self.assertRaises(RuntimeError):
            gate.check_host()

    def test_missing_or_changed_pack_or_settings_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            for rel in gate.FILES:
                p = data / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"original")
            before = gate.read_fixture(data)
            gate.check_bytes(data, before)
            for rel in gate.FILES:
                p = data / rel
                p.write_bytes(b"altered")
                with self.assertRaises(RuntimeError):
                    gate.check_bytes(data, before)
                p.unlink()
                with self.assertRaises(FileNotFoundError):
                    gate.check_bytes(data, before)
                p.write_bytes(b"original")

    def test_doctor_fails_for_wrong_version_file_pack_or_values(self):
        data = Path("profile") / "diypets"
        output = (f"DIYPets Doctor v0.4.4 (abcd)\n Config Path      : {data / gate.FILES[0]} (exists=true)\n"
                  ' Active Herd : "ci_lifecycle_pack" (extra=[])\n Size / Speed : 123px / 11\n')
        gate.check_doctor(output, data, "0.4.4")
        for old, new in [("0.4.4", "0.4.2"), ("settings.toml", "other.toml"),
                         ("ci_lifecycle_pack", "highland_cow"), ("123px", "96px")]:
            with self.assertRaises(RuntimeError):
                gate.check_doctor(output.replace(old, new), data, "0.4.4")


if __name__ == "__main__":
    unittest.main()
