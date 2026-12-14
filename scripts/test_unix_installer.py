"""Offline installer contract tests. Fixtures are not GUI certification."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

SCRIPT = Path(__file__).resolve().parents[1] / "install.sh"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        stage = root / "diypets-x86_64-unknown-linux-gnu"
        stage.mkdir()
        (stage / "assets").mkdir()
        (stage / "catalog_icons").mkdir()
        (stage / "catalog.json").write_text("{}")
        for name in ("diypets", "diypets-settings", "diypets-creator"):
            shutil.copy2("/bin/true", stage / name)
        archive = root / "fixture.tar.gz"
        checksum = root / "fixture.sha256"
        with tarfile.open(archive, "w:gz") as out:
            out.add(stage, arcname=stage.name)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        checksum.write_text(digest + "\n")
        install = root / "installed"
        env = dict(os.environ, DIYPETS_LOCAL_ARCHIVE=str(archive),
                   DIYPETS_LOCAL_CHECKSUM=str(checksum),
                   DIYPETS_INSTALL_DIR=str(install))

        def run(**overrides):
            return subprocess.run(["bash", str(SCRIPT)], env=dict(env, **overrides),
                                  capture_output=True, text=True, timeout=30)

        result = run()
        assert result.returncode == 0, result.stderr
        assert (install / "diypets").is_file()
        sentinel = install / "sentinel"
        sentinel.write_text("preserve")
        old = (install / "diypets").read_bytes()

        def preserved():
            assert sentinel.read_text() == "preserve"
            assert (install / "diypets").read_bytes() == old

        checksum.write_text("0" * 64 + "\n")
        result = run()
        assert result.returncode != 0 and "SHA-256 verification failed" in result.stderr
        preserved()
        checksum.write_text(digest + "\n")
        result = run(DIYPETS_LOCAL_CHECKSUM="")
        assert result.returncode != 0 and "must be files" in result.stderr
        preserved()
        # Exercise ldd's real failure shape (exit zero but unresolved SONAME).
        mock = root / "mock"
        mock.mkdir()
        ldd = mock / "ldd"
        ldd.write_text("#!/bin/sh\nprintf 'libxdo.so.3 => not found\\n'\nexit 0\n")
        ldd.chmod(0o755)
        result = run(PATH=str(mock) + os.pathsep + os.environ["PATH"])
        assert result.returncode != 0 and "libxdo.so.3 => not found" in result.stderr
        assert "no files installed" in result.stderr
        preserved()
        print("Four installer contract checks passed.")


if __name__ == "__main__":
    main()
