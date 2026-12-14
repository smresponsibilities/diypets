"""Read-only distribution observations. Never a publication or acceptance gate."""
import base64
import datetime
import json
import os
import re
import urllib.request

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


def content(fetch, repo, path):
    obj = fetch(GH + repo + "/contents/" + path)
    if obj["path"] != path or obj["encoding"] != "base64":
        raise ValueError("wrong package file")
    return base64.b64decode(obj["content"]).decode("utf-8")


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
    def release():
        obj = fetch(GH + REPO + "/releases/latest")
        tag = obj["tag_name"]
        v = tag.removeprefix("v")
        version(v)
        if tag != "v" + v or obj["draft"] or obj["prerelease"] or obj["html_url"] != RELEASE + "/tag/" + tag:
            raise ValueError("wrong release")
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
                "archive_downloads": counts, "blockers": ["Archive checksums and binaries not verified by this inventory."]}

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
        return {"version": max(stable, key=version), "approval": "catalogued", "downloads": None}

    def scoop():
        obj = json.loads(content(fetch, "smresponsibilities/diypets-bucket", "bucket/diypets.json"))
        v = obj["version"]
        arch = obj["architecture"]["64bit"]
        if arch["url"] != RELEASE + "/download/v" + v + "/diypets-x86_64-pc-windows-msvc.zip" or not re.fullmatch(r"[0-9a-fA-F]{64}", arch["hash"]):
            raise ValueError("wrong Scoop asset identity")
        return {"version": v, "approval": "repository_manifest", "downloads": None}

    def brew():
        src = content(fetch, "smresponsibilities/homebrew-tap", "Formula/diypets.rb")
        if not re.search(r"^class Diypets < Formula$", src, re.M):
            raise ValueError("wrong formula")
        v, = re.findall(r'^\s*version "([^"]+)"$', src, re.M)
        urls = re.findall(r'^\s*url "([^"]+)"$', src, re.M)
        expected = {RELEASE + "/download/v" + v + "/" + a for a in ARCHIVES if not a.endswith(".zip")}
        if set(urls) != expected or len(urls) != 2:
            raise ValueError("wrong formula assets")
        return {"version": v, "approval": "tap_formula", "downloads": None}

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
    for name, source, blocker in [
        ("nix", "https://search.nixos.org/packages", "No verified package identity or registry adapter."),
        ("ubuntu_deb", RELEASE, "Candidate PR is not proof of a public DEB repository or release asset."),
    ]:
        rows[name] = {"source": source, "version": None, "observation": "unverified",
                      "version_relation": "unknown", "approval": "unknown", "downloads": None,
                      "native_acceptance": "unverified", "blockers": [blocker, NATIVE]}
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
