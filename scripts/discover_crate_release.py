"""Read-only discovery of stable GitHub release and crates.io registry state."""
import argparse
import json
import os
import re
import urllib.error
import urllib.request

REPO = "smresponsibilities/diypets"
ARCHIVES = ("diypets-x86_64-pc-windows-msvc.zip",
            "diypets-aarch64-apple-darwin.tar.gz",
            "diypets-x86_64-unknown-linux-gnu.tar.gz")
REQUIRED = set(ARCHIVES) | {name + ".sha256" for name in ARCHIVES} | {"diypets.skill", "SHA256SUMS.txt"}


def version_tuple(value):
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", value):
        raise ValueError("Expected stable numeric version")
    return tuple(map(int, value.split(".")))


def get(url, github=False):
    headers = {"User-Agent": "DIYPets-release-automation/1.0"}
    if github and os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
        return response.read()


def choose(release, registry):
    version = release["tag_name"].removeprefix("v")
    target = version_tuple(version)
    if release["tag_name"] != "v" + version or release["draft"] or release["prerelease"] or not release["published_at"]:
        raise ValueError("Expected published stable release")
    assets = {a["name"]: a for a in release["assets"]}
    if len(assets) != len(release["assets"]):
        raise ValueError("Duplicate assets")
    if not REQUIRED <= assets.keys():
        raise ValueError("Release must have passed complete release assembly, including SHA256SUMS.txt")
    for name in REQUIRED:
        a = assets[name]
        if (a["browser_download_url"] != f"https://github.com/{REPO}/releases/download/v{version}/{name}"
                or a["size"] <= 0 or not re.fullmatch(r"sha256:[0-9a-f]{64}", a.get("digest") or "")):
            raise ValueError(f"Unverified release asset metadata: {name}")
    for item in registry:
        if item["vers"] == version:
            if item.get("yanked"):
                raise ValueError("Version is yanked; do not automatically republish")
            return version, False, "already published"
    stable = [version_tuple(item["vers"]) for item in registry
              if re.fullmatch(r"\d+\.\d+\.\d+", item["vers"])]
    if stable and max(stable) >= target:
        return version, False, "registry already has a newer stable version"
    return version, True, "unpublished stable version"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default="")
    args = parser.parse_args()
    if args.version:
        version_tuple(args.version)
    path = "tags/v" + args.version if args.version else "latest"
    release = json.loads(get(f"https://api.github.com/repos/{REPO}/releases/{path}", github=True))
    registry = [json.loads(line) for line in get("https://index.crates.io/di/yp/diypets").splitlines() if line.strip()]
    version, publish, reason = choose(release, registry)
    print(f"crates.io: {version}: {reason}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"version={version}\npublish={str(publish).lower()}\n")


if __name__ == "__main__":
    main()
