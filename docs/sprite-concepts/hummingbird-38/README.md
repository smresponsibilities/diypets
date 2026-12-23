# Hummingbird #38: exact preview repair, separate hover study

![Eight native-sized poses; original export above, registered hover on alternating light/dark checks below](contact-sheet.png)

| Preview | What changed |
| --- | --- |
| [Walk reference repaired](walk-repaired.gif) | Eight bytes, one transparency-index byte per GIF frame. Eight native 128px poses; 140ms per frame. Original placement, local palettes and compressed image data intact. |
| [Hover study](hover-review.gif) | Same eight visible poses and alpha masks, integer translations only. The bill/eye stay put while the wings beat. Eight frames, 140ms, infinite loop. This is an alternate review animation, **not** a retroactive change to the reference or pack. |

## What went wrong

The [published source files](../../sprite-references/38) supply a valid 150ms `preview.gif` and a broken 140ms `walk.gif`. They are not byte-identical, but the only 16 differing bytes lie in the eight Graphic Control Extensions: the delay and transparent-color index of each frame. The 140ms export marks color 0 transparent every time even though the correct index varies across local palettes. It draws opaque black corners and knocks out a few colored pixels inside the bird. The repair reads each verified index from the matching preview, preserving the faster delay. The tool refuses files with differing artwork or a cropped image descriptor; it never keys black pixels by eye.

**Verification:** the repaired GIF decodes pixel-for-pixel identically to the existing transparent 150ms preview in all eight frames. It does **not** restore the original atlas's graded alpha. On the first pose, the 128px reference icon at alpha ≥128 covers 3,768 pixels; the binary GIF covers those plus 284. The thin dark edge on light backgrounds is visible in the contact sheet. Do not ship this derivative as a lossless atlas or paint over the reference.

**Motion:** the reference keeps the slim left-facing bill, green wing, ruby throat, cream belly, and dark tail. In the original stationary playback, the iris jumps 11 Manhattan pixels at the loop boundary (12 max between frames). The separate hover study limits that motion to one pixel between any neighbors and zero across the seam. This is an eye landmark measurement, not a universal smoothness score. The wing silhouettes still intentionally change on the beat; the feet are airborne, so this does not prove a grounded walk. The 128px sheet was inspected on alternating backgrounds. Full pack sheets, XML decoding, native GUI behavior, and pet-process idle RSS are unverified.

## Reproduce

With Python 3 and Pillow 13.0.0, from this folder:

```sh
python rebuild.py
python -m unittest -v test_review.py
```

The six checks cover the original failure, exact RGBA readback, all eight frame identities including the seam, pixels composited on both backgrounds, source/atlas limitations, negative mutation controls, and byte-for-byte rebuild. The three inputs are pinned in `receipt.json`. No network, shipped assets, catalog entries or profile edits are required. Keep [#38](https://github.com/smresponsibilities/diypets/issues/38) open until original-pack parity and the [#73 gates](https://github.com/smresponsibilities/diypets/issues/73) have real evidence.
