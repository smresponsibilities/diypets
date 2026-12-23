# Experimental isolated AI workspace

Current main is one package (diypets) with three binaries, not a runner/creator workspace.
This nested workspace deliberately leaves the existing desktop package, root lockfile,
runner, GUI creator and PRs #15/#16 untouched. The separate Creator executable exposes
the new headless command; integrating that into the existing GUI executable is pending.

Build: cargo build --manifest-path crates/Cargo.toml -p diypets-creator --features ai-onnx

Run the resulting crates/target/debug/diypets-creator animate-ai --input sprite.png
--model-dir models --action walk --steps 12 --cfg 2.5 --palette-lock --out-dir output.

The default schedule follows PR #16 at 6979bac622006e083296a69aa707c4138719705c:
linear 1 to .05, all Heun corrections, guided final clean at .05.
Pass --shifted-schedule for the requested alternate power-1.25 schedule with final clean jump.
These are different algorithms and must not be treated as numerically interchangeable.

Models are local only. Generate a tiny CI bundle with
python scripts/export_dinov2_onnx.py --tiny-mock --output models.
The real encoder exporter supports --precision fp32 or fp16 and refuses parity
errors >= 0.001. Add --denoiser models/diypets-2d-pro-fp16.onnx to write a
manifest for an exported model already in that directory. Only trusted,
self-contained ONNX bundles should be used. No automatic model downloads at inference.

The manifest maps stable model IDs to filenames, SHA-256 and tensor specs.
The Pro FP16 exporter keeps FP32 graph boundaries; action_id is i64.
The same registry and session abstraction can load future 3D models.
DIYPETS_EP selects auto/cpu/cuda/directml/coreml; accelerators require feature
flags and corresponding native runtime support. CPU is the CI reference.

Benchmark: python scripts/benchmark_diypets_2d.py --creator <executable>
--model-dir models --out benchmark. Add --strict for trained-model quality gating.
Tiny results are smoke only; eye/neutral-pockets checks are proxies and need
semantic validation. The pure math engine maps sit to sleep (no exact sit action).
The benchmark does not use the training audit's fractional sprite normalization:
it preserves integer pixel blocks and fails if a tile cannot fit.

Optional --grid-lock snaps whole native cells; --outline-lock makes alpha crisp
and applies a one-native-pixel inner contour only when Tile 0 uses dark ink.
--baseline-lock corrects a one-pixel walk/idle drift for 1x grids; on larger
grids it intentionally does not shift the frame by a fractional native pixel.
The benchmark's locked variant enables these flags in addition to palette lock.
For a dynamically linked runtime build use --no-default-features --features
load-dynamic on the runtime crate, with ORT_DYLIB_PATH set to a compatible library.

Pure-math benchmark placement crops one nonzero-alpha union over all eight
frames, then uses one integer multiplier (or logged integer divisor fallback)
and one bottom-center anchor with at least a one-pixel transparent border.
The JSON report includes original/output bounds and transform metadata so
motion distances are auditable. Integer downscaling may quantize motion;
losslessness is explicitly reported, never assumed. CI decodes every walk
contact sheet and GIF for all five mascots and validates eight 140ms GIF frames,
looping, 4x nearest-neighbor pixels, and the two report formats.
