# DIYPets2DPro (experimental)
Model 1 is now a quality-first joint eight-frame RGBA flow-matching model, separate from the deterministic 3D inflator. It uses lossless pixel unshuffle/shuffle, a four-level spatiotemporal UNet, a parallel ReferenceNet, circular temporal attention, DINOv2 semantic cross-attention, annealed REPA-style alignment, and a full-resolution warp/synthesis head. The earlier single-frame baseline remains in model.py for regression comparison; it is not the Kaggle training/export path.

## Data and licensing
The supervised dataset remains exclusively original procedural or explicitly CC0 assets with LICENSE_MANIFEST.json. The pretrained teacher is the original DINOv2 ViT-B/14 (Apache-2.0, not CC0; https://github.com/facebookresearch/dinov2/blob/main/LICENSE). It is an expressly separate pretrained model dependency, not a CC0 dataset asset. Its upstream pretraining corpus is not asserted to be CC0. Repository mascots are evaluation-only. Full training fails if the pretrained teacher cannot load; only CI uses a frozen deterministic stub. DINOv2 patch size is 14, giving a 16x16 token grid at 224x224.

```sh
python training/diypets_2d/01_build_cc0_dataset.py --output dataset --count 1200 --compact --palettes 1
python training/diypets_2d/audit_gaps.py --output qa --count 216
```

Actions in order: idle, walk, run, hop, sit, pet_react. Dataset items return ref [4,128,128], target [8,4,128,128], action, semantic part mask, nine joint heatmaps and torso RGBA. RGBA is in [-1,1]. The dataset retains all existing synchronized augmentations, CC0 filters, anatomical pinhole repair and identity-disjoint splits. The procedural QA gate requires zero unwanted holes and zero multi-island frames in the 216-identity, 10,368-frame cohort. Legitimate limb arches remain transparent.

## CPU CI
```sh
python -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r training/diypets_2d/requirements-ci.txt
python -m pytest -q training/diypets_2d/test_pipeline.py
python training/diypets_2d/02_train_kaggle.py --ci-smoke
python training/diypets_2d/03_export_onnx.py --ci-smoke --output /tmp/diypets-onnx --sprites docs/sprites
```
The smoke test uses tiny_ci widths, eight-frame forward/backward for five steps, four-step guided Heun sampling, and full-width parameter count and meta shape checks. The CPU ONNX smoke uses random tiny weights, not trained full-width weights. No INT8 or model-size constraint remains. The exporter requires max absolute error <0.005 on every output, including real sprite fixtures. FP16 retains FP32 sensitive warp/normalization operators for numerical correctness. The denoiser ONNX takes five inputs: noisy_rgba [B,8,4,128,128], flow_t [B], reference_rgba [B,4,128,128], action_id [B], dino_tokens [B,256,768] (128 in CI). Outputs x0_pred, part_logits, joint_heatmaps, torso_rgba, flow, gate. A host must provide DINO tokens and Heun/CFG integration; a single ONNX invocation is not the animation sampler.

## Kaggle Free (2x T4)
Keep repository secrets KAGGLE_USERNAME and KAGGLE_API_TOKEN. From same-repo Draft PR #16 add run-kaggle to launch after CPU validation. Opening/synchronizing the PR only validates. No main merge needed. Defaults: 80 epochs, 1,200 procedural identities, 16 sequences per GPU accumulated from 2-sequence microbatches (32 global, 256 frames per optimizer step), 4 loader workers, AMP FP16, AdamW lr 1.5e-4 betas .9/.95 wd .01, 5% warmup/cosine, grad clip 1, EMA .999. Two T4s are verified by the kernel before training. OOM backoff uses smaller microbatches; actual GPU memory and throughput must be measured. The time guard is 10.5 hours from kernel start and reserves the remaining session time for checkpoint/export. The 80 epochs are a target across sessions, not a promise that a free session can finish them.

```sh
python -m pip install -U kaggle
python training/diypets_2d/kaggle/build_kernel.py --username YOUR_KAGGLE_USERNAME
kaggle kernels push -p training/diypets_2d/kaggle --accelerator NvidiaTeslaT4
```
The kernel ID is YOUR_KAGGLE_USERNAME/diypets-2d-train. The packager embeds code and all five audit sprites but no secrets. It mutates its local script/metadata: use a clean checkout. The kernel writes FP32 ckpt_latest.pt and, after complete validation, ckpt_best_ema.pt. Prior single-frame checkpoints are incompatible (schema 3 required). To resume, attach the checkpoint dataset with resume_dataset or mount /kaggle/input/diypets-2d-train/ckpt_latest.pt; cross-session attachment is not automatic. Every five epochs the EMA samples walk, idle, hop for all five real mascots using 12-step Heun and CFG 2.5, and produces annotated PNGs, raw and palette-locked GIFs and strict-invariant diagnostics. These are measured diagnostics, not claims that a trained model has achieved perfect loops or generalization. The final export uses best validated EMA from the current session if present, otherwise latest EMA.
