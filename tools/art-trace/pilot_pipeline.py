#!/usr/bin/env python3
"""Epic A inverted pilot pipeline orchestrator.

Runs stages (a)-(d) for every entry in artwork/pilot-manifest.json:
  (a) foreground + part clubbing -> <g id="part_*">
  (b) LaMa occlusion inpainting on parent masks + 5px pivot collar
  (c) style-lock quantization + VTracer vs Unlimited-SVG RegionTrace head-to-head
  (d) zero-shot auto-rigging + side-by-side contact sheet PNG

Use --dry-run for CPU-only execution (deterministic fallbacks, no ML models).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from pilot_contact import make_contact_sheet
from pilot_inpaint import inpaint_parent, write_inpaint
from pilot_preflight import run_preflight
from pilot_rig import compute_rig, save_rig, superanimal_precompute
from pilot_segment import load_rgb, segment, write_segmentation
from pilot_vectorize import UnlimitedRegionTracer, style_lock, svg_metrics, vectorize_compare
from validate_manifest import load_manifest, sha256_file


def _rel(path: str | Path, root: Path) -> str:
    return path if isinstance(path, str) and not Path(path).is_absolute() else str(Path(path).relative_to(root))


def run_pilot(manifest_path: str | Path, sources_dir: str | Path, out_dir: str | Path,
              run_id: str, dry_run: bool = False, image_size: int = 1024, limit: int = 0) -> int:
    started = time.perf_counter()
    manifest_path = Path(manifest_path)
    sources_dir = Path(sources_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = load_manifest(manifest_path)
    entries = doc["entries"][:limit] if limit > 0 else doc["entries"]
    expected = len(entries)
    mode = "dry_run" if dry_run else "t4"
    warnings: list[str] = []

    for entry in entries:
        source_path = sources_dir / entry["filename"]
        if not source_path.is_file():
            raise FileNotFoundError(f"missing downloaded source for {entry['slug']}: {source_path}")
        actual = sha256_file(source_path)
        if actual != entry["sha256"]:
            raise ValueError(f"source sha256 mismatch for {entry['slug']}: expected {entry['sha256']}, got {actual}")

    # Hard preflight gates + canonical 1024x1024 normalization before any stage runs.
    preflight_by_slug: dict[str, dict] = {}
    results: list[dict] = []
    failures: list[dict] = []
    for entry in entries:
        slug = entry["slug"]
        slug_dir = out_dir / slug
        slug_dir.mkdir(parents=True, exist_ok=True)
        pf = run_preflight(sources_dir / entry["filename"], entry)
        if not pf["ok"]:
            failures.append({"slug": slug, "error": "PreflightError: " + "; ".join(pf["failures"])})
            print(f"  PREFLIGHT FAILED {slug}: {'; '.join(pf['failures'])}", file=sys.stderr, flush=True)
            continue
        normalized_png = slug_dir / "normalized-preview.png"
        pf["normalized"].save(normalized_png)
        preflight_by_slug[slug] = {
            "ok": True,
            "failures": [],
            "scores": pf["scores"],
            "path": normalized_png,
        }

    # Precompute SuperAnimal keypoints once per animal family in the real T4 mode.
    superanimal_map: dict[str, dict] = {}
    if not dry_run and any(
        e.get("archetype") == "animal" and e["slug"] in preflight_by_slug for e in entries
    ):
        animal_paths: dict[str, Path] = {}
        for entry in entries:
            if entry.get("archetype") != "animal":
                continue
            preflight = preflight_by_slug.get(entry["slug"])
            if preflight is None:
                continue
            animal_paths[entry["slug"]] = preflight["path"]
        sa_results, sa_warnings = superanimal_precompute(entries, animal_paths, out_dir)
        superanimal_map.update(sa_results)
        warnings.extend(sa_warnings)

    region_tracer = None if dry_run else UnlimitedRegionTracer(image_size=image_size)
    for index, entry in enumerate(entries, 1):
        slug = entry["slug"]
        if slug not in preflight_by_slug:
            continue
        slug_dir = out_dir / slug
        print(f"[{index}/{expected}] {slug} ({entry['archetype']}/{entry['rigging']})", flush=True)
        try:
            normalized_png = preflight_by_slug[slug]["path"]
            image = load_rgb(normalized_png)

            seg = segment(image, entry, normalized_png, dry_run=dry_run)
            seg_paths = write_segmentation(image, seg, entry, slug_dir)

            inpaint = inpaint_parent(image, seg, entry, dry_run=dry_run)
            inpaint_meta = write_inpaint(inpaint, slug_dir)
            warnings.extend(f"{slug}: {w}" for w in inpaint.get("warnings", []))

            style_image = style_lock(image)
            style_png = slug_dir / "style_locked.png"
            style_image.save(style_png)
            vmetrics = vectorize_compare(
                style_image, style_png, slug_dir, entry, dry_run=dry_run, region_tracer=region_tracer
            )
            for vec_name, vec_stats in vmetrics["vectorizers"].items():
                if not vec_stats["xml_valid"]:
                    raise ValueError(f"{vec_name} produced invalid XML: {vec_stats.get('xml_error')}")

            rig = compute_rig(entry, seg["parts"], inpaint, superanimal_map.get(slug))
            rig_paths = save_rig(rig, inpaint["image"], slug_dir, entry)
            warnings.extend(f"{slug}: {w}" for w in rig.get("warnings", []))

            vtracer_render = slug_dir / "vtracer-render.png"
            unlimited_render = slug_dir / "unlimited_svg_region-render.png"
            contact_path = slug_dir / "contact-sheet.png"
            make_contact_sheet(
                entry,
                {
                    "normalized": normalized_png,
                    "segmented": Path(seg_paths["png"]),
                    "inpainted_parent": slug_dir / "inpainted_parent.png",
                    "vtracer": vtracer_render,
                    "unlimited_svg": unlimited_render,
                    "rig_overlay": Path(rig_paths["rig_overlay"]),
                },
                contact_path,
                metrics=vmetrics,
            )

            xml_checks = {}
            for key, rel in (
                ("segmented", "segmented.svg"),
                ("vtracer", "vtracer.svg"),
                ("unlimited_svg_region", "unlimited_svg_region.svg"),
            ):
                svg_text = (slug_dir / rel).read_text(encoding="utf-8")
                stats = svg_metrics(svg_text)
                xml_checks[key] = stats["xml_valid"]
                if not stats["xml_valid"]:
                    raise ValueError(f"{rel} is not valid XML: {stats.get('xml_error')}")

            result = {
                "id": entry["id"],
                "slug": slug,
                "title": entry["title"],
                "archetype": entry["archetype"],
                "rigging": entry["rigging"],
                "sourcePageUrl": entry["source_page_url"],
                "directDownloadUrl": entry["direct_download_url"],
                "creator": entry["creator"],
                "license": entry["license"],
                "inputSha256": entry["sha256"],
                "outputs": {
                    "normalizedPreview": _rel(normalized_png, out_dir),
                    "segmentedSvg": _rel(seg_paths["svg"], out_dir),
                    "segmentedPng": _rel(seg_paths["png"], out_dir),
                    "inpaintedParent": _rel(slug_dir / "inpainted_parent.png", out_dir),
                    "pivotCollarPng": _rel(slug_dir / "pivot_collar.png", out_dir),
                    "pivotCollarOverlay": _rel(slug_dir / "pivot_collar_overlay.png", out_dir),
                    "styleLockedPng": _rel(style_png, out_dir),
                    "vtracerSvg": f"{slug}/vtracer.svg",
                    "vtracerRender": f"{slug}/vtracer-render.png" if vtracer_render.exists() else None,
                    "unlimitedSvg": f"{slug}/unlimited_svg_region.svg",
                    "unlimitedRender": f"{slug}/unlimited_svg_region-render.png" if unlimited_render.exists() else None,
                    "rigJson": _rel(rig_paths["rig"], out_dir),
                    "rigOverlay": _rel(rig_paths["rig_overlay"], out_dir),
                    "contactSheet": _rel(contact_path, out_dir),
                },
                "metrics": {
                    "preflight": {
                        "ok": True,
                        "failures": [],
                        "scores": preflight_by_slug[slug]["scores"],
                    },
                    "segmentation": {
                        "backend": seg["backend"],
                        "elapsed_ms": seg["elapsed_ms"],
                        "warnings": seg["warnings"],
                    },
                    "inpaint": {
                        "backend": inpaint_meta["backend"],
                        "elapsed_ms": inpaint_meta["elapsed_ms"],
                        "parentPart": inpaint_meta["parent_part"],
                        "pivot": inpaint_meta["pivot"],
                        "collarPx": inpaint_meta["collar_px"],
                    },
                    "vectorizers": vmetrics["vectorizers"],
                    "rig": {
                        "backend": rig["backend"],
                        "rigging": rig["rigging"],
                        "axles": len(rig["axles"]),
                        "keypoints": len(rig["keypoints"]),
                        "joints": len(rig["joints"]),
                    },
                },
                "xmlValid": xml_checks,
                "ok": True,
            }
            results.append(result)
        except Exception as exc:
            failures.append({"slug": slug, "error": f"{type(exc).__name__}: {exc}"})
            print(f"  FAILED {slug}: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)

    processed = len(results)
    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
    manifest_out = {
        "schemaVersion": 2,
        "runId": run_id,
        "mode": mode,
        "pipeline": "diypets-inverted-pilot-a-d",
        "note": "Candidate lab output only; not production sprites or pet roster changes.",
        "expected": expected,
        "processed": processed,
        "failures": failures,
        "warnings": warnings,
        "elapsed_ms": elapsed_ms,
        "entries": results,
    }
    (out_dir / "traced-manifest.json").write_text(json.dumps(manifest_out, indent=2) + "\n", encoding="utf-8")

    def _avg(values):
        values = [v for v in values if isinstance(v, (int, float))]
        return round(sum(values) / len(values), 2) if values else None

    vtracer = [r["metrics"]["vectorizers"]["vtracer"] for r in results]
    unlimited = [r["metrics"]["vectorizers"]["unlimited_svg_region"] for r in results]
    report = {
        "schemaVersion": 2,
        "runId": run_id,
        "mode": mode,
        "expected": expected,
        "processed": processed,
        "failures": len(failures),
        "warnings": warnings,
        "elapsed_ms": elapsed_ms,
        "archetypes": {a: sum(1 for r in results if r["archetype"] == a) for a in sorted(doc["archetypes"])},
        "preflight_all_ok": all(r["metrics"]["preflight"]["ok"] for r in results),
        "backends": {
            "segmentation": sorted({r["metrics"]["segmentation"]["backend"] for r in results}),
            "inpaint": sorted({r["metrics"]["inpaint"]["backend"] for r in results}),
            "rig": sorted({r["metrics"]["rig"]["backend"] for r in results}),
        },
        "comparison": {
            "vtracer_avg_ms": _avg([m["time_ms"] for m in vtracer]),
            "vtracer_under_100ms": sum(1 for m in vtracer if m.get("under_100ms")),
            "vtracer_avg_ssim": _avg([m["ssim"] for m in vtracer]),
            "unlimited_avg_ms": _avg([m["time_ms"] for m in unlimited]),
            "unlimited_avg_ssim": _avg([m["ssim"] for m in unlimited]),
            "xml_valid": all(m["xml_valid"] for m in vtracer + unlimited),
        },
        "entries": [
            {
                "slug": r["slug"],
                "ok": r["ok"],
                "preflight": r["metrics"]["preflight"],
                "vtracer": r["metrics"]["vectorizers"]["vtracer"],
                "unlimited_svg_region": r["metrics"]["vectorizers"]["unlimited_svg_region"],
            }
            for r in results
        ],
    }
    (out_dir / "pilot-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"pilot complete [{mode}]: runId={run_id} processed={processed}/{expected} failures={len(failures)} "
          f"-> {out_dir}", flush=True)
    return 0 if processed == expected and not failures else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="artwork/pilot-manifest.json")
    parser.add_argument("--sources", required=True, help="directory containing verified source images")
    parser.add_argument("--out", required=True, help="output directory")
    parser.add_argument("--run-id", default="local")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--image-size", type=int, default=1024)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args(argv)
    return run_pilot(
        args.manifest,
        args.sources,
        args.out,
        args.run_id,
        dry_run=args.dry_run,
        image_size=args.image_size,
        limit=args.limit,
    )


if __name__ == "__main__":
    raise SystemExit(main())
