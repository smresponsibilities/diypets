import io
import tarfile
import tempfile
import unittest
from pathlib import Path
from build_stable_deb import ARCHIVE,ROOT,extract,sha,verify_archive,version_from_manifest

class StableDebTests(unittest.TestCase):
    def test_version_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"Cargo.toml"
            for name,version,ok in [("diypets","0.4.5",True),("other","0.4.5",False),("diypets","0.4.5-rc.1",False),("diypets","0.04.5",False)]:
                p.write_text(f'[package]\nname="{name}"\nversion="{version}"\n')
                if ok:
                    self.assertEqual(version_from_manifest(p),version)
                else:
                    with self.assertRaises(ValueError):
                        version_from_manifest(p)

    def test_archive_checksum_and_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/ARCHIVE
            a.write_bytes(b"fixture")
            checksum=a.with_name(a.name+".sha256")
            correct=f"{sha(a)}  {a.name}\n"
            checksum.write_text(correct)
            self.assertEqual(verify_archive(a),sha(a))
            for bad in [correct.replace(a.name,"other.tar.gz"),"0"*64+"  "+a.name+"\n",correct+correct]:
                checksum.write_text(bad)
                with self.assertRaises(ValueError):
                    verify_archive(a)
            checksum.write_text(correct)
            a.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify_archive(a)

    def test_tar_paths_and_links(self):
        for entries,ok in [
            ([(ROOT+"/file",tarfile.REGTYPE)],True),
            ([("../outside",tarfile.REGTYPE)],False),
            ([("/absolute",tarfile.REGTYPE)],False),
            ([("other/file",tarfile.REGTYPE)],False),
            ([(ROOT+"/link",tarfile.SYMTYPE)],False),
            ([(ROOT+"/file",tarfile.REGTYPE)]*2,False),
        ]:
            with self.subTest(entries=entries), tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp)
                a=base/ARCHIVE
                with tarfile.open(a,"w:gz") as t:
                    for name,kind in entries:
                        m=tarfile.TarInfo(name);m.type=kind
                        if kind==tarfile.REGTYPE:
                            m.size=1;t.addfile(m,io.BytesIO(b"x"))
                        else:
                            m.linkname="../outside";t.addfile(m)
                if ok:
                    self.assertEqual((extract(a,base/"out")/"file").read_bytes(),b"x")
                else:
                    with self.assertRaises(ValueError):
                        extract(a,base/"out")

if __name__=="__main__":
    unittest.main()
