"""Prepare a single DIYPets WinGet update from a complete published stable release.

Read-only discovery and verification. No submission token is needed or read here.
"""
import argparse
import datetime
import time
import urllib.error
import base64
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

from audit_windows_package import audit
import yaml
import jsonschema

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
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (TimeoutError, urllib.error.URLError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)
    raise RuntimeError("API retry budget exhausted")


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
    # Direct fork-head lookup also catches recently created PRs before search indexing.
    head = urllib.parse.urlencode({"state": "all", "head": f"smresponsibilities:automation/diypets-{version}", "base": "master", "per_page": 100})
    direct = api(f"repos/{UPSTREAM}/pulls?{head}")
    if direct:
        return latest, f"Version already submitted: {direct[0]['html_url']}; review manually"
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


# Microsoft frozen schema revision (do not follow an unreviewed latest schema).
SCHEMA_REF = "794d29b57265de6508aae1fefb41839b7e7a1006"
SCHEMA_VERSION = "1.28.0"
SCHEMA_TYPES = {".installer.yaml": "installer", ".locale.en-US.yaml": "defaultLocale", ".yaml": "version"}


def validate_schema(directory):
    for suffix, kind in SCHEMA_TYPES.items():
        path = directory / (PACKAGE + suffix)
        data = path.read_text(encoding="utf-8")
        schema_url = f"https://raw.githubusercontent.com/microsoft/winget-cli/{SCHEMA_REF}/schemas/JSON/manifests/v{SCHEMA_VERSION}/manifest.{kind}.{SCHEMA_VERSION}.json"
        schema = json.loads(download(schema_url))
        manifest = yaml.load(data, Loader=yaml.BaseLoader)
        if manifest["ManifestVersion"] != SCHEMA_VERSION or manifest["ManifestType"] != kind:
            raise ValueError("Unreviewed manifest schema or type")
        # Upstream schema uses string scalars for the fields in this package.
        if data.splitlines()[0] != ("# yaml-language-server: $schema=" + schema["$id"].replace(".defaultlocale.", ".defaultLocale.")):
            raise ValueError("Schema header does not match official frozen schema ID")
        jsonschema.Draft7Validator(schema).validate(manifest)
    print("All three manifest files passed the frozen official Microsoft JSON schemas")


def bundle_digest(directory):
    expected = {PACKAGE + suffix for suffix in SUFFIXES}
    actual = {p.name for p in directory.iterdir()}
    if actual != expected or any(not p.is_file() or p.is_symlink() for p in directory.iterdir()):
        raise ValueError("Unexpected manifest file inventory")
    return hashlib.sha256(json.dumps({name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                                     for name in sorted(expected)}, sort_keys=True).encode()).hexdigest()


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
    parser.add_argument("--ci-fixture", action="store_true", help="Read-only PR regression against known historical release")
    parser.add_argument("--desktop-test", action="store_true", help="Read-only local installation even if already listed")
    parser.add_argument("--validate-dir", type=Path)
    parser.add_argument("--expected-digest", default="")
    args = parser.parse_args()
    if args.validate_dir:
        validate_schema(args.validate_dir)
        digest = bundle_digest(args.validate_dir)
        if args.expected_digest and digest != args.expected_digest:
            raise ValueError("Manifest bundle integrity mismatch")
        print(digest)
        return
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
    if args.desktop_test:
        if args.check_only or args.ci_fixture or version_key(version) < version_key("0.4.2"):
            raise ValueError("Desktop test requires a compatible stable template and no submission checks")
        previous, skip = "0.4.2", None
    elif args.ci_fixture:
        if version != "0.4.3" or args.check_only or os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
            raise ValueError("Historical fixture is restricted to PR dry runs")
        previous, skip = "0.4.2", None
    else:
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
    if assets[ARCHIVE].get("digest") != "sha256:" + digest:
        raise ValueError("Release asset digest mismatch")
    report = audit(archive, checksum, True)
    (args.out / "dependency-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    manifests = update_manifests(read_templates(previous), previous, version, release["published_at"],
                                 assets[ARCHIVE]["browser_download_url"], digest.upper())
    directory = args.out / ROOT / version
    directory.mkdir(parents=True)
    for suffix, kind in SCHEMA_TYPES.items():
        name = PACKAGE + suffix
        content = manifests[name]
        schema_url = f"https://raw.githubusercontent.com/microsoft/winget-cli/{SCHEMA_REF}/schemas/JSON/manifests/v{SCHEMA_VERSION}/manifest.{kind}.{SCHEMA_VERSION}.json"
        schema = json.loads(download(schema_url))
        lines = content.splitlines()
        if not lines or not lines[0].startswith("# yaml-language-server: $schema="):
            raise ValueError("Missing accepted upstream schema header")
        lines[0] = "# yaml-language-server: $schema=" + schema["$id"].replace(".defaultlocale.", ".defaultLocale.")
        (directory / name).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    validate_schema(directory)
    (args.out / "manifest-digest.txt").write_text(bundle_digest(directory) + "\n", encoding="ascii")
    (args.out / "version.txt").write_text(version + "\n", encoding="ascii")
    print(f"Verified DIYPets {version}; SHA256 {digest}; previous WinGet version {previous}")


if __name__ == "__main__":
    main()
