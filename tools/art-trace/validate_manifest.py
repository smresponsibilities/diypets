#!/usr/bin/env python3
"""Validate the clean 2D side-view pilot manifest and (optionally) downloaded sources.

Usage:
  python3 tools/art-trace/validate_manifest.py artwork/pilot-manifest.json
  python3 tools/art-trace/validate_manifest.py artwork/pilot-manifest.json \
      --check-downloads --download-dir /tmp/diypets-pilot-sources
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

from pilot_preflight import metadata_errors

SCHEMA_VERSION = 2
EXPECTED_COUNT = 10
ARCHETYPES = {"wheeled", "rigid", "animal"}
RIGGING = {"wheeled", "breakable", "hinged", "solid", "quadruped", "bird"}
SOURCE_TYPES = {"public_domain_plate", "cc0_illustration", "apache_vector"}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
USER_AGENT = "DIYPetsPilot/2.0 (+https://github.com/smresponsibilities/diypets)"


class ManifestError(ValueError):
    pass


def load_manifest(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    errors = validate_manifest(data)
    if errors:
        raise ManifestError("; ".join(errors))
    return data


def validate_manifest(doc: dict) -> list[str]:
    """Return a list of human-readable validation errors (empty means valid)."""
    errors: list[str] = []
    if not isinstance(doc, dict):
        return ["manifest root must be an object"]
    if doc.get("schemaVersion") != SCHEMA_VERSION:
        errors.append(f"schemaVersion must be {SCHEMA_VERSION}")
    entries = doc.get("entries")
    if not isinstance(entries, list):
        return errors + ["entries must be a list"]
    if len(entries) != EXPECTED_COUNT:
        errors.append(f"expected exactly {EXPECTED_COUNT} entries, got {len(entries)}")
    if doc.get("count") != len(entries):
        errors.append("top-level count must equal len(entries)")
    declared = doc.get("archetypes")
    if not isinstance(declared, list) or set(declared) != ARCHETYPES:
        errors.append(f"top-level archetypes must be {sorted(ARCHETYPES)}")

    seen_ids: set[str] = set()
    seen_slugs: set[str] = set()
    seen_urls: set[str] = set()
    seen_filenames: set[str] = set()
    present_archetypes: set[str] = set()
    for i, entry in enumerate(entries):
        prefix = f"entries[{i}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix} must be an object")
            continue
        for key in ("id", "slug", "source_type", "object", "title", "archetype",
                    "rigging", "creator", "license", "license_evidence",
                    "source_page_url", "direct_download_url", "filename", "sha256"):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                errors.append(f"{prefix}.{key} is required")
        source_type = entry.get("source_type")
        if source_type == "procedural":
            errors.append(f"{prefix}.source_type must not be procedural (procedural sources are rejected)")
        elif source_type not in SOURCE_TYPES:
            errors.append(f"{prefix}.source_type must be one of {sorted(SOURCE_TYPES)}, got {source_type!r}")
        errors.extend(metadata_errors(entry, prefix))
        if entry.get("archetype") not in ARCHETYPES:
            errors.append(f"{prefix}.archetype must be one of {sorted(ARCHETYPES)}")
        else:
            present_archetypes.add(entry["archetype"])
        if entry.get("rigging") not in RIGGING:
            errors.append(f"{prefix}.rigging must be one of {sorted(RIGGING)}")
        for url_key in ("source_page_url", "direct_download_url", "license_evidence"):
            url = entry.get(url_key)
            if not isinstance(url, str) or not url.startswith("https://"):
                errors.append(f"{prefix}.{url_key} must be an https URL")
        if entry.get("sha256") and not SHA256_RE.fullmatch(str(entry["sha256"])):
            errors.append(f"{prefix}.sha256 must be 64 lowercase hex characters")
        filename = str(entry.get("filename", ""))
        if Path(filename).suffix.lower() not in IMAGE_SUFFIXES:
            errors.append(f"{prefix}.filename must be an image file")
        parts = entry.get("parts")
        prompts = entry.get("prompts")
        if not isinstance(parts, list) or not parts or not all(isinstance(p, str) and p for p in parts):
            errors.append(f"{prefix}.parts must be a non-empty list of strings")
        elif not isinstance(prompts, dict) or not isinstance(prompts.get("foreground"), str):
            errors.append(f"{prefix}.prompts.foreground is required")
        elif not isinstance(prompts.get("parts"), list) or len(prompts["parts"]) != len(parts):
            errors.append(f"{prefix}.prompts.parts must match parts length")
        for key, seen in (("id", seen_ids), ("slug", seen_slugs), ("filename", seen_filenames),
                          ("source_page_url", seen_urls)):
            value = entry.get(key)
            if isinstance(value, str):
                if value in seen:
                    errors.append(f"{prefix}.{key} is duplicated: {value}")
                seen.add(value)
    if present_archetypes != ARCHETYPES:
        errors.append(f"entries must cover all archetypes {sorted(ARCHETYPES)}, got {sorted(present_archetypes)}")
    return errors


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_file_sha256(path: str | Path, expected: str) -> None:
    actual = sha256_file(path)
    if actual != expected:
        raise ManifestError(f"sha256 mismatch for {path}: expected {expected}, got {actual}")


def download_and_verify(entry: dict, dest_dir: str | Path, timeout: int = 90) -> Path:
    """Download direct_download_url to dest_dir/filename and verify its sha256."""
    url = entry["direct_download_url"]
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ManifestError(f"unsafe download URL: {url}")
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / entry["filename"]
    expected = entry["sha256"]
    if dest.exists() and dest.stat().st_size > 0:
        try:
            verify_file_sha256(dest, expected)
            return dest
        except ManifestError:
            dest.unlink()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*,*/*"})
    digest = hashlib.sha256()
    size = 0
    with tempfile.NamedTemporaryFile(dir=dest_dir, prefix=".download-", delete=False) as tmp:
        tmp_path = Path(tmp.name)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if response.status != 200:
                    raise ManifestError(f"download failed ({response.status}) for {url}")
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > 60 * 1024 * 1024:
                        raise ManifestError(f"download exceeds 60 MiB for {url}")
                    digest.update(chunk)
                    tmp.write(chunk)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
    actual = digest.hexdigest()
    if actual != expected:
        tmp_path.unlink(missing_ok=True)
        raise ManifestError(f"sha256 mismatch for {url}: expected {expected}, got {actual}")
    tmp_path.replace(dest)
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", default="artwork/pilot-manifest.json")
    parser.add_argument("--check-downloads", action="store_true",
                        help="download every direct_download_url, verify sha256 and run all preflight gates")
    parser.add_argument("--download-dir", default="/tmp/diypets-pilot-sources")
    args = parser.parse_args(argv)
    doc = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    errors = validate_manifest(doc)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"manifest ok: {len(doc['entries'])} clean side-view entries across "
          f"{len(set(e['archetype'] for e in doc['entries']))} archetypes")
    if args.check_downloads:
        from pilot_preflight import run_preflight
        all_failures: list[str] = []
        for entry in doc["entries"]:
            path = download_and_verify(entry, args.download_dir)
            print(f"verified {entry['slug']}: {path} ({path.stat().st_size} bytes, sha256 {entry['sha256'][:12]}...)")
            result = run_preflight(path, entry)
            scores = result["scores"]
            wheels = scores.get("wheels") or []
            sharp = [t.get("laplacian_var") for t in scores.get("sharpnessTiles", [])]
            contact = scores.get("contacts") or {}
            print(
                f"preflight {entry['slug']}: {'PASS' if result['ok'] else 'FAIL'} "
                f"wheels={wheels} contactSkew={contact.get('skew')} "
                f"sharpness={sharp} normalization={scores.get('normalization')}"
            )
            if not result["ok"]:
                for failure in result["failures"]:
                    print(f"  FAIL {entry['slug']}: {failure}", file=sys.stderr)
                    all_failures.append(f"{entry['slug']}: {failure}")
        if all_failures:
            print(f"preflight failed for {len(all_failures)} gate(s)", file=sys.stderr)
            return 1
        print("all 10 sources passed all five preflight gates")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
