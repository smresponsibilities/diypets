"""Real WinGet lifecycle; never run against an existing install/profile."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

PACKAGE = "smresponsibilities.diypets"
OLD, NEW = "0.4.2", "0.4.4"
ALIASES = ("diypets.exe", "diypets-settings.exe", "diypets-creator.exe")
PACK = "ci_lifecycle_pack"
FILES = ("settings.toml", f"packs/{PACK}/deskpet.xml")
SETTINGS = f'pet_pack = "{PACK}"\npet_size = 123\nwalk_speed = 11\n'.encode()
# The fresh hosted VM is destroyed after the job, including on failure.
# No recursive removal, elevation or package-manager --force / --purge.
ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_host():
    require(os.name == "nt" and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.environ.get("RUNNER_OS") == "Windows",
            "refusing to touch files outside a GitHub-hosted Windows runner")


def run(args, cwd, timeout=420):
    result = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=timeout, check=False)
    output = result.stdout.decode("utf-8", errors="replace")
    require(result.returncode == 0,
            f"{Path(args[0]).name} {args[1]} failed ({result.returncode}): {output[-3000:]}")
    return output


def read_fixture(data):
    return {rel: hashlib.sha256((data / rel).read_bytes()).hexdigest() for rel in FILES}


def check_bytes(data, before):
    now = read_fixture(data)
    require(now == before, "altered fixture: " + ", ".join(k for k in FILES if now[k] != before[k]))


def check_doctor(output, data, version):
    lines = [s.strip() for s in output.splitlines()]
    require(any(s.startswith(f"DIYPets Doctor v{version} (") for s in lines), "wrong installed version")
    paths = [s.split(":", 1)[1].strip() for s in lines if s.startswith("Config Path") and ":" in s]
    require(len(paths) == 1 and paths[0].casefold() == (str(data / FILES[0]) + " (exists=true)").casefold(),
            "installed program did not read the seeded user configuration")
    require(any(re.fullmatch(r'Active Herd\s*:\s*"ci_lifecycle_pack" \(extra=\[\]\)', s) for s in lines),
            "installed program did not select the custom pack")
    require(any(re.fullmatch(r'Size / Speed\s*:\s*123px / 11', s) for s in lines),
            "installed program did not load both nondefault settings")


def main():
    check_host()
    data = Path(os.environ["APPDATA"]) / "diypets"
    links = Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WinGet/Links"
    aliases = [links / name for name in ALIASES]
    require(not os.path.lexists(data) and not any(map(os.path.lexists, aliases))
            and not any(shutil.which(x) for x in ALIASES),
            "refusing to modify a pre-existing product/profile")
    winget = shutil.which("winget.exe")
    require(winget, "WinGet is not installed on the hosted runner")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as empty:
        def manager(action, version):
            args = [winget, action, "--id", PACKAGE, "--exact", "--source", "winget",
                    "--version", version, "--scope", "user", "--disable-interactivity",
                    "--accept-source-agreements"]
            if action != "uninstall":
                args.extend(["--accept-package-agreements", "--architecture", "x64"])
            run(args, empty)

        def installed(version):
            require(all(x.is_file() for x in aliases), "expected three manager-owned aliases")
            check_doctor(run([str(aliases[0]), "doctor"], empty, 45), data, version)
            check_bytes(data, before)

        manager("install", OLD)
        # Do not overwrite files placed by any installer, even on a hosted VM.
        settings, xml = (data / rel for rel in FILES)
        xml.parent.mkdir(parents=True, exist_ok=False)
        with settings.open("xb") as f:
            f.write(SETTINGS)
        with xml.open("xb") as f:
            f.write((ROOT / "assets/highland_cow/deskpet.xml").read_bytes())
        before = read_fixture(data)
        installed(OLD)
        print("PASS: installed 0.4.2 reads custom user settings; seeded pack SHA-256", before[FILES[1]], flush=True)
        manager("upgrade", NEW)
        installed(NEW)
        print("PASS: real upgrade to 0.4.4 preserved both files", flush=True)
        manager("uninstall", NEW)
        require(not any(map(os.path.lexists, aliases)), "WinGet uninstall left a command alias")
        check_bytes(data, before)
        print("PASS: ordinary uninstall removed aliases and preserved user data", flush=True)
        manager("install", NEW)
        installed(NEW)
        print("PASS: reinstalled 0.4.4 read the preserved settings; custom pack bytes verified", flush=True)


if __name__ == "__main__":
    main()
