# Crab #51 · four animation role sheets

Four different 2×2 animation roles, not gallery panels. Original Copper Pot master, source motion study, and independently native-parser-tested pack are retained unchanged. Source 32 px pixel grid maps exactly to the 128 px parser-tested atlas `fa4a212dfca65f96d2c162c9cacd961f9cbdc90d`; transparent margins, binary alpha, and fixed floor-contact row 112 preserved.

| Role | Real source sheets / playable GIFs | Evidence |
| --- | --- | --- |
| Side step | [native source](four-sheets/01-side-step-1x-2by2.png) · [pack-size sheet](four-sheets/01-side-step-4x-2by2.png) · [animated 128 px](four-sheets/01-side-step-128px.gif) · [animated 256 px](four-sheets/01-side-step-256px.gif) | Source captures four planted-step anchors; 140 ms GIF retains all six original claw-bob and stepping phases. |
| Tuck rest | [native source](four-sheets/02-tuck-rest-1x-2by2.png) · [pack-size sheet](four-sheets/02-tuck-rest-4x-2by2.png) · [animated 128 px](four-sheets/02-tuck-rest-128px.gif) · [animated 256 px](four-sheets/02-tuck-rest-256px.gif) | Four exact claw-tuck and eye poses at 320 ms, visible uncut feet and highlights. |
| Turn | [native source](four-sheets/03-turn-1x-2by2.png) · [pack-size sheet](four-sheets/03-turn-4x-2by2.png) · [animated 128 px](four-sheets/03-turn-128px.gif) · [animated 256 px](four-sheets/03-turn-256px.gif) | Four pivot poses at 140 ms; near claw starts lifting before shell rotates. The new intermediate is preview-only. FFmpeg preview shows the one-shot turn in reversible order for study. |
| Landing | [native source](four-sheets/04-soft-landing-1x-2by2.png) · [pack-size sheet](four-sheets/04-soft-landing-4x-2by2.png) · [animated 128 px](four-sheets/04-soft-landing-128px.gif) · [animated 256 px](four-sheets/04-soft-landing-256px.gif) | Four exact floor compression/recovery poses at 100 ms from the soft-landing sequence. Preview ping-pongs for review, not a looping native landing. |

![All actual role cells on dark checkerboard](four-sheets/contact-sheet.png)

Visual review used snapshots of the real FFmpeg playback stream: 88, 136, 88, and 63 samples at 50 fps, passing two loop boundaries plus literal authored holds. In turn, I observed a sudden shift from side-on to square-on and added a gradual near-claw lift and far profile clue. The opening changes from 220 to 124 native-grid pixels, from 220 to 205 for maximum internal step. Exact visual loop frame IDs/timings and wrap counts are in [the receipt](four-sheets/playback-receipt.json). All 16 source-sheet cells are visually connected at the native grid. New turn is not claimed as parsed runtime; the original XML, previous Rust proof and roster stay unchanged.

Python 3 + Pillow, run inside this folder; FFmpeg required only for timed replay:
```sh
python -B source_sheets.py --out four-sheets
python -B source_sheets.py --out four-sheets --verify --play
```

Verification regenerates into a fresh temporary directory and compares 18 files by semantic pixels, frame order, literal holds, loop flag, native geometry, pinned source object, and the receipt. `--play-strip /tmp/crab-loops.png` displays actual timed decoder snapshots for a visual second opinion. No claims about native GUI, idle RSS, authored full #73 pack sign-off or shipping.
