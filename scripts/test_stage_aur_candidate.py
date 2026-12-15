import tempfile
import unittest
from pathlib import Path
from build_stable_deb import ARCHIVE,sha
from stage_aur_candidate import stage

class AurCandidateTests(unittest.TestCase):
    def test_exact_version_and_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            archive=root/ARCHIVE
            archive.write_bytes(b"archive")
            checksum=archive.with_name(ARCHIVE+".sha256")
            checksum.write_text(f"{sha(archive)}  {ARCHIVE}\n")
            manifest=root/"Cargo.toml"
            manifest.write_text('[package]\nname="diypets"\nversion="0.4.5"\n')
            out=root/"aur"
            stage(archive,manifest,out)
            body=(out/"PKGBUILD").read_text()
            self.assertIn("pkgver=0.4.5\n",body)
            self.assertIn("v0.4.5/"+ARCHIVE,body)
            self.assertIn("sha256sums=('"+sha(archive)+"')",body)
            self.assertIn(".diypets-managed",body)
            archive.write_bytes(b"modified")
            with self.assertRaises(ValueError):
                stage(archive,manifest,root/"bad")
            manifest.write_text('[package]\nname="other"\nversion="0.4.5"\n')
            with self.assertRaises(ValueError):
                stage(archive,manifest,root/"bad2")

if __name__=="__main__":
    unittest.main()
