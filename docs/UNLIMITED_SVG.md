# Unlimited-SVG Epic A clean side-view pilot (DIYPets)

Checked 2026-12-27: [baidu/Unlimited-SVG](https://github.com/baidu/Unlimited-SVG) (MIT) redraws a raster image as editable SVG. It is a Linux CUDA inference project and is not a runtime dependency of DIYPets. The previous generic batch tracer remains in `tools/art-trace/unlimited_svg_batch.py`; Epic A uses a hardened 10-object clean 2D side-view multi-archetype lab pilot.

## Source policy (NSTY-701.1)

`artwork/pilot-manifest.json` (schema version 2) defines exactly 10 clean side-view sources across the three archetypes `wheeled`, `rigid` and `animal`:

- **wheeled** (4): `bicycle`, `auto_rickshaw`, `wooden_cart`, `tractor`
- **rigid** (3): `chair` (breakable), `anvil` (solid), `windmill` (hinged)
- **animal** (3): `fox` (quadruped), `elephant` (quadruped), `mallard_duck` (bird)

Every entry is a generic, unobstructed, full-focus, flat side-profile source: public-domain natural-history/encyclopedia line plates (Pearson Scott Foresman via Wikimedia Commons), CC0 OpenClipart side elevations, or clean Noto Emoji side-view vectors. No real-world photos, 3/4 angles, bokeh, scene clutter, dates, places or brands are allowed. File-level licenses are limited to CC0 1.0 Universal, Public domain or Apache-2.0 (CC BY and CC BY-SA are rejected). Every entry records `source_type`, `creator`, `license`, `license_url`, `license_evidence`, exact `source_page_url`, exact `direct_download_url` and a verified SHA-256. Procedural source art is rejected by `tools/art-trace/validate_manifest.py`; the runner and workflow do not execute procedural generators or copy mascot PNGs.

### Hard preflight gates (`tools/art-trace/pilot_preflight.py`)

All five gates run in `validate_manifest.py --check-downloads` and again inside `pilot_pipeline.py` before any stage:

1. **Orthographic / anti-3D**: wheeled objects need detected circular wheels (circularity >= 0.85, aspect within 0.90-1.10, tangent to the level ground line); every grounded object needs front/rear contact Y skew <= 4% of object height.
2. **Full-focus sharpness**: contrast-normalised local Laplacian variance (8x8 windows) across a 3x3 grid over occupied object-mask tiles; any occupied detail tile below the absolute focus threshold or below 35% of the sharpest tile is rejected (catches shallow DOF / bokeh limbs).
3. **Zero obstruction / zero crop**: foreground silhouette may not be clipped along the left, right or top border (>2% border span; tiny tight-viewBox tangency is allowed), and extra foreground components (especially near lower limbs/wheels) are rejected as clutter.
4. **Genericity metadata + license allowlist**: rejects dates/years, place phrases, landmarks, brands, scene words (garage, street, snow, wall, tree, ...), non-orthographic words, and any license other than CC0 1.0 / Public domain / Apache-2.0.
5. **Canonical 1:1 square normalization**: tight crop to the foreground mask, ground-plane leveling rotation, centered onto a uniform 1024x1024 white canvas with at least a 10% uniform margin before vectorization.

Validate the manifest locally (add `--check-downloads` to download, hash and run all preflight gates):

```bash
python3 tools/art-trace/validate_manifest.py artwork/pilot-manifest.json
python3 tools/art-trace/validate_manifest.py artwork/pilot-manifest.json --check-downloads --download-dir /tmp/diypets-pilot-sources
python3 tools/art-trace/test_validate_manifest.py
python3 tools/art-trace/test_pilot_preflight.py
```

Preflight needs `pillow`, `numpy` and `opencv-python-headless` (the T4 environment gets `cv2` through `ultralytics`).

## Inverted pilot stages (NSTY-702.2 - NSTY-702.4)

`tools/art-trace/pilot_pipeline.py` runs four clean modular stages per object on the normalized 1024x1024 preview with a deterministic CPU dry-run fallback:

| Stage | Module | T4 implementation | Dry-run fallback |
| --- | --- | --- | --- |
| (a) Foreground + part clubbing | `pilot_segment.py` | SAM 3 when `DIYPETS_SAM3_WEIGHTS`/`sam3.pt` is available; otherwise Grounded-SAM 2 (Grounding DINO boxes + SAM 2.1 masks) -> `<g id="part_*">` | deterministic Voronoi part masks (`dry_run_geometry`) |
| (b) Occlusion inpainting | `pilot_inpaint.py` | LaMa (`simple-lama-inpainting`) on parent masks + 5px pivot collar | Gaussian blur inpaint (`blur_fallback`) + 5px collar |
| (c) Head-to-head vectorizers | `pilot_vectorize.py` | style-lock 16-colour quantization; VTracer CPU vs Unlimited-SVG RegionTrace T4; logs time, path count, token count, XML validity, SSIM | CPU palette-mosaic stand-in (`dry_run_mosaic` / fallbacks) |
| (d) Zero-shot auto-rigging + contact sheet | `pilot_rig.py`, `pilot_contact.py` | `minEnclosingCircle` axles (wheeled), SuperAnimal keypoints (quadruped/bird via DeepLabCut), overlap-centroid joints (breakable/hinged/solid) | mask-centroid keypoints; same contact sheet |

Each object writes only the normalized preview and derived candidate outputs: `normalized-preview.png` (1024x1024), `segmented.svg` (`<g id="part_*">`), `segmented.png`, `inpainted_parent.png`, `pivot_collar.png`, `pivot_collar_overlay.png`, `style_locked.png`, `vtracer.svg`, `unlimited_svg_region.svg`, `rig.json`, `rig_overlay.png` and a side-by-side `contact-sheet.png` (`normalized 1024 | segmented | inpainted_parent | vtracer | unlimited_svg | rig_overlay`). Raw multi-MB source images are never copied into the output tree or re-uploaded in artifacts; only normalized previews, SVGs, rigs, `traced-manifest.json`, `pilot-report.json` and contact sheets are uploaded, with `retention-days: 3`.

`traced-manifest.json` and `pilot-report.json` include the preflight scores for every entry. `tools/art-trace/validate_outputs.py` rejects missing/failed preflight results and non-1024x1024 normalized previews. On a real GPU run (`DIYPETS_DRY_RUN != 1`), it also fails loudly if any stage fell back to `dry_run_geometry`, `geometry_fallback`, `blur_fallback`, `unlimited_fallback`, `mask_geometry_fallback`, `dry_run_mosaic` or `vtracer_fallback` instead of a real model.

Run the CPU dry-run end-to-end (downloads and SHA-256 verifies the real manifest URLs):

```bash
DIYPETS_DRY_RUN=1 DIYPETS_WORK=/tmp/diypets-art-dry-run \
  python3 training/art_trace_kaggle/run.py   # after build_kernel.py generated run.py
DIYPETS_DRY_RUN=1 python3 tools/art-trace/validate_outputs.py \
  --out /tmp/diypets-art-dry-run/art-output --run-id local --manifest artwork/pilot-manifest.json
```

(For the CI dry-run, `build_kernel.py --run-id "$RUN_ID"` generates the exact kernel bundle first; see the workflow.)

## Kaggle T4 batch (NSTY-701.2)

`training/art_trace_kaggle/build_kernel.py --username <kaggle-user> --output <dir> --run-id <RUN_ID>` builds a private `NvidiaTeslaT4` script kernel. The bundle contains only `tools/art-trace/` scripts (including `pilot_preflight.py`), `requirements.txt`, `requirements-pilot.txt`, `artwork/pilot-manifest.json` and `run-config.json`; it contains no photographs, no procedural PNGs and no credentials.

The `.github/workflows/kaggle-art-trace.yml` workflow:

- runs CPU fixture tests, the manifest positive + 4 negative tests, the preflight positive + negative fixture tests, exact URL/SHA-256 + preflight verification, and workflow hygiene checks;
- runs a `kernel-dry-run` job that builds the exact bundle with the unique `RUN_ID` (`${{ github.run_id }}-${{ github.run_attempt }}`), executes the generated `run.py` with `DIYPETS_DRY_RUN=1` (still downloading and hashing all 10 sources and running preflight), and asserts `RUN_ID`, `processed == expected == 10`, valid XML, preflight ok, normalized 1024x1024 previews and contact sheets; the GPU job requires both CPU jobs;
- does **not** start T4 on a branch push: dispatch it manually with `run_kaggle=true` (or apply the `run-art-trace` label to the branch PR);
- inside the kernel, installs pinned dependencies with `check=True`, runs `nvidia-smi` and `torch.cuda.is_available()` preflight, and uses FP16 on sm_75 T4 with the 1024 inference size as in the batch tracer;
- after polling, accepts only an explicit `KernelWorkerStatus.COMPLETE` (a 330-minute timeout is failure), downloads outputs, and validates `traced-manifest.json` against `RUN_ID`, 100% manifest coverage, preflight results, normalized previews, valid XML and real-mode fallback rejection;
- uploads artifacts with `retention-days: 3`; the old 5x static texture variants are not produced.

SuperAnimal keypoints use DeepLabCut's `superanimal_analyze_images` when available; if that optional model fails or is unavailable at runtime, the rig stage records `mask_geometry_fallback` in `rig.json`/`pilot-report.json`, which is rejected on a real GPU run. The T4 pilot has not been run since the clean side-view source replacement; only CPU validation and `DIYPETS_DRY_RUN=1` are verified here.

## Limits

Candidate lab output only; do not overwrite existing pets or production sprite sheets. Model weights, source images and GPU outputs are not committed. Output rights depend on the manifest's CC0 1.0 / Public domain / Apache-2.0 sources. Dotted/halftone edges from an arbitrary trace can exceed a 16 KB SVG budget; `report.json` from the legacy post-processor flags byte sizes but does not auto-simplify path points.
