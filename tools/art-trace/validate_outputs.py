#!/usr/bin/env python3
"""Validate pilot outputs: RUN_ID, 100% manifest coverage, valid XML, contact sheets."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from xml.etree import ElementTree


def validate(out_dir: Path, run_id: str, manifest_path: Path) -> list[str]:
    errors: list[str] = []
    manifest_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_slugs = [e["slug"] for e in manifest_doc["entries"]]
    expected = len(expected_slugs)
    traced_path = out_dir / "traced-manifest.json"
    if not traced_path.is_file():
        return [f"missing {traced_path}"]
    traced = json.loads(traced_path.read_text(encoding="utf-8"))
    if traced.get("runId") != run_id:
        errors.append(f"RUN_ID mismatch: expected {run_id!r}, got {traced.get('runId')!r}")
    if traced.get("expected") != expected:
        errors.append(f"manifest expected={traced.get('expected')} != {expected}")
    if traced.get("processed") != expected:
        errors.append(f"processed={traced.get('processed')} != expected={expected}")
    entries = traced.get("entries", [])
    if len(entries) != expected:
        errors.append(f"entry count {len(entries)} != expected {expected}")
    slugs = [e.get("slug") for e in entries]
    if sorted(slugs) != sorted(expected_slugs):
        errors.append(f"processed slugs do not match manifest: {sorted(set(expected_slugs) ^ set(slugs))}")
    if traced.get("failures"):
        errors.append(f"failures present: {traced['failures']}")

    for entry in entries:
        slug = entry.get("slug", "?")
        outputs = entry.get("outputs", {})
        for key in ("segmentedSvg", "vtracerSvg", "unlimitedSvg"):
            rel = outputs.get(key)
            if not rel:
                errors.append(f"{slug}: missing output key {key}")
                continue
            path = out_dir / rel
            if not path.is_file():
                errors.append(f"{slug}: missing {path}")
                continue
            try:
                root = ElementTree.fromstring(path.read_text(encoding="utf-8"))
                if not root.tag.lower().endswith("svg"):
                    errors.append(f"{slug}: {rel} root is not <svg>")
            except Exception as exc:
                errors.append(f"{slug}: invalid XML in {rel}: {exc}")
        for key in ("segmentedPng", "inpaintedParent", "styleLockedPng", "rigOverlay", "contactSheet"):
            rel = outputs.get(key)
            if not rel or not (out_dir / rel).is_file():
                errors.append(f"{slug}: missing {key} ({rel})")
        contact = outputs.get("contactSheet")
        if contact and (out_dir / contact).is_file() and (out_dir / contact).stat().st_size < 1000:
            errors.append(f"{slug}: contact sheet too small")
    if not (out_dir / "pilot-report.json").is_file():
        errors.append("missing pilot-report.json")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--manifest", default="artwork/pilot-manifest.json")
    args = parser.parse_args(argv)
    errors = validate(Path(args.out), args.run_id, Path(args.manifest))
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"validated pilot outputs: runId={args.run_id}, 100% manifest coverage, valid XML, contact sheets ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
