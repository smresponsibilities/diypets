# Whale #45: separate the tail kick from the loop seam

![Native-size Whale frames 6, 7, 8, and 1 on light and dark backgrounds](whale-tail-diagnostic.png)

The [140 ms walk](../../../sprite-references/45/walk.gif) and [180 ms preview](../../../sprite-references/45/preview.gif) differ by exactly eight bytes: the low delay byte in each frame’s GIF Graphic Control Extension. Palette, artwork, and disposal bytes are unchanged. Real decoder readback confirms eight matching unique poses, transparent corners and one 8-connected foreground shape per pose.

The first-pass audit found 3,280 RGBA pixels change at wrap (8→1), versus a maximum of 3,022 inside the loop. That metric includes the head and body. The actual tail stays raised across 8→1. For columns 101–127, the tail’s mean opaque-pixel row moves **2.456 px** across the wrap, while the visible kick at **6→7 moves it 17.372 px**. Shifting the sampling boundary to column 98 or 104 yields the same ordering, with a wrap of 2.383–2.667 px and an internal kick of 16.336–18.521 px. The image highlights the sampled half-plane with orange marks at each top and bottom margin. These measurements distinguish the seam from the authored kick; they do not prove the complete original animation set has the right timing.

**Disposition: preserve both GIFs.** No frame reordering, soft-alpha or watercolor reconstruction, automatic waterline placement, or speed change. The original 4-sheet atlas/XML and native swimmer acceptance (including the real surface/dive path and pet-process RSS) are still unverified.

## Full native-size swim sheet and moving previews

![All eight native-size poses at original frame spacing and their measured tail positions](swim-playback-proof.png)

- [Transparent 8 × 1 sprite sheet](swim-8x128.png), eight 128 × 128 px cells. Every decoded RGBA pixel is reproduced; no scaling or palette change.
- [Play the 140 ms loop](swim-review-140ms.gif) or [play the 180 ms loop](swim-review-180ms.gif). These are separate regenerated review GIFs, not original archive bytes. Both loop indefinitely with the exact same eight poses, palette colors, binary alpha, and per-frame durations as their corresponding sources.

This is one verified legacy swim strip, not the original 16 × 10 atlas or a production XML animation map. With Pillow 13.0.0, rebuild and check locally:

```sh
python -B review.py
python -B -m unittest -v test_review
```

[Exact motion and timing receipt](receipt.json). Eight tests cover the real frame control bytes, mismatched artwork rejection, connected alpha, independent tail windows, and byte-for-byte rebuild, exact RGBA for each transparent sheet cell and both GIF exports, and refusal of unrepresentable alpha.
