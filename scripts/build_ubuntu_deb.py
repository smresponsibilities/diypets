#!/usr/bin/env python3
"""Create an Ubuntu 24.04 amd64 package from a pinned published Linux archive."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
import urllib.request
from pathlib import Path
from audit_linux_abi import inspect

APP = "diypets"
REPO = "smresponsibilities/diypets"
SOURCE = "e7a3f98046af43aaf654da735c470be8a06ff79b"
VERSION = "0.4.4"
ARCHIVE_SHA256 = "4bec0b5ef5a8664cbc4be40c12ad70b3bc5f7d616ad6cefa618f293a4c791c0e"
CHECKSUM_SHA256 = "75b5c4e2f8dbb9f0d77c7e3956ac2074f26a472a48101195f695cdf7a4019b12"
ARCHIVE = "diypets-x86_64-unknown-linux-gnu.tar.gz"
NAMES = ("diypets", "diypets-settings", "diypets-creator")

def api(endpoint):
    return subprocess.check_output(["gh", "api", endpoint], timeout=180)

def fetch(out):
    tag = json.loads(api(f"repos/{REPO}/git/ref/tags/v{VERSION}"))
    if tag["object"] != {"sha": SOURCE, "type": "commit", "url": f"https://api.github.com/repos/{REPO}/git/commits/{SOURCE}"}:
        raise ValueError("Published source tag changed")
    release = json.loads(api(f"repos/{REPO}/releases/tags/v{VERSION}"))
    if release["tag_name"] != f"v{VERSION}" or release["draft"] or release["prerelease"] or not release["published_at"]:
        raise ValueError("Expected published stable release")
    assets = {}
    for asset in release["assets"]:
        if asset["name"] in assets:
            raise ValueError("Duplicate release asset")
        assets[asset["name"]] = asset
    for name, expected in ((ARCHIVE, ARCHIVE_SHA256), (ARCHIVE + ".sha256", CHECKSUM_SHA256)):
        asset = assets[name]
        url = f"https://github.com/{REPO}/releases/download/v{VERSION}/{name}"
        if asset["browser_download_url"] != url or asset.get("digest") != "sha256:" + expected:
            raise ValueError("Published asset identity changed")
        with urllib.request.urlopen(url, timeout=180) as response:
            data = response.read(asset["size"] + 1)
        if len(data) != asset["size"] or hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Published asset integrity mismatch")
        (out / name).write_bytes(data)
    checksum = (out / (ARCHIVE + ".sha256")).read_text(encoding="ascii").split()
    if checksum != [ARCHIVE_SHA256, ARCHIVE]:
        raise ValueError("Published checksum mismatch")
    return out / ARCHIVE, ARCHIVE_SHA256

def extract(path, dest):
    dest.mkdir()
    with tarfile.open(path, "r:gz") as t:
        seen = set()
        for m in t.getmembers():
            p = Path(m.name)
            if p.is_absolute() or ".." in p.parts or "\\" in m.name or not (m.isfile() or m.isdir()):
                raise ValueError("Unsafe archive entry")
            if p in seen:
                raise ValueError("Duplicate archive entry")
            seen.add(p)
        t.extractall(dest, filter="data")
    return dest if APP == "clickless" else dest / "diypets-x86_64-unknown-linux-gnu"

def copy_file(source, target, mode):
    if not source.is_file() or source.is_symlink():
        raise ValueError(f"Missing regular file: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    target.chmod(mode)

def build(out):
    # The package targets the pinned released tag, not this branch's source.
    subprocess.run(["git", "merge-base", "--is-ancestor", SOURCE, "HEAD"], check=True)
    tagged_manifest = subprocess.check_output(["git", "show", f"{SOURCE}:Cargo.toml"], text=True)
    version = tomllib.loads(tagged_manifest)["package"]["version"]
    if version != VERSION:
        raise ValueError("Source tag version mismatch")
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError("Invalid version")
    out.mkdir(parents=True, exist_ok=False)
    out = out.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        archive, sha = fetch(work)
        src = extract(archive, work/"extract")
        for n in NAMES:
            inspect(src/n)
        root = work/"package"
        bin_dir = root/("usr/bin" if APP == "clickless" else "usr/lib/diypets")
        for n in NAMES:
            copy_file(src/n, bin_dir/n, 0o755)
        doc = root/f"usr/share/doc/{APP}"
        for n in ("README.md", "LICENSE-MIT", "LICENSE-APACHE"):
            copy_file(src/n, doc/n, 0o644)
        if APP == "clickless":
            copy_file(src/"clickless.desktop", root/"usr/share/applications/clickless.desktop", 0o644)
            icons = list((src/"icons/hicolor").glob("*/apps/clickless.png"))
            if not icons:
                raise ValueError("Missing release icons")
            for icon in icons:
                copy_file(icon, root/"usr/share"/icon.relative_to(src), 0o644)
        else:
            for name in ("assets", "catalog_icons"):
                if not (src/name).is_dir():
                    raise ValueError("Missing bundled assets")
                shutil.copytree(src/name, bin_dir/name)
            for n in ("catalog.json", "CREDITS.md"):
                copy_file(src/n, bin_dir/n, 0o644)
            (root/"usr/bin").mkdir(parents=True)
            for n in NAMES:
                (root/"usr/bin"/n).symlink_to(f"../lib/diypets/{n}")
            for n,title in zip(NAMES, ("DIYPets", "DIYPets Settings", "DIYPets Studio")):
                desktop = root/f"usr/share/applications/{n}.desktop"
                desktop.parent.mkdir(parents=True, exist_ok=True)
                desktop.write_text(f"[Desktop Entry]\nType=Application\nName={title}\nExec={n}\nTerminal=false\nCategories=Utility;\n")
        # Derive shared-library version dependencies from every shipped ELF.
        debian = work/"debian"
        debian.mkdir()
        (debian/"control").write_text(f"Source: {APP}\nSection: utils\nPriority: optional\nMaintainer: Shivam Mahajan <sm.responsibilities@gmail.com>\n\nPackage: {APP}\nArchitecture: amd64\nDescription: {APP} desktop application\n")
        result = subprocess.check_output(["dpkg-shlibdeps", "-O", *[f"-e{bin_dir/n}" for n in NAMES]], cwd=work, text=True)
        matches = [l.removeprefix("shlibs:Depends=") for l in result.splitlines() if l.startswith("shlibs:Depends=")]
        if len(matches) != 1 or not matches[0]:
            raise ValueError("Missing shared library dependency calculation")
        # Runtime-loaded libraries are not necessarily in ELF DT_NEEDED.
        extra = "libxkbcommon-x11-0, libgl1-mesa-dri, libegl1" + (", mesa-vulkan-drivers" if APP == "clickless" else "")
        control = root/"DEBIAN"
        control.mkdir()
        (control/"control").write_text(
            f"Package: {APP}\nVersion: {version}-1\nArchitecture: amd64\nSection: utils\nPriority: optional\n"
            f"Maintainer: Shivam Mahajan <sm.responsibilities@gmail.com>\nDepends: {matches[0]}, {extra}\n"
            f"Homepage: https://github.com/{REPO}\nDescription: {APP} desktop application\n"
            " Upstream published stable archive for Ubuntu 24.04 x86-64.\n")
        # No privileged maintainer scripts, input permission changes, or autostart.
        package = out/f"{APP}_{version}-1_amd64.deb"
        subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(root), str(package)], check=True)
        subprocess.run(["dpkg-deb", "--info", str(package)], check=True)
        evidence = {"source_tag": f"v{VERSION}", "source_sha": SOURCE, "archive_sha256": sha,
                    "package_sha256": hashlib.sha256(package.read_bytes()).hexdigest(), "version": version,
                    "depends": matches[0] + ", " + extra, "target": "ubuntu-24.04-amd64", "publication": False}
        (out/"source-evidence.json").write_text(json.dumps(evidence, indent=2)+"\n")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    build(p.parse_args().out)
