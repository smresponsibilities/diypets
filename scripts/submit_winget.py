"""Submit verified manifests using an exact deterministic fork ref.
No force pushes, no replacement, no credential in command-line arguments.
"""
import argparse
import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

import prepare_winget as w

FORK = "smresponsibilities/winget-pkgs"


def api(path, method="GET", data=None):
    token = os.environ.get("WINGET_CREATE_GITHUB_TOKEN")
    if not token:
        raise ValueError("Configure WINGET_CREATE_GITHUB_TOKEN")
    request = urllib.request.Request("https://api.github.com/" + path,
        data=None if data is None else json.dumps(data).encode(), method=method,
        headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json", "X-GitHub-Api-Version": "2022-11-28",
                 "User-Agent": "DIYPets-WinGet"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def optional(path):
    try:
        return api(path)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def submit(directory, version, expected_digest):
    w.version_key(version)
    w.validate_schema(directory)
    if w.bundle_digest(directory) != expected_digest:
        raise ValueError("Manifest integrity mismatch")
    latest, skip = w.upstream_state(version)
    if skip:
        print(skip)
        return
    release = w.api(f"repos/{w.REPO}/releases/tags/v{version}")
    assets = w.release_assets(release, version)
    asset = assets[w.ARCHIVE]
    manifest = w.yaml.load((directory / (w.PACKAGE + ".installer.yaml")).read_text(encoding="utf-8"), Loader=w.yaml.BaseLoader)
    installer = manifest["Installers"][0]
    if manifest["PackageVersion"] != version or manifest["PackageIdentifier"] != w.PACKAGE:
        raise ValueError("Unexpected package identity")
    expected = installer["InstallerSha256"].lower()
    if asset.get("digest") != "sha256:" + expected:
        raise ValueError("Published asset digest missing or changed; refuse submission")
    if installer["InstallerUrl"] != asset["browser_download_url"]:
        raise ValueError("Published asset URL changed")
    identity = api("user")
    if identity["login"].lower() != "smresponsibilities":
        raise ValueError("Submission token must belong to fork owner")
    branch = "automation/diypets-" + version
    ref_path = f"repos/{FORK}/git/ref/heads/{branch}"
    target = f"{w.ROOT}/{version}"
    existing = optional(ref_path)
    if existing:
        # Recover a previously committed branch only when its PR diff and content
        # match exactly; never modify or overwrite an unexpected branch.
        sha = existing["object"]["sha"]
        comparison = api(f"repos/{w.UPSTREAM}/compare/master...smresponsibilities:{branch}")
        actual = {item["filename"] for item in comparison.get("files", [])}
        required = {target + "/" + path.name for path in directory.iterdir()}
        if actual != required or any(item["status"] != "added" for item in comparison["files"]):
            raise ValueError("Existing submission branch has unexpected changes")
        for path in directory.iterdir():
            remote = api(f"repos/{FORK}/contents/{target}/{path.name}?ref={sha}")
            if base64.b64decode(remote["content"]) != path.read_bytes():
                raise ValueError("Existing submission branch content differs")
    else:
        upstream = api(f"repos/{w.UPSTREAM}/git/ref/heads/master")["object"]["sha"]
        commit = api(f"repos/{w.UPSTREAM}/git/commits/{upstream}")
        entries = [{"path": target + "/" + path.name, "mode": "100644", "type": "blob",
                    "content": path.read_text(encoding="utf-8")} for path in sorted(directory.iterdir())]
        tree = api(f"repos/{FORK}/git/trees", "POST", {"base_tree": commit["tree"]["sha"], "tree": entries})["sha"]
        sha = api(f"repos/{FORK}/git/commits", "POST", {"message": f"Update {w.PACKAGE} to {version}",
                  "tree": tree, "parents": [upstream]})["sha"]
        api(f"repos/{FORK}/git/refs", "POST", {"ref": "refs/heads/" + branch, "sha": sha})
    # Recheck direct head and upstream before the only PR write.
    _, skip = w.upstream_state(version)
    if skip:
        print(skip)
        return
    pr = api(f"repos/{w.UPSTREAM}/pulls", "POST", {
        "title": f"New version: {w.PACKAGE} version {version}",
        "head": "smresponsibilities:" + branch, "base": "master", "maintainer_can_modify": True,
        "body": f"Update DIYPets to {version}. Windows ZIP SHA-256 and PE imports verified; packaged smoke tests and manifest validation passed.\n\nRelease: https://github.com/{w.REPO}/releases/tag/v{version}"})
    print("Submitted:", pr["html_url"])
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write(f"WinGet update PR: {pr['html_url']}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("version")
    parser.add_argument("digest")
    args = parser.parse_args()
    submit(args.directory, args.version, args.digest)
