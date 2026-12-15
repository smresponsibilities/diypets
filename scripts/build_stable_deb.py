#!/usr/bin/env python3
"""Build a stable Ubuntu amd64 DEB from the exact locally accepted archive.

No network, tag creation, publication, or previously published binary reuse.
The enclosing release workflow must have passed native acceptance first.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
from pathlib import Path
from audit_linux_abi import inspect

ARCHIVE = "diypets-x86_64-unknown-linux-gnu.tar.gz"
ROOT = ARCHIVE.removesuffix(".tar.gz")
NAMES = ("diypets", "diypets-settings", "diypets-creator")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def version_from_manifest(path):
    obj = tomllib.loads(path.read_text())["package"]
    v = obj["version"]
    if obj["name"] != "diypets" or not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", v):
        raise ValueError("Wrong package or unstable version")
    return v


def verify_archive(archive):
    checksum = archive.with_name(ARCHIVE + ".sha256")
    if archive.name != ARCHIVE or not archive.is_file() or archive.is_symlink() or not checksum.is_file() or checksum.is_symlink():
        raise ValueError("Wrong or nonregular archive/checksum")
    match = re.fullmatch(r"([0-9a-f]{64}) [ *]"+re.escape(ARCHIVE)+r"\r?\n?", checksum.read_text(encoding="ascii"))
    digest = sha(archive)
    if match is None or match.group(1) != digest:
        raise ValueError("Archive checksum mismatch")
    return digest


def extract(archive, dest):
    dest.mkdir()
    with tarfile.open(archive, "r:gz") as tar:
        seen = set()
        for m in tar.getmembers():
            p = Path(m.name)
            if p.is_absolute() or not p.parts or p.parts[0] != ROOT or ".." in p.parts or "\\" in m.name or not (m.isfile() or m.isdir()):
                raise ValueError("Unsafe or unexpected archive entry")
            if p in seen:
                raise ValueError("Duplicate archive entry")
            seen.add(p)
        tar.extractall(dest, filter="data")
    return dest / ROOT


def copy_file(src, dest, mode):
    if not src.is_file() or src.is_symlink():
        raise ValueError("Missing regular file: "+str(src))
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    dest.chmod(mode)


def build(archive, built, manifest, out):
    version = version_from_manifest(manifest)
    archive_digest = verify_archive(archive)
    out.mkdir(parents=True, exist_ok=False)
    out = out.resolve()
    commit = subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = extract(archive, work/"extracted")
        root = work/"package"
        bin_dir = root/"usr/lib/diypets"
        binary_digests = {}
        for name in NAMES:
            expected = sha(built/name)
            if sha(src/name) != expected:
                raise ValueError("Packaged binary differs from accepted build: "+name)
            inspect(src/name)
            binary_digests[name] = expected
            copy_file(src/name, bin_dir/name, 0o755)
        for name in ("assets", "catalog_icons"):
            if not (src/name).is_dir():
                raise ValueError("Missing packaged resources")
            shutil.copytree(src/name, bin_dir/name)
        for name in ("catalog.json", "CREDITS.md"):
            copy_file(src/name, bin_dir/name, 0o644)
        (bin_dir/".diypets-managed").touch()
        for name in ("README.md","LICENSE-MIT","LICENSE-APACHE"):
            copy_file(src/name, root/"usr/share/doc/diypets"/name, 0o644)
        (root/"usr/bin").mkdir(parents=True)
        for name,title in zip(NAMES,("DIYPets","DIYPets Settings","DIYPets Studio")):
            (root/"usr/bin"/name).symlink_to("../lib/diypets/"+name)
            desktop = root/"usr/share/applications"/(name+".desktop")
            desktop.parent.mkdir(parents=True,exist_ok=True)
            desktop.write_text(f"[Desktop Entry]\nType=Application\nName={title}\nExec={name}\nTerminal=false\nCategories=Utility;\n")
        debian = work/"debian"
        debian.mkdir()
        (debian/"control").write_text("Source: diypets\nSection: utils\nPriority: optional\nMaintainer: DIYPets maintainers <https://github.com/smresponsibilities/diypets>\n\nPackage: diypets\nArchitecture: amd64\nDescription: DIYPets desktop application\n")
        result = subprocess.check_output(["dpkg-shlibdeps","-O",*[f"-e{bin_dir/n}" for n in NAMES]], cwd=work, text=True)
        deps = [line.removeprefix("shlibs:Depends=") for line in result.splitlines() if line.startswith("shlibs:Depends=")]
        if len(deps)!=1 or not deps[0]:
            raise ValueError("No calculated ELF dependencies")
        depends = deps[0]+", libxkbcommon-x11-0, libgl1-mesa-dri, libegl1"
        control = root/"DEBIAN"
        control.mkdir()
        (control/"control").write_text(f"Package: diypets\nVersion: {version}-1\nArchitecture: amd64\nSection: utils\nPriority: optional\nMaintainer: DIYPets maintainers <https://github.com/smresponsibilities/diypets>\nDepends: {depends}\nHomepage: https://github.com/smresponsibilities/diypets\nDescription: DIYPets desktop mascot application\n")
        package = out/f"diypets_{version}-1_amd64.deb"
        subprocess.run(["dpkg-deb","--root-owner-group","--build",str(root),str(package)],check=True)
        subprocess.run(["dpkg-deb","--info",str(package)],check=True)
        digest = sha(package)
        package.with_name(package.name+".sha256").write_text(f"{digest}  {package.name}\n",encoding="ascii")
        (out/"source-evidence.json").write_text(json.dumps({"commit":commit,"version":version,"source_archive":archive.name,
            "archive_sha256":archive_digest,"binary_sha256":binary_digests,"package_sha256":digest,
            "package":package.name,"depends":depends,"target":"ubuntu-24.04-amd64","publication":False},indent=2)+"\n")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--built-dir",type=Path,required=True)
    p.add_argument("--manifest",type=Path,default=Path("Cargo.toml"))
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    build(args.archive,args.built_dir,args.manifest,args.out)
