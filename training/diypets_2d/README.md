# DIYPets-2D v1 (experimental)
Model 1 is independent of the deterministic 3D inflator. 12,277,480 trainable
parameters; no VAE. The interface is NCHW float32, sprite [B,6,128,128]
(straight RGBA in [0,1] + XY in [-1,1]), action_id int64 [B] (idle=0,
walk=1, run=2, hop=3, sit=4, pet_react=5), phase float32 [B] in cycles. Nine foreground parts plus bg
make **10** logits. Joint heatmaps have nine channels. Outputs: animation
RGBA, part logits, joint heatmaps, isolated unoccluded torso RGBA.

## Dataset
```sh
python training/diypets_2d/01_build_cc0_dataset.py --output dataset --count 216
```
The mobile launch defaults to 1,200 original parametric identities and six actions, with compact style sampling for Kaggle runtime. The local factory supports expanded procedural styles and palettes. Original analytic 3D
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
216-identity, 10,368-frame six-action pixel-art QA cohort. Four-connected enclosed components
are classified as limb arches only when area >=12 pixels, entirely below the
projected torso center, outside semantic head/torso scanline interiors, and
adjacent to at least two leg classes. All other components are unwanted holes.
The factory seals only unwanted enclosed defects, preserving anatomically classified arches, and asserts no unwanted pinholes remain. The audit reports component, pixel, and affected-frame counts separately; the historical 1,129 was affected frames, not hole components. This does not guarantee that learned output is valid.

## Local validation
```sh
python -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r training/diypets_2d/requirements-ci.txt
python -m pytest -q training/diypets_2d/test_pipeline.py
python training/diypets_2d/02_train_kaggle.py --smoke-test
python training/diypets_2d/03_export_onnx.py --smoke-test --output /tmp/diypets-onnx --sprites docs/sprites
```
The exporter rejects FP32 parity >=1e-4, INT8-candidate parity >=1e-2 or INT8-candidate size >=30,000,000 bytes. It exports FP32 and FP16 and tests dynamic and selective per-channel INT8 QDQ weight-storage candidates, including mixed INT8/FP16 storage with FP32 activations. This is not a claim of end-to-end integer inference or speedup. The JSON report identifies the selected mode and measured errors; no candidate is promoted unless it passes every gate. The smoke export uses random weights; actual EMA checkpoint exports must pass again.

## Kaggle Free run
Create repository Actions secrets `KAGGLE_USERNAME` and `KAGGLE_API_TOKEN` (new Kaggle API token, not the legacy key). On the same-repository draft PR from `feat/diypets-2d-model` to `main`, add the
`run-kaggle` label from GitHub Mobile to request training (create the repository
label first if absent). Removing and re-adding it requests another run.
Opening or synchronizing the PR runs CPU validation only; the label event runs
CPU validation again and launches only on success. Forks and unrelated labels
cannot launch. Label defaults are 60 total epochs, 1,200 identities, effective batch 32 per GPU (64 global), no explicitly supplied resume dataset. Microbatch gradient accumulation bounds T4 memory; coordinated OOM backoff halves effective batch without dropping samples. CI publishes `dataset-qa` and `onnx-validation` artifacts,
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
The packager embeds code and every repository audit sprite PNG; never embeds credentials.
It mutates the generated run.py and metadata locally; use a clean checkout
for each submission, do not commit the generated payload.
The Kaggle script checks two actual T4 GPUs, tries optional acquisition in an
isolated package target, falls back to procedural data, runs torchrun DDP FP16,
uses linear warmup/cosine LR, coherent augmentation, MS-SSIM/gradient losses and EMA evaluation. It saves ckpt_latest.pt atomically every epoch or at the 10.5-hour session guard, metrics.jsonl, dataset preview and manifest, all-mascot audit PNG/GIFs every five epochs, and EMA ONNX exports after training. Head preservation uses a translated-patch mismatch proxy; hopping has intentional ground motion.
Kaggle availability and quotas are external constraints. Resume by attaching
a private dataset containing exactly one ckpt_latest.pt; pass resume_dataset
owner/slug to workflow or --resume-dataset to packager. Resume epochs are
total epochs. The conventional mounted path /kaggle/input/diypets-2d-train/ckpt_latest.pt is auto-detected; an earlier checkpoint must still be attached as input. No automatic cross-session dataset publication or transfer is assumed. Earlier three-action checkpoints are incompatible with this six-action schema.
