import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import audit_windows_package as audit


class PackageAuditTests(unittest.TestCase):
    def test_import_policy(self):
        self.assertEqual(audit.classify("VCRUNTIME140_1.DLL", set()), "Microsoft.VCRedist.2015+.x64")
        self.assertEqual(audit.classify("msvcp140.dll", set()), "Microsoft.VCRedist.2015+.x64")
        self.assertEqual(audit.classify("kernel32.dll", set()), "Windows OS")
        self.assertEqual(audit.classify("winspool.drv", set()), "Windows OS")
        self.assertEqual(audit.classify("api-ms-win-crt-runtime-l1-1-0.dll", set()), "Windows OS")
        self.assertEqual(audit.classify("vendor.dll", {"vendor.dll"}), "bundled")
        for dll in ("unknown.dll", "vcruntime140d.dll", "msvcp120.dll", "libgcc_s_seh-1.dll"):
            with self.assertRaises(ValueError):
                audit.classify(dll, set())

    def test_archive_and_delay_import_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive, checksum = root / "pkg.zip", root / "pkg.zip.sha256"
            def make(extra=None, missing=None):
                files = audit.EXES | {"readme.md", "license-mit", "license-apache", "credits.md",
                                      "catalog.json", "catalog_icons/dog.png"}
                files |= {f"assets/{p}/deskpet.xml" for p in audit.PACKS}
                if missing:
                    files.remove(missing)
                if extra:
                    files.add(extra)
                with zipfile.ZipFile(archive, "w") as z:
                    for file in files:
                        z.writestr(file, b"fixture")
                checksum.write_text(hashlib.sha256(archive.read_bytes()).hexdigest())
            tables = {"DIRECTORY_ENTRY_IMPORT": ["kernel32.dll"],
                      "DIRECTORY_ENTRY_DELAY_IMPORT": ["vcruntime140.dll"]}
            with patch.object(audit, "inspect_pe", return_value=tables):
                make()
                self.assertTrue(audit.audit(archive, checksum, True)["vc_runtime_required"])
                with self.assertRaisesRegex(ValueError, "undeclared|declared prerequisite"):
                    audit.audit(archive, checksum, False)
                checksum.write_text("0" * 64)
                with self.assertRaisesRegex(ValueError, "checksum"):
                    audit.audit(archive, checksum, True)
                make(missing="diypets-creator.exe")
                with self.assertRaisesRegex(ValueError, "Missing"):
                    audit.audit(archive, checksum, True)
                make(extra="../escape.dll")
                with self.assertRaisesRegex(ValueError, "Unsafe"):
                    audit.audit(archive, checksum, True)


if __name__ == "__main__":
    unittest.main()
