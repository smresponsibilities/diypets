#!/usr/bin/env python3
"""Validate pilot outputs: RUN_ID, coverage, preflight, normalized PNGs, XML, rigs.

When DIYPETS_DRY_RUN != "1", this is a real T4 GPU output: any stage that silently
fell back to geometry/blur/mosaic/mask heuristics fails the validation loudly.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
from pathlib import Path
from xml.etree import ElementTree

FORBIDDEN_REAL_BACKENDS = {
    "dry_run_geometry",
    "geometry_fallback",
    "blur_fallback",
    "unlimited_fallback",
    "mask_geometry_fallback",
    "dry_run_mosaic",
    "vtracer_fallback",
}


def _png_size(path: Path) -> tuple[int, int] | None:
    try:
        data = path.read_bytes()[:24]
    except OSError:
        return None
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


def _real_mode_backends(entry: dict) -> dict[str, str]:
    metrics = entry.get("metrics", {})
    found: dict[str, str] = {}
    for stage in ("segmentation", "inpaint", "rig"):
        backend = metrics.get(stage, {}).get("backend")
        if isinstance(backend, str):
            found[stage] = backend
    for name, stats in (metrics.get("vectorizers") or {}).items():
        if isinstance(stats, dict) and isinstance(stats.get("backend"), str):
            found[f"vectorizer.{name}"] = stats["backend"]
    return found


def validate(out_dir: Path, run_id: str, manifest_path: Path) -> list[str]:
    errors: list[str] = []
    real_mode = os.environ.get("DIYPETS_DRY_RUN") != "1"
    manifest_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_slugs = [e["slug"] for e in manifest_doc["entries"]]
    by_slug = {e["slug"]: e for e in manifest_doc["entries"]}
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
                text = path.read_text(encoding="utf-8")
                root = ElementTree.fromstring(text)
                if not root.tag.lower().endswith("svg"):
                    errors.append(f"{slug}: {rel} root is not <svg>")
                if key == "segmentedSvg":
                    for part in by_slug.get(slug, {}).get("parts", []):
                        if f'id="part_{part}"' not in text:
                            errors.append(f"{slug}: segmented SVG missing <g id=\"part_{part}\">")
            except Exception as exc:
                errors.append(f"{slug}: invalid XML in {rel}: {exc}")
        for key in ("segmentedPng", "inpaintedParent", "styleLockedPng", "rigOverlay", "contactSheet"):
            rel = outputs.get(key)
            if not rel or not (out_dir / rel).is_file():
                errors.append(f"{slug}: missing {key} ({rel})")
        normalized_rel = outputs.get("normalizedPreview")
        if not normalized_rel or not (out_dir / normalized_rel).is_file():
            errors.append(f"{slug}: missing normalizedPreview ({normalized_rel})")
        else:
            size = _png_size(out_dir / normalized_rel)
            if size != (1024, 1024):
                errors.append(f"{slug}: normalizedPreview must be 1024x1024, got {size}")
        contact = outputs.get("contactSheet")
        if contact and (out_dir / contact).is_file() and (out_dir / contact).stat().st_size < 1000:
            errors.append(f"{slug}: contact sheet too small")
        preflight = entry.get("metrics", {}).get("preflight")
        if not isinstance(preflight, dict) or preflight.get("ok") is not True:
            errors.append(f"{slug}: preflight gate result missing or failed")
        elif not isinstance(preflight.get("scores"), dict):
            errors.append(f"{slug}: preflight scores missing")
        vectorizers = entry.get("metrics", {}).get("vectorizers", {})
        for name in ("vtracer", "unlimited_svg_region"):
            stats = vectorizers.get(name)
            if not isinstance(stats, dict):
                errors.append(f"{slug}: missing vectorizer metrics for {name}")
                continue
            for field in ("time_ms", "path_count", "token_count", "xml_valid", "ssim", "backend"):
                if field not in stats:
                    errors.append(f"{slug}/{name}: missing metric {field}")
            if stats.get("xml_valid") is not True:
                errors.append(f"{slug}/{name}: XML validity false")
            if stats.get("ssim") is None:
                errors.append(f"{slug}/{name}: SSIM missing")
            if not isinstance(stats.get("path_count"), int) or stats.get("path_count", 0) < 1:
                errors.append(f"{slug}/{name}: path_count must be >= 1")
            if not isinstance(stats.get("token_count"), int) or stats.get("token_count", 0) < 1:
                errors.append(f"{slug}/{name}: token_count must be >= 1")
        inpaint_meta = entry.get("metrics", {}).get("inpaint", {})
        if inpaint_meta.get("collarPx") != 5:
            errors.append(f"{slug}: pivot collar must be 5px")
        rig = entry.get("metrics", {}).get("rig", {})
        archetype = entry.get("archetype")
        if archetype == "wheeled" and rig.get("axles", 0) < 1:
            errors.append(f"{slug}: wheeled rig missing minEnclosingCircle axles")
        if archetype == "animal" and rig.get("keypoints", 0) < 1:
            errors.append(f"{slug}: animal rig missing keypoints")
        if archetype == "rigid" and rig.get("joints", 0) < 1:
            errors.append(f"{slug}: rigid rig missing overlap-centroid joints")
        if real_mode:
            for stage, backend in _real_mode_backends(entry).items():
                if backend in FORBIDDEN_REAL_BACKENDS:
                    errors.append(
                        f"{slug}: real GPU run fell back to {backend!r} in {stage} (silent fallback rejected)"
                    )
    report_path = out_dir / "pilot-report.json"
    if not report_path.is_file():
        errors.append("missing pilot-report.json")
    elif real_mode:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        for stage, backends in (report.get("backends") or {}).items():
            for backend in backends or []:
                if backend in FORBIDDEN_REAL_BACKENDS:
                    errors.append(f"pilot-report: real GPU run fell back to {backend!r} in {stage}")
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
    mode = "dry-run" if os.environ.get("DIYPETS_DRY_RUN") == "1" else "real GPU"
    print(f"validated pilot outputs [{mode}]: runId={args.run_id}, 100% manifest coverage, "
          "preflight ok, normalized 1024x1024 previews, valid XML, contact sheets ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
