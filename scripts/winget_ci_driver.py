"""Temporarily provision verified CI software graphics, never change shipped binaries."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

EXES = ("diypets.exe", "diypets-settings.exe", "diypets-creator.exe")


def hashes(root, names):
    records = {}
    for name in names:
        if Path(name).name != name or name.casefold() in (n.casefold() for n in records):
            raise ValueError(f"Unsafe or duplicate filename: {name}")
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing regular file: {path}")
        with path.open("rb") as f:
            records[name] = hashlib.file_digest(f, "sha256").hexdigest()
    return records


def evidence(path, records):
    with path.open("x", encoding="utf-8") as f:
        json.dump(records, f, indent=2, sort_keys=True)
        f.write("\n")


def with_driver(install, driver, out, action):
    install, driver, out = (Path(p).resolve() for p in (install, driver, out))
    if install == driver or not install.is_dir() or not driver.is_dir():
        raise ValueError("Expected separate installed app and driver directories")
    out.mkdir(parents=True, exist_ok=True)
    before = hashes(install, EXES)
    names = sorted(p.name for p in driver.iterdir() if p.suffix.casefold() == ".dll")
    if "opengl32.dll" not in {n.casefold() for n in names}:
        raise ValueError("Missing software OpenGL driver")
    expected = hashes(driver, names)
    occupied = {p.name.casefold() for p in install.iterdir()}
    if any(n.casefold() in occupied for n in names):
        raise ValueError("Refusing to replace packaged DLL")
    evidence(out / "installed-executable-hashes.json", before)
    injected = []
    try:
        for name in names:
            dst = install / name
            # Exclusive creation also rejects a collision after preflight.
            with (driver / name).open("rb") as src, dst.open("xb") as dest:
                injected.append(dst)
                shutil.copyfileobj(src, dest)
        actual = hashes(install, names)
        if actual != expected:
            raise ValueError("Injected driver hash mismatch")
        evidence(out / "ci-software-gl.json", actual)
        return action()
    finally:
        errors = []
        for path in reversed(injected):
            try:
                path.unlink()
            except OSError as exc:
                errors.append(str(exc))
        try:
            after = hashes(install, EXES)
            evidence(out / "installed-executable-hashes-after.json", after)
            if after != before:
                errors.append("Installed executable changed")
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
        if errors:
            raise RuntimeError("; ".join(errors))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--install", type=Path, required=True)
    p.add_argument("--driver", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--capture", type=Path, required=True)
    a = p.parse_args()
    env = dict(os.environ, GALLIUM_DRIVER="llvmpipe", LIBGL_ALWAYS_SOFTWARE="1")
    def capture():
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File",
                        str(a.capture.resolve()), "-App", "diypets", "-InstallDir",
                        str(a.install.resolve()), "-OutputDir", str(a.out.resolve())],
                       env=env, check=True, timeout=300)
    with_driver(a.install, a.driver, a.out, capture)


if __name__ == "__main__":
    main()
