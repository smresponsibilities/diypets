# DIYPets-2D v1 (experimental)
Model 1 is independent of the deterministic 3D inflator. 15,148,992 trainable
parameters; no VAE. The interface is NCHW float32, sprite [B,6,128,128]
(straight RGBA in [0,1] + XY in [-1,1]), action_id int64 [B] (idle=0,
walk=1, hop=2), phase float32 [B] in cycles. Nine foreground parts plus bg
make **10** logits. Joint heatmaps have nine channels. Outputs: animation
RGBA, part logits, joint heatmaps, isolated unoccluded torso RGBA.

## Dataset
```sh
python training/diypets_2d/01_build_cc0_dataset.py --output dataset --count 216
```
Default: 216 original parametric identities x 3 actions x 3 styles x 2
palettes = 3,888 samples, 31,104 target frames. Original analytic 3D
ellipsoids are rasterized with shared orthographic projection and exact
visibility labels; no external asset or Blender is needed for this fallback.
Optional `--blender-rigs path` saves original one-hot-weighted Blender rest
rigs. `--external --registry training/diypets_2d/asset_registry.json` enables
Blender GLB/FBX import, skin-weight face labels, and canonical actions.
Blender uses native Z-up; logical Y-up is normalized at ground zero.
The external source acquisition and Blender import paths are fail-closed,
and no model with ambiguous weights or missing actions is accepted.
Publisher CC0 pages and asset URLs/hashes are recorded. Objaverse candidates
must have exact `license == "cc0"`, animated metadata, animal/character
tags, and pass rig validation. Uploader assertions are evidence, not an
independent legal guarantee; inspect the manifest before redistribution.
The built-in mascots are intended as original CC0 data. No repository
sprites participate in the training dataset; they are audit inputs only.
Review dataset_qa_preview.png and LICENSE_MANIFEST.json before using weights.
Procedural geometric simplification remains a quality limitation. Run
`python training/diypets_2d/audit_gaps.py --output qa` to reproduce the full
216-identity, 5,184-frame pixel-art QA cohort. Four-connected enclosed components
are classified as limb arches only when area >=12 pixels, entirely below the
projected torso center, outside semantic head/torso scanline interiors, and
adjacent to at least two leg classes. All other components are unwanted holes.
The audit reports component, pixel, and affected-frame counts separately; the
historical 1,129 was affected frames, not hole components. These are heuristic
quality metrics, not a guarantee that learned output is valid.

## Local validation
```sh
python -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r training/diypets_2d/requirements-ci.txt
python -m pytest -q training/diypets_2d/test_pipeline.py
python training/diypets_2d/02_train_kaggle.py --smoke-test
python training/diypets_2d/03_export_onnx.py --smoke-test --output /tmp/diypets-onnx --sprites docs/sprites
```
The exporter rejects FP32 parity >=1e-4, dynamic INT8 parity >=1e-2 or
INT8 size >=30,000,000 bytes. Only constant MatMul/Gemm weights are quantized
to avoid unsupported CPU ConvInteger kernels. Model size and parity targets
must be measured, not assumed. The smoke export uses random weights.

## Kaggle Free run
Create repository Actions secrets `KAGGLE_USERNAME` and `KAGGLE_API_TOKEN` (new Kaggle API token, not the legacy key). On the same-repository draft PR from `feat/diypets-2d-model` to `main`, add the
`run-kaggle` label from GitHub Mobile to request training (create the repository
label first if absent). Removing and re-adding it requests another run.
Opening or synchronizing the PR runs CPU validation only; the label event runs
CPU validation again and launches only on success. Forks and unrelated labels
cannot launch. Label defaults are 20 total epochs, 216 identities, batch 4,
no resume dataset. CI publishes `dataset-qa` and `onnx-validation` artifacts,
including available diagnostics on failure. Manual dispatch remains available
where GitHub permits it; no merge is required for the PR-label path. Do not
merge without review. Alternatively from a clean feature-branch checkout:
```sh
python -m pip install -U kaggle
# Set KAGGLE_API_TOKEN securely in your environment before pushing.
python training/diypets_2d/kaggle/build_kernel.py --username YOUR_KAGGLE_USERNAME
kaggle kernels push -p training/diypets_2d/kaggle --accelerator NvidiaTeslaT4
```
The packager sets the kernel ID to `YOUR_KAGGLE_USERNAME/diypets-2d-train`.
The packager embeds code and the two audit sprite PNGs; never embeds credentials.
It mutates the generated run.py and metadata locally; use a clean checkout
for each submission, do not commit the generated payload.
The Kaggle script checks two actual T4 GPUs, tries optional acquisition in an
isolated package target, falls back to procedural data, runs torchrun DDP FP16,
saves ckpt_latest.pt atomically every epoch, metrics.jsonl, dataset preview and
manifest, real-mascot audit PNGs every five epochs, and ONNX exports after training.
Kaggle availability and quotas are external constraints. Resume by attaching
a private dataset containing exactly one ckpt_latest.pt; pass resume_dataset
owner/slug to workflow or --resume-dataset to packager. Resume epochs are
total epochs. No automatic cross-session checkpoint transfer is assumed.
