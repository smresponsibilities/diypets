# Unlimited-SVG batch art-trace pipeline (DIYPets)

Checked 2026-12-25: [baidu/Unlimited-SVG](https://github.com/baidu/Unlimited-SVG) is an MIT-licensed Python inference project that redraws an input raster image as editable SVG. Its README requires x86-64 Linux, an NVIDIA CUDA GPU, and the Hugging Face model `baidu/Unlimited-SVG`. It is not a browser library and is not a runtime dependency of DIYPets.

The batch pipeline lives in this repository and is meant to run on a Linux CUDA GPU machine (including a Kaggle NVIDIA Tesla T4 kernel). It ports the verified pipeline from public repo `smresponsibilities/no-such-thing-yet` branch `art/unlimited-svg-pipeline` at commit `14c8345` and adapts the reference step to DIYPets mascot strips.

| Step | Command | Output |
| --- | --- | --- |
| 1. Build reference rasters from DIYPets mascot strips | `node tools/art-trace/build-references.mjs --out art-sources/references` | `art-sources/references/*.png` + `manifest.json` |
| 1b. Generate an original Scribblenauts-inspired object library (CC0, bold outlines, flat fills) | `python3 tools/art-trace/scribble_objects.py --out art-sources/objects --count 120` | `art-sources/objects/*.png` (512×512) + `manifest.json` |
| 2. Batch trace on a Linux CUDA GPU (model cached once; one process for many images) | `python3 tools/art-trace/unlimited_svg_batch.py --input art-sources/references --out art-traces/raw --image-size 1024` | `art-traces/raw/*.svg`, `.raw.txt`, `traced-manifest.json` (SHA-256 of each source) |
| 3. Sanitize, fit to 64×64, apply textures, render contact sheet | `node tools/art-trace/postprocess.mjs --in art-traces/raw --out art-output --textures none,grain,halftone,hatch,scanlines` | `art-output/<texture>/<slug>.svg`, `report.json`, `contact-sheet.html` |
| 4. Human review, then promote candidates to production assets | manual review + `scripts/validate_sprites.py` | candidate only until approved |

The Scribblenauts reference is stylistic only: its object library is known for bold dark outlines, flat saturated fills, and simple readable silhouettes that survive small sizes. `scribble_objects.py` generates original procedural art in that spirit (no third-party game assets are copied or downloaded). The same generator runs inside the Kaggle kernel to add 120 object references alongside the five DIYPets mascot strips.

Run steps 1 and 3 on CPU first as a no-GPU dry run:

```bash
node tools/art-trace/postprocess.mjs --demo --out /tmp/art-trace-demo --textures none,grain,halftone,hatch,scanlines
node --test test/art-trace.test.mjs
```

This tests sanitization, 64×64 normalization, texture clipping and the contact sheet on built-in fixtures without the model.

## Kaggle GPU batch

`training/art_trace_kaggle/` contains a self-contained Kaggle kernel builder that bundles `tools/art-trace/` and the DIYPets mascot strips into `run.py`, plus metadata requesting `NvidiaTeslaT4`. The GitHub Actions workflow `.github/workflows/kaggle-art-trace.yml` runs:

- a CPU fixture job (sanitizer, tile, textures, contact sheet, reference smoke, bundle syntax);
- a `kernel-dry-run` job that builds the exact kernel bundle, executes the generated `run.py` on CPU with `DIYPETS_DRY_RUN=1` (skips pip/model work, writes fixture SVGs for every reference), then runs the real post-processor and validates every result — the GPU job does not start unless this passes;
- the GPU job (after both CPU jobs pass) that pushes the private kernel using the repository's existing `KAGGLE_USERNAME` and `KAGGLE_API_TOKEN` secrets, polls it, downloads outputs, runs the CPU post-processor and validation, and uploads artifacts. If the kernel errors, it fetches and prints the tail of the Kaggle trace log.

The kernel runs `scribble_objects.py` for 120 original object references plus the five bundled mascot strips, then traces everything with `baidu/Unlimited-SVG` on the requested `NvidiaTeslaT4` accelerator. Two T4-specific constraints are handled: the T4 is sm_75 with no native BF16 (PyTorch 2.6 reports "bf16 supported" via emulation), so the tracer checks compute capability and uses FP16 on sm_75 while patching the downloaded remote model code's hardcoded BF16 casts; and the first T4 run OOM'd at `image-size=2048` (the SAM attention path tried to allocate 12 GiB on a 14.56 GiB GPU), so the default inference size is 1024, which is ample for 64×64 candidate tiles. BF16-capable GPUs can pass `--image-size 2048` and keep the upstream BF16 path.

No model weights are committed. The GPU trace is not run by ordinary CPU CI; the dry-run job validates orchestration/packaging/postprocessing on CPU first, and the Kaggle job runs only after it passes. If Kaggle credentials or GPU quota are unavailable, report that as an unverified external step rather than claiming a GPU trace ran.

## What the sanitizer does

`tools/art-trace/svg-sanitize.mjs` (used by `tools/art-trace/svg-post.mjs`) removes `<script>`, `<foreignObject>`, `<image>`, `<style>`, `<iframe>`, event handlers, external `href`/`src` URLs, and rejects malformed roots. The post-processor then centers the trace inside a 64×64 viewBox and adds one deterministic SVG `<pattern>` clipped to the artwork. It records bytes and issue counts in `report.json`.

## Limits

Dotted/halftone edges from an arbitrary trace can exceed a 16 KB SVG budget; `report.json` flags byte sizes but does not yet auto-simplify path points. The GPU trace itself is not run by ordinary CPU tests. Output rights depend on input image provenance: DIYPets mascot strips follow the repository's asset licensing, and the traced SVG is only a candidate until reviewed. Do not overwrite existing pets or sprite sheets.
