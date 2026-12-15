import tempfile
import unittest
from pathlib import Path
from stage_aur_candidate import stage

class AurCandidateTests(unittest.TestCase):
    def test_exact_version_and_commit(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            manifest=root/"Cargo.toml"
            manifest.write_text('[package]\nname="diypets"\nversion="0.4.5"\n')
            commit="a"*40
            out=root/"aur"
            stage(commit,manifest,out)
            body=(out/"PKGBUILD").read_text()
            self.assertIn("pkgname=diypets\n",body)
            self.assertIn("pkgver=0.4.5\n",body)
            self.assertIn("_commit="+commit,body)
            self.assertIn("#commit=$_commit",body)
            self.assertIn('test "$(git rev-parse HEAD)" = "$_commit"',body)
            self.assertIn("cargo fetch --locked",body)
            self.assertIn("cargo build --frozen --release",body)
            self.assertIn("options=(\'!strip\' \'!debug\' \'!lto\')",body)
            self.assertIn(".diypets-managed",body)
            for i,bad in enumerate(["main","a"*39,"a"*40+";echo x","z"*40]):
                with self.assertRaises(ValueError):
                    stage(bad,manifest,root/f"bad{i}")
            manifest.write_text('[package]\nname="other"\nversion="0.4.5"\n')
            with self.assertRaises(ValueError):
                stage(commit,manifest,root/"wrong")

if __name__=="__main__":
    unittest.main()
