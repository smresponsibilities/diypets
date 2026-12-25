# Sparrow #43: review the eight frames that actually play

![Eight decoded Sparrow walk frames at 128px on both light and dark checkers](playback-sheet.png)

The [archived contact sheet](../../sprite-references/43/contact_sheet.png) is a useful pose overview, not a timeline. Its ten cells include two exact duplicate pairs (1/7 and 2/8), and cells 9 and 10 show small detached fragments. The actual [walk](../../sprite-references/43/walk.gif) and [preview](../../sprite-references/43/preview.gif) both decode to the same **eight unique RGBA frames**, with one connected foreground shape per frame and transparent corners. The durations differ: 140 ms vs. 200 ms per frame. The authored bird, amber/brown feathers, blue eye and foot silhouettes are unchanged. The sheet above shows the actual walk frames at 128 px without scaling or interpolation.

The wrap changes 6,231 RGBA pixels; the largest within-cycle transition changes 5,783. Several poses visibly lift the toes. The displayed bottom pixel ranges from y=94 to y=115 (zero-based), so the asset itself cannot establish an eSheep GroundY anchor or exact touchdown sequence. These are review observations, not a numeric smoothness verdict. No registration, timing changes, interpolated poses, or speculative removals were applied. In particular, do not remove frame pixels to fix artifacts that only appear in the old montage.

**Remaining native gate:** recover the original atlas/XML, then verify GroundY and semantic motion IDs against Highland Cow and test the compiled desktop pipeline and idle pet-process RSS. These derivatives cannot prove original-atlas fidelity or runtime readiness. Source provenance remains as documented in [#43](https://github.com/smresponsibilities/diypets/issues/43); no shipped roster change.

## Reproduce

With Python 3 and Pillow 13.0.0:

```sh
python -B rebuild.py
python -B -m unittest -v test_review
```

[Exact receipt](receipt.json): source digests, decoded frame identities, 8-neighbour component counts, extents and pixel changes. Six checks cover source pinning, independent playback timing, a detached-pixel negative control, mismatched pose rejection, and exact recompositing of every frame on both backgrounds.
