#!/usr/bin/env python3
"""Download the pilot models only after license-row and SHA-256 verification."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = ROOT / "packs/pilot-3d/manifest.json"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "DIYPets-CC0-asset-pilot/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status} for {url}")
        return response.read()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    proof = fetch(manifest["license_proof_url"]).decode("utf-8")
    ref = manifest["source_commit"]
    if ref not in manifest["license_proof_url"]:
        raise RuntimeError("License proof URL is not pinned to the declared source commit")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for asset in manifest["assets"]:
        row = re.compile(
            rf"\|\s*`{re.escape(asset['source_pack'])}`\s*\|[^|]+\|\s*CC0-1\.0\s*\|",
            re.IGNORECASE,
        )
        if not row.search(proof):
            raise RuntimeError(f"No CC0-1.0 proof row for {asset['source_pack']}")
        if ref not in asset["source_url"] or not asset["source_url"].endswith("/public/glb/" + asset["source_file"]):
            raise RuntimeError(f"Unpinned or mismatched source URL for {asset['id']}")

        data = fetch(asset["source_url"])
        digest = hashlib.sha256(data).hexdigest()
        if digest != asset["sha256"]:
            raise RuntimeError(f"SHA-256 mismatch for {asset['id']}: {digest}")
        if data[:4] != b"glTF":
            raise RuntimeError(f"Source for {asset['id']} is not a binary glTF/GLB file")

        destination = args.output_dir / f"{asset['id']}.glb"
        destination.write_bytes(data)
        print(f"Verified {asset['id']}: {digest} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
