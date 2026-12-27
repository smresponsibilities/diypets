# Unlimited-SVG Epic A real-photo pilot (DIYPets)

Checked 2026-12-27: [baidu/Unlimited-SVG](https://github.com/baidu/Unlimited-SVG) (MIT) redraws a raster image as editable SVG. It is a Linux CUDA inference project and is not a runtime dependency of DIYPets. The previous generic batch tracer remains in `tools/art-trace/unlimited_svg_batch.py`; Epic A replaces the procedural source set with a hardened 10-object real-photo multi-archetype lab pilot.

## Source policy (NSTY-701.1)

`artwork/pilot-manifest.json` defines exactly 10 real photographs across the three archetypes `wheeled`, `rigid` and `animal`:

- **wheeled** (4): `bicycle`, `auto_rickshaw`, `wooden_cart`, `tractor`
- **rigid** (3): `chair` (breakable), `anvil` (solid), `windmill` (hinged)
- **animal** (3): `fox` (quadruped), `elephant` (quadruped), `mallard_duck` (bird)

Every entry records `source_type: "real_photo"`, `license: "CC0 1.0 Universal"`, `creator`, exact `source_page_url`, exact `direct_download_url` and a verified SHA-256. Procedural source art is rejected by `tools/art-trace/validate_manifest.py`; `training/art_trace_kaggle/run.py` and `.github/workflows/kaggle-art-trace.yml` do not execute procedural generators or copy mascot PNGs. Sources are downloaded inside the runner from the manifest URLs and checked against their SHA-256 before any stage runs.

Validate the manifest locally (add `--check-downloads` to fetch and hash every URL):

```bash
python3 tools/art-trace/validate_manifest.py artwork/pilot-manifest.json
python3 tools/art-trace/validate_manifest.py artwork/pilot-manifest.json --check-downloads --download-dir /tmp/diypets-pilot-sources
python3 tools/art-trace/test_validate_manifest.py
```

## Inverted pilot stages (NSTY-702.2 – NSTY-702.4)

`tools/art-trace/pilot_pipeline.py` runs four clean modular stages per object with a deterministic CPU dry-run fallback:

| Stage | Module | T4 implementation | Dry-run fallback |
| --- | --- | --- | --- |
| (a) Foreground + part clubbing | `pilot_segment.py` | SAM 3 when `DIYPETS_SAM3_WEIGHTS`/`sam3.pt` is available; otherwise Grounded-SAM 2 (Grounding DINO boxes + SAM 2.1 masks) -> `<g id="part_*">` | deterministic Voronoi part masks |
| (b) Occlusion inpainting | `pilot_inpaint.py` | LaMa (`simple-lama-inpainting`) on parent masks + 5px pivot collar | Gaussian blur inpaint + 5px collar |
| (c) Head-to-head vectorizers | `pilot_vectorize.py` | style-lock 16-colour quantization; VTracer CPU vs Unlimited-SVG RegionTrace T4; logs time, path count, token count, XML validity, SSIM | CPU palette-mosaic stand-in |
| (d) Zero-shot auto-rigging + contact sheet | `pilot_rig.py`, `pilot_contact.py` | `minEnclosingCircle` axles (wheeled), SuperAnimal keypoints (quadruped/bird via DeepLabCut), overlap-centroid joints (breakable/hinged/solid) | mask-centroid keypoints; same contact sheet |

Each object writes `original.png`, `segmented.svg` (`<g id="part_*">`), `segmented.png`, `inpainted_parent.png`, `pivot_collar.png`, `pivot_collar_overlay.png`, `style_locked.png`, `vtracer.svg`, `unlimited_svg_region.svg`, `rig.json`, `rig_overlay.png` and a side-by-side `contact-sheet.png` (`original | segmented | inpainted_parent | vtracer | unlimited_svg | rig_overlay`). Aggregate metrics are in `pilot-report.json`; the pilot manifest is `traced-manifest.json`.

Run the CPU dry-run end-to-end (downloads and SHA-256 verifies the real manifest URLs):

```bash
python3 tools/art-trace/validate_manifest.py artwork/pilot-manifest.json --check-downloads --download-dir /tmp/diypets-pilot-sources
DIYPETS_DRY_RUN=1 DIYPETS_WORK=/tmp/diypets-art-dry-run \
  python3 training/art_trace_kaggle/run.py   # after build_kernel.py generated run.py
python3 tools/art-trace/validate_outputs.py --out /tmp/diypets-art-dry-run/art-output \
  --run-id local --manifest artwork/pilot-manifest.json
```

(For the CI dry-run, `build_kernel.py --run-id "$RUN_ID"` generates the exact kernel bundle first; see the workflow.)

## Kaggle T4 batch (NSTY-701.2)

`training/art_trace_kaggle/build_kernel.py --username <kaggle-user> --output <dir> --run-id <RUN_ID>` builds a private `NvidiaTeslaT4` script kernel. The bundle contains only `tools/art-trace/` scripts, `requirements.txt`, `requirements-pilot.txt`, `artwork/pilot-manifest.json` and `run-config.json`; it contains no photographs, no procedural PNGs and no credentials.

The `.github/workflows/kaggle-art-trace.yml` workflow:

- runs CPU fixture tests, the manifest positive + 4 negative tests, exact URL/SHA-256 verification, and workflow hygiene checks;
- runs a `kernel-dry-run` job that builds the exact bundle with the unique `RUN_ID` (`${{ github.run_id }}-${{ github.run_attempt }}`), executes the generated `run.py` with `DIYPETS_DRY_RUN=1` (still downloading and hashing all 10 real sources), and asserts `RUN_ID`, `processed == expected == 10`, valid XML and contact sheets; the GPU job requires both CPU jobs;
- does **not** start T4 on a branch push: dispatch it manually with `run_kaggle=true` (or apply the `run-art-trace` label to the branch PR);
- inside the kernel, installs pinned dependencies with `check=True`, runs `nvidia-smi` and `torch.cuda.is_available()` preflight, and uses FP16 on sm_75 T4 with the 1024 inference size as in the batch tracer;
- after polling, accepts only an explicit `KernelWorkerStatus.COMPLETE` (a 330-minute timeout is failure), downloads outputs, and validates `traced-manifest.json` against `RUN_ID`, 100% manifest coverage and valid XML;
- uploads artifacts with `retention-days: 3`; the old 5x static texture variants are not produced.

SuperAnimal keypoints use DeepLabCut's `superanimal_analyze_images` when available; if that optional model fails or is unavailable at runtime, the rig stage records `mask_geometry_fallback` in `rig.json`/`pilot-report.json` instead of claiming SuperAnimal output. The T4 pilot has not been run yet as of this documentation update; only CPU validation and `DIYPETS_DRY_RUN=1` are verified here.

## Limits

Candidate lab output only; do not overwrite existing pets or production sprite sheets. Model weights, source photographs and GPU outputs are not committed. Output rights depend on the manifest's CC0 1.0 sources. Dotted/halftone edges from an arbitrary trace can exceed a 16 KB SVG budget; `report.json` from the legacy post-processor flags byte sizes but does not auto-simplify path points.
