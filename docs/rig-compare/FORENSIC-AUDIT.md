# Independent forensic audit — 381d4a4

Executed 2026-12-01 against the original publication tree a884f2346525b973d190db3954cf4b4c99eaf829 and data tree 55ffbba81228c5c3437a3948520071d0ce0a79c9.

## Archive
All 123 JSON files, 528 cards, 4,224 frames decoded. 0 blank frames, 0 nonbinary-alpha pixels, 0 nonzero RGB values in transparent pixels, 0 dimension/area/lowest-row/border-count/diagnostic-coordinate mismatches. All file card counts and per-file unique IDs passed. 556 within-strip repeated frames (exact RGBA equality, not necessarily adjacent); no completely static strips. Multiple historical Bone-FK revisions have identical output; 3P/MLS breathing often matches. Bird and swimmer smoke files have byte-identical JSON across walk/run/breathe for each fixture, so these do not demonstrate distinct action semantics. Original archive preserved. Source commit-to-blob checks matched 16/16 commit references, 15 distinct blobs; d53b5e3 and d0e00ba are an explicitly identified alias. Full pixel reproducibility is not certified for every card. Three polar-bear run strips were independently regenerated from original sources and matched saved PNG bytes exactly: 7ca9f99-3p, d0e00ba-bone_fk, IMP-3-bone_fk.

| Stack | Frames | Border contacts (decoded and compared to recorded) | Sum of recorded distinct RGB novelty per strip | Recorded holes | Recorded run jitter sum |
|---|---:|---:|---:|---:|---:|
| IMP-1 | 360 | 0 | 182 | 517 | 64 |
| IMP-2 | 360 | 0 | 0 | 517 | 64 |
| IMP-3 | 360 | 0 | 0 | 517 | 0 |
| IMP-4 | 360 | 0 | 0 | 566 | 0 |
| IMP-5 | 240 | 0 | 0 | 409 | 0 |

RGB/holes/islands aggregate from stored diagnostics, not independently recomputed from every original rig palette. IMP-5 has only two engines; totals not directly comparable with three-engine stacks. Zero border contact applies to all archived improvement frames, not arbitrary future input.

## Executed invariants
- 3x3 numbered RGBA identity raster, epx.factor=1, using actual rasterizeTriEpx source. Original round returned [5,6,6,8,9,9,8,9,9]; floor replacement returned [1,2,3,4,5,6,7,8,9].
- Four-neighbor hole-fill test: original seal produced [127,63,63,255] (invented color); IMP-2 majority seal produced [255,0,0,255] (existing neighbor). Final palette snap in IMP-2+ is a separate safeguard.
- Actual cleanRgbaPixels source on original first-tile RGBA: polar bear 6285 -> 6347 opaque (+62), goat 6558 -> 6568 (+10), both 8973bfa and main retain these counts; corrected IMP-5 combined cleaner retains both counts. This verifies cleaner-level retention, not every animated paw pixel.
- IMP-4 adds 49 archived holes vs IMP-3. Rear-region area is a spatial proxy, not segmented limb ownership; no claim of tear-free ownership.
- Grounded run jitter sum reaches zero in real mascot IMP-3/4/5, biped 5->0 in archived smoke baseline vs IMP-3. Bird/swimmer IMP-2 vs IMP-3 unchanged. Crawler was not included in the saved smoke archive.
- Four synthetic fixtures present (biped, bird, swimmer, blob). Bird/swimmer action equivalence and IMP-4 biped hole remain known limitations.

## Live Lab preview
Actual isolated renderer adapter exercised 21 candidates on the synthetic biped shared rig (168 newly generated frames): all completed, IMP-1+ border counts 0, IMP-2+ RGB novelty 0, IMP-3+ jitter 0 on this test. Moving a foot pin altered IMP-3 Bone-FK PNG bytes; restoring serialized original pin coordinates reproduced the exact PNG bytes. GIF encoder returned GIF89a data. Adding a custom anchor at one tested position produced no further pixel change; arbitrary custom anchor influence is not certified. Native required pins cannot be deleted; custom anchors can be added/deleted with engine-supported parent topology. No arbitrary bone graph claimed. Live preprocessing preserves user mask by passing cleanBg=false to renderer, so renderer-specific historical cleaning is not replayed on manually cleaned uploads.

Live tab offers local image import, deterministic cutout (no licensed ML dependency), palette quantization, mask brush, editable pins, one worker, synchronized candidate comparison, export. Skeleton view shows animated pin guides, not renderer-specific deformed triangle mesh. No automatic change to production renderer. Browser acceptance against the public URL blocked by network/DNS in the current environment; no screenshot or zero-console-error claim. tools/playwright_live.py is an executable acceptance test, not evidence of a passing run. Chromium mobile emulation is not physical iPhone Safari.
