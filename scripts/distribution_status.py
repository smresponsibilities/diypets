"""Read-only distribution observations. Never a publication or acceptance gate."""
import base64
import datetime
import json
import os
import re
import urllib.request
import tomllib

REPO = "smresponsibilities/diypets"
GH = "https://api.github.com/repos/"
RELEASE = "https://github.com/" + REPO + "/releases"
ARCHIVES = {
    "diypets-x86_64-pc-windows-msvc.zip",
    "diypets-aarch64-apple-darwin.tar.gz",
    "diypets-x86_64-unknown-linux-gnu.tar.gz",
}
NATIVE = "Native install/launch/capture/upgrade/uninstall evidence not assessed by this report."


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", value):
        raise ValueError("expected stable numeric version")
    return tuple(map(int, value.split(".")))


def get(url):
    headers = {"User-Agent": "diypets-distribution-status/1", "Accept": "application/json"}
    if url.startswith(GH) and os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def content(fetch, repo, path, ref=None):
    obj = fetch(GH + repo + "/contents/" + path + ("?ref=" + ref if ref else ""))
    if obj["path"] != path or obj["encoding"] != "base64":
        raise ValueError("wrong package file")
    return base64.b64decode(obj["content"]).decode("utf-8")


def release_digests(obj, v):
    """Bind server-provided digests to the exact stable release and asset URLs."""
    version(v)
    tag = "v" + v
    if obj["tag_name"] != tag or obj["draft"] is not False or obj["prerelease"] is not False or obj["html_url"] != RELEASE + "/tag/" + tag:
        raise ValueError("wrong release identity")
    result = {}
    for asset in obj["assets"]:
        name = asset["name"]
        if name not in ARCHIVES:
            continue
        if name in result or asset["browser_download_url"] != RELEASE + "/download/" + tag + "/" + name:
            raise ValueError("wrong archive identity")
        digest = asset.get("digest")
        if digest is not None and (not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest)):
            raise ValueError("invalid release digest")
        result[name] = digest[7:].lower() if digest else None
    if set(result) != ARCHIVES:
        raise ValueError("incomplete release")
    return result


def match_manifest_digests(expected, claimed):
    """Metadata comparison only, never a binary or installation verification."""
    if not claimed or not set(claimed) <= set(expected):
        raise ValueError("unexpected package assets")
    missing = False
    for name, digest in claimed.items():
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise ValueError("invalid manifest digest")
        if expected[name] is None:
            missing = True
        elif expected[name] != digest.lower():
            raise ValueError("manifest digest differs from release")
    return "unverified_missing_release_digest" if missing else "matched_release_metadata"


def relation(current, target):
    if target is None:
        return "unknown"
    a, b = version(current), version(target)
    return "current" if a == b else "behind" if a < b else "ahead"


def channel(source, read, target):
    try:
        row = read()
        if row.get("version") is not None:
            row["version_relation"] = relation(row["version"], target)
        else:
            row["version_relation"] = "unknown"
        return {"source": source, "observation": "observed", **row,
                "native_acceptance": "unverified", "blockers": row.get("blockers", []) + [NATIVE]}
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        return {"source": source, "observation": "unavailable", "version": None,
                "version_relation": "unknown", "approval": "unknown", "downloads": None,
                "native_acceptance": "unverified", "blockers": [type(exc).__name__, NATIVE]}


def pr(fetch, repo, number):
    url = "https://github.com/" + repo + "/pull/" + str(number)
    try:
        obj = fetch(GH + repo + "/pulls/" + str(number))
        if obj["html_url"] != url or obj["number"] != number:
            raise ValueError("wrong PR")
        status = "merged" if obj["merged"] else "draft" if obj["state"] == "open" and obj["draft"] else obj["state"]
        return {"url": url, "status": status}
    except (OSError, ValueError, TypeError, KeyError):
        return {"url": url, "status": "unknown"}


def collect(fetch=get):
    digests = {}
    releases = {}

    def check_assets(v, claimed):
        version(v)
        if v not in digests:
            digests[v] = release_digests(fetch(GH + REPO + "/releases/tags/v" + v), v)
        return match_manifest_digests(digests[v], claimed)

    def release():
        obj = fetch(GH + REPO + "/releases/latest")
        tag = obj["tag_name"]
        v = tag.removeprefix("v")
        version(v)
        if tag != "v" + v or obj["draft"] or obj["prerelease"] or obj["html_url"] != RELEASE + "/tag/" + tag:
            raise ValueError("wrong release")
        digests[v] = release_digests(obj, v)
        releases[v] = obj
        counts = {}
        for asset in obj["assets"]:
            name = asset["name"]
            if name in ARCHIVES:
                if name in counts or asset["browser_download_url"] != RELEASE + "/download/" + tag + "/" + name:
                    raise ValueError("wrong archive identity")
                count = asset["download_count"]
                if type(count) is not int or count < 0:
                    raise ValueError("invalid count")
                counts[name] = count
        if set(counts) != ARCHIVES:
            raise ValueError("incomplete release")
        return {"version": v, "approval": "published", "downloads": sum(counts.values()),
                "archive_downloads": counts, "release_metadata_digests": digests[v],
                "blockers": ["Archive bytes and checksum file contents not verified by this inventory."]}

    github = channel(RELEASE, release, None)
    target = github["version"]
    if target:
        github["version_relation"] = "current"

    def crate():
        obj = fetch("https://crates.io/api/v1/crates/diypets")["crate"]
        if obj["id"] != "diypets":
            raise ValueError("wrong crate")
        v = obj["max_stable_version"]
        return {"version": v, "approval": "published", "downloads": obj["downloads"]}

    wingpath = "manifests/s/smresponsibilities/diypets"
    def winget():
        rows = fetch(GH + "microsoft/winget-pkgs/contents/" + wingpath)
        versions = [x["name"] for x in rows if x["type"] == "dir" and x["path"] == wingpath + "/" + x["name"]]
        stable = [v for v in versions if re.fullmatch(r"\d+\.\d+\.\d+", v)]
        v = max(stable, key=version)
        src = content(fetch, "microsoft/winget-pkgs", wingpath + "/" + v + "/smresponsibilities.diypets.installer.yaml")
        # Only the package root and the single direct installer entry are
        # authoritative; nested dependency PackageIdentifier fields are not.
        # Accept the current canonical manifest structure, fail closed on
        # unsupported layouts, and never infer a version from nested fields.
        lines = src.splitlines()
        def single(prefix, key):
            pattern = re.compile(re.escape(prefix + key + ":") + r"[ \t]*([^\r\n]+)")
            values = [match.group(1).strip() for line in lines
                      if (match := pattern.fullmatch(line))]
            if len(values) != 1:
                raise ValueError("ambiguous WinGet installer manifest")
            return values[0]
        if sum(line == "Installers:" for line in lines) != 1 or sum(line.startswith("  - ") for line in lines) != 1:
            raise ValueError("unsupported WinGet installer layout")
        name = "diypets-x86_64-pc-windows-msvc.zip"
        if single("", "PackageIdentifier") != "smresponsibilities.diypets" or single("", "PackageVersion") != v or single("  - ", "Architecture") != "x64" or single("    ", "InstallerUrl") != RELEASE + "/download/v" + v + "/" + name:
            raise ValueError("wrong WinGet installer identity")
        integrity = check_assets(v, {name: single("    ", "InstallerSha256")})
        return {"version": v, "approval": "catalogued", "downloads": None, "asset_integrity": integrity}

    def scoop():
        obj = json.loads(content(fetch, "smresponsibilities/diypets-bucket", "bucket/diypets.json"))
        v = obj["version"]
        arch = obj["architecture"]["64bit"]
        if arch["url"] != RELEASE + "/download/v" + v + "/diypets-x86_64-pc-windows-msvc.zip" or not re.fullmatch(r"[0-9a-fA-F]{64}", arch["hash"]):
            raise ValueError("wrong Scoop asset identity")
        integrity = check_assets(v, {"diypets-x86_64-pc-windows-msvc.zip": arch["hash"]})
        return {"version": v, "approval": "repository_manifest", "downloads": None, "asset_integrity": integrity}

    def brew():
        src = content(fetch, "smresponsibilities/homebrew-tap", "Formula/diypets.rb")
        if not re.search(r"^class Diypets < Formula$", src, re.M):
            raise ValueError("wrong formula")
        v, = re.findall(r'^\s*version "([^"]+)"$', src, re.M)
        urls = re.findall(r'^\s*url "([^"]+)"$', src, re.M)
        expected = {RELEASE + "/download/v" + v + "/" + a for a in ARCHIVES if not a.endswith(".zip")}
        if set(urls) != expected or len(urls) != 2:
            raise ValueError("wrong formula assets")
        pairs = re.findall(r'^\s*url "([^"]+)"\s*\n\s*sha256 "([^"]+)"$', src, re.M)
        if len(pairs) != 2 or {url for url, _ in pairs} != expected:
            raise ValueError("missing or ambiguous formula digests")
        integrity = check_assets(v, {url.rsplit("/", 1)[1]: digest for url, digest in pairs})
        return {"version": v, "approval": "tap_formula", "downloads": None, "asset_integrity": integrity}

    def aur():
        obj = fetch("https://aur.archlinux.org/rpc/v5/info/diypets-bin")
        rows = obj["results"]
        if not rows:
            return {"version": None, "approval": "not_listed", "downloads": None}
        row, = rows
        if row["Name"] != "diypets-bin":
            raise ValueError("wrong AUR package")
        v = row["Version"]
        match = re.fullmatch(r"(\d+\.\d+\.\d+)-\d+(?:\.\d+)?", v)
        return {"version": match.group(1) if match else None, "package_version": v,
                "approval": "listed", "downloads": None}

    rows = {"github": github}
    for name, source, read in [
        ("crates_io", "https://crates.io/crates/diypets", crate),
        ("winget", "https://github.com/microsoft/winget-pkgs/tree/master/" + wingpath, winget),
        ("scoop", "https://github.com/smresponsibilities/diypets-bucket", scoop),
        ("homebrew", "https://github.com/smresponsibilities/homebrew-tap", brew),
        ("aur", "https://aur.archlinux.org/packages/diypets-bin", aur),
    ]:
        rows[name] = channel(source, read, target)
    rows["scoop"]["submission"] = pr(fetch, "smresponsibilities/diypets-bucket", 1)
    rows["homebrew"]["submission"] = pr(fetch, "smresponsibilities/homebrew-tap", 1)
    def nix():
        if target is None:
            raise ValueError("no verified stable release")
        ref = "v" + target
        flake = content(fetch, REPO, "flake.nix", ref)
        manifest = tomllib.loads(content(fetch, REPO, "Cargo.toml", ref))["package"]
        if manifest["name"] != "diypets" or manifest["version"] != target:
            raise ValueError("wrong tagged Cargo identity")
        if len(re.findall(r'^\s*pname = "diypets";$', flake, re.M)) != 1:
            raise ValueError("wrong flake package identity")
        fields = re.findall(r'^\s*version = (.+);$', flake, re.M)
        if len(fields) != 1:
            raise ValueError("ambiguous flake version")
        field = fields[0]
        if field == "(builtins.fromTOML (builtins.readFile ./Cargo.toml)).package.version":
            v = manifest["version"]
        else:
            match = re.fullmatch(r'"([^"]+)"', field)
            if not match:
                raise ValueError("unsupported flake version expression")
            v = match.group(1)
        version(v)
        return {"version": v, "approval": "official_tagged_flake", "downloads": None,
                "blockers": ["Tag metadata only; nixpkgs listing, profile and build availability not verified."]}

    def deb():
        if target is None:
            raise ValueError("no verified stable release")
        obj = releases[target]
        package = "diypets_"+target+"-1_amd64.deb"
        required = {package, package+".sha256"}
        present = {}
        for a in obj["assets"]:
            name = a["name"]
            if name not in required:
                continue
            if name in present or a["browser_download_url"] != RELEASE+"/download/v"+target+"/"+name:
                raise ValueError("wrong DEB release asset identity")
            if a["state"] != "uploaded" or type(a["size"]) is not int or a["size"] <= 0 or not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", a["digest"] or ""):
                raise ValueError("invalid DEB asset metadata")
            present[name] = a["digest"][7:].lower()
        if set(present) != required:
            return {"version": None, "approval": "not_listed", "downloads": None,
                    "blockers": ["No complete official DEB/checksum asset pair for the latest stable release."]}
        return {"version": target, "approval": "official_release_asset", "downloads": None,
                "release_metadata_digests": present,
                "blockers": ["APT repository availability, checksum bytes and package installation not verified."]}

    rows["nix"] = channel("https://github.com/"+REPO+"/releases", nix, target)
    rows["ubuntu_deb"] = channel(RELEASE, deb, target)
    rows["ubuntu_deb"]["submission"] = pr(fetch, REPO, 89)
    try:
        repo = fetch(GH + REPO)
        stars = repo["stargazers_count"]
        if repo["full_name"] != REPO or type(stars) is not int or stars < 0:
            raise ValueError("wrong repo")
    except (OSError, ValueError, TypeError, KeyError):
        stars = None
    return {"schema_version": 1, "observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "repository": REPO, "github_stars": stars, "release_version": target,
            "publication_authorized": False, "channels": rows}


if __name__ == "__main__":
    print(json.dumps(collect(), indent=2, sort_keys=True))
