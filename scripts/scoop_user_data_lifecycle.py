"""Independent real-Scoop lane; pin the manager and both public bucket revisions."""
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import tempfile

from winget_user_data_lifecycle import (
    ALIASES, FILES, NEW, OLD, ROOT, SETTINGS, check_bytes, check_doctor,
    check_host, read_fixture, require, run,
)

SCOOP = "b588a06e41d920d2123ec70aee682bae14935939"  # upstream v0.5.3
BUCKET = {
    OLD: ("3f93be6c222556991d8a37c74a9af7f3ce422c9d",
          "23ee5af95f21523be34964d5229bd5c48298a3372b5d7cce6bf227024d0eaadd"),
    NEW: ("77e82ef950054cf0a3911b667558c60083f4c3f8",
          "17a4aac3d4ccf9e3ee6c34296f4c5ff531a14bb79da535ce852d537dc5037e53"),
}


def checkout(path, repo, revision):
    if not path.exists():
        path.mkdir(parents=True)
        run(["git", "init", "--quiet"], path)
        run(["git", "remote", "add", "origin", f"https://github.com/{repo}.git"], path)
    run(["git", "fetch", "--quiet", "--depth=1", "origin", revision], path)
    run(["git", "checkout", "--quiet", "--detach", revision], path)
    require(run(["git", "rev-parse", "HEAD"], path).strip() == revision, "checkout mismatch")


def pin_bucket(path, version):
    ref, digest = BUCKET[version]
    checkout(path, "smresponsibilities/diypets-bucket", ref)
    manifest = json.loads((path / "bucket/diypets.json").read_text(encoding="utf-8-sig"))
    arch = manifest["architecture"]["64bit"]
    require(manifest["version"] == version and arch["hash"].lower() == digest
            and arch["url"] == f"https://github.com/smresponsibilities/diypets/releases/download/v{version}/diypets-x86_64-pc-windows-msvc.zip",
            "unexpected release in upstream bucket")


def main():
    check_host()
    data = Path(os.environ["APPDATA"]) / "diypets"
    require(not os.path.lexists(data) and not any(shutil.which(x) for x in ALIASES),
            "requires a fresh hosted VM without DIYPets")
    # Do not bootstrap with a remotely downloaded script or mutate a user's Scoop
    # install. Leave this dedicated tree to VM disposal; it may contain junctions.
    work = Path(tempfile.mkdtemp(prefix="scoop-ci-", dir=os.environ["RUNNER_TEMP"]))
    root, config = work / "scoop", work / "config"
    os.environ.update(SCOOP=str(root), SCOOP_GLOBAL=str(work / "global"), XDG_CONFIG_HOME=str(config))
    core = root / "apps/scoop/current"
    bucket = root / "buckets/diypets"
    checkout(core, "ScoopInstaller/Scoop", SCOOP)
    cfg = config / "scoop/config.json"
    cfg.parent.mkdir(parents=True)
    # Freeze the tested manager/bucket revisions. App updates remain enabled.
    cfg.write_text(json.dumps({"last_update": datetime.now().isoformat()}), encoding="utf-8")
    empty = work / "empty"
    empty.mkdir()
    aliases = [root / "shims" / name for name in ALIASES]

    def scoop(*args):
        run(["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-File",
             str(core / "bin/scoop.ps1"), *args], empty)

    def installed(version):
        require(all(p.is_file() for p in aliases), "expected three real Scoop shims")
        check_doctor(run([str(aliases[0]), "doctor"], empty, 45), data, version)
        check_bytes(data, before)
        require(run(["git", "rev-parse", "HEAD"], core).strip() == SCOOP, "manager drifted")
        require(run(["git", "rev-parse", "HEAD"], bucket).strip() == BUCKET[version][0], "bucket drifted")

    pin_bucket(bucket, OLD)
    scoop("install", "--no-update-scoop", "diypets/diypets")
    settings, pack = (data / rel for rel in FILES)
    pack.parent.mkdir(parents=True, exist_ok=False)
    with settings.open("xb") as f:
        f.write(SETTINGS)
    with pack.open("xb") as f:
        f.write((ROOT / "assets/highland_cow/deskpet.xml").read_bytes())
    before = read_fixture(data)
    installed(OLD)
    print("PASS: Scoop 0.4.2 reads seeded settings; pack SHA-256", before[FILES[1]], flush=True)
    pin_bucket(bucket, NEW)
    scoop("update", "diypets")
    installed(NEW)
    print("PASS: real Scoop upgrade to 0.4.4 preserved both files", flush=True)
    scoop("uninstall", "diypets")
    require(not any(map(os.path.lexists, aliases)), "Scoop uninstall left a shim")
    check_bytes(data, before)
    print("PASS: ordinary Scoop uninstall removed shims and preserved user data", flush=True)
    scoop("install", "--no-update-scoop", "diypets/diypets")
    installed(NEW)
    print("PASS: reinstalled 0.4.4 read the preserved settings; custom pack bytes verified", flush=True)


if __name__ == "__main__":
    main()
