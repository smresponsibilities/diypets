"""Prepare a single DIYPets WinGet update from a complete published stable release.

Read-only discovery and verification. No submission token is needed or read here.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

from audit_windows_package import audit

REPO = "smresponsibilities/diypets"
UPSTREAM = "microsoft/winget-pkgs"
PACKAGE = "smresponsibilities.diypets"
ROOT = "manifests/s/smresponsibilities/diypets"
ARCHIVE = "diypets-x86_64-pc-windows-msvc.zip"
VC = "Microsoft.VCRedist.2015+.x64"
ALIASES = {"diypets", "diypets-settings", "diypets-creator"}
REQUIRED_ASSETS = {ARCHIVE, ARCHIVE + ".sha256", "diypets-aarch64-apple-darwin.tar.gz",
                   "diypets-aarch64-apple-darwin.tar.gz.sha256", "diypets-x86_64-unknown-linux-gnu.tar.gz",
                   "diypets-x86_64-unknown-linux-gnu.tar.gz.sha256", "diypets.skill"}
SUFFIXES = (".installer.yaml", ".locale.en-US.yaml", ".yaml")


def version_key(version):
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
        raise ValueError(f"Not a stable numeric version: {version}")
    return tuple(map(int, version.split(".")))


def api(path):
    request = urllib.request.Request("https://api.github.com/" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "DIYPets-WinGet",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    token = os.environ.get("GH_TOKEN")
    if token:
        request.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "DIYPets-WinGet"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def upstream_state(version):
    entries = api(f"repos/{UPSTREAM}/contents/{ROOT}?ref=master")
    versions = []
    for entry in entries:
        if entry["type"] == "dir":
            try:
                version_key(entry["name"])
            except ValueError:
                continue
            versions.append(entry["name"])
    if not versions:
        raise ValueError("Accepted DIYPets package history not found")
    latest = max(versions, key=version_key)
    if version_key(version) <= version_key(latest):
        return latest, "Already listed or superseded"
    query = urllib.parse.urlencode({"q": f"repo:{UPSTREAM} is:pr diypets", "per_page": 100})
    results = api("search/issues?" + query)
    if results.get("incomplete_results") or results.get("total_count", 0) > len(results.get("items", [])):
        raise ValueError("PR duplicate search is incomplete")
    for item in results["items"]:
        if item["state"] == "open":
            return latest, f"Existing DIYPets PR: {item['html_url']}"
        if re.search(r"(?<![\d.])" + re.escape(version) + r"(?![\d.])", item["title"]):
            return latest, f"Version already submitted: {item['html_url']}; review manually"
    return latest, None


def release_assets(release, version):
    if (release.get("tag_name") != "v" + version or release.get("draft") or release.get("prerelease")
            or not release.get("published_at")):
        raise ValueError("Expected matching published stable release")
    assets = {}
    for item in release["assets"]:
        if item["name"] in assets:
            raise ValueError("Duplicate release asset")
        assets[item["name"]] = item
    if not REQUIRED_ASSETS <= assets.keys():
        raise ValueError("Release asset set is incomplete")
    base = f"https://github.com/{REPO}/releases/download/v{version}/"
    for name in REQUIRED_ASSETS:
        if assets[name]["browser_download_url"] != base + name or assets[name].get("size", 0) <= 0:
            raise ValueError(f"Unexpected release asset metadata: {name}")
    return assets


def replace_field(text, name, value, old=None):
    pattern = r"(?m)^([ \t]*" + re.escape(name) + r": )[^\r\n]+$"
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        raise ValueError(f"Unexpected manifest field count: {name}")
    if old is not None and matches[0].group(0).split(": ", 1)[1] != old:
        raise ValueError(f"Unexpected original {name}")
    return re.sub(pattern, lambda match: match.group(1) + value, text)


def update_manifests(templates, previous, version, published, url, digest):
    if not re.fullmatch(r"[0-9A-F]{64}", digest):
        raise ValueError("Invalid SHA256")
    result = {}
    for suffix in SUFFIXES:
        content = templates[suffix]
        content = replace_field(content, "PackageIdentifier", PACKAGE, PACKAGE)
        content = replace_field(content, "PackageVersion", version, previous)
        if suffix == ".installer.yaml":
            if (set(re.findall(r"(?m)^\s+PortableCommandAlias: (\S+)$", content)) != ALIASES
                    or set(re.findall(r"(?m)^\s+- RelativeFilePath: (\S+)$", content)) != {a + ".exe" for a in ALIASES}
                    or not re.search(r"(?m)^\s+- PackageIdentifier: " + re.escape(VC) + "$", content)
                    or "Architecture: x64" not in content or "NestedInstallerType: portable" not in content
                    or "InstallerType: zip" not in content):
                raise ValueError("Accepted installer layout or dependency changed; review required")
            content = replace_field(content, "InstallerUrl", url)
            content = replace_field(content, "InstallerSha256", digest)
            content = replace_field(content, "ReleaseDate", published[:10])
        elif suffix == ".locale.en-US.yaml":
            content = replace_field(content, "ReleaseNotesUrl", f"https://github.com/{REPO}/releases/tag/v{version}")
        result[PACKAGE + suffix] = content
    return result


def read_templates(previous):
    result = {}
    for suffix in SUFFIXES:
        value = api(f"repos/{UPSTREAM}/contents/{ROOT}/{previous}/{PACKAGE}{suffix}?ref=master")
        result[suffix] = base64.b64decode(value["content"]).decode("utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="")
    parser.add_argument("--out", type=Path, default=Path("winget-out"))
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if args.version:
        version = args.version.removeprefix("v")
        version_key(version)
        release = api(f"repos/{REPO}/releases/tags/v{version}")
    else:
        release = api(f"repos/{REPO}/releases/latest")
        version = release["tag_name"].removeprefix("v")
        version_key(version)
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("Refusing unpublished or prerelease version")
    previous, skip = upstream_state(version)
    if skip:
        print(skip)
        if args.check_only:
            raise SystemExit(3)
        return
    if args.check_only:
        print(f"No duplicate submission for {version}")
        return
    assets = release_assets(release, version)
    args.out.mkdir(parents=True, exist_ok=False)
    archive = args.out / ARCHIVE
    checksum = args.out / (ARCHIVE + ".sha256")
    archive.write_bytes(download(assets[ARCHIVE]["browser_download_url"]))
    checksum.write_bytes(download(assets[ARCHIVE + ".sha256"]["browser_download_url"]))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if archive.stat().st_size != assets[ARCHIVE]["size"]:
        raise ValueError("Release asset size mismatch")
    if assets[ARCHIVE].get("digest") and assets[ARCHIVE]["digest"] != "sha256:" + digest:
        raise ValueError("Release asset digest mismatch")
    report = audit(archive, checksum, True)
    (args.out / "dependency-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    manifests = update_manifests(read_templates(previous), previous, version, release["published_at"],
                                 assets[ARCHIVE]["browser_download_url"], digest.upper())
    directory = args.out / "manifests" / ROOT / version
    directory.mkdir(parents=True)
    for name, content in manifests.items():
        (directory / name).write_text(content, encoding="utf-8")
    (args.out / "version.txt").write_text(version + "\n", encoding="ascii")
    print(f"Verified DIYPets {version}; SHA256 {digest}; previous WinGet version {previous}")


if __name__ == "__main__":
    main()
