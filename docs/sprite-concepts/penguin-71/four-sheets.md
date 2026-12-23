# Penguin #71 · four role-specific source sheets

Every 2×2 tile is an animation pose, not a gallery or recolor. Most come straight from the already parser-verified 128 px Penguin review XML, whose atlas and binaries remain unchanged (pinned exact object `3aef745d03234ed0ccaa60dc799c89ae28fa5881`). The 128 px tiles round-trip to their 32 px authoring grid without pixel modification.

| Role | Transparent source sheets and playable GIFs | What they cover |
| --- | --- | --- |
| Locomotion | [source pixels 1×](four-sheets/01-waddle-1x-2by2.png) · [pack size 4×](four-sheets/01-waddle-4x-2by2.png) · [play 128 px](four-sheets/01-waddle-128px.gif) · [play 256 px](four-sheets/01-waddle-256px.gif) | Four contact anchors in the 2×2 and **all six** exact runtime waddle phases in the 140 ms GIF; passing poses remain visible. |
| Idle/rest | [source pixels 1×](four-sheets/02-doze-1x-2by2.png) · [pack size 4×](four-sheets/02-doze-4x-2by2.png) · [play 128 px](four-sheets/02-doze-128px.gif) · [play 256 px](four-sheets/02-doze-256px.gif) | Four full stock doze poses at 320 ms; no clipped alpha or foot drift. |
| Turn/transition | [source pixels 1×](four-sheets/03-turn-1x-2by2.png) · [pack size 4×](four-sheets/03-turn-4x-2by2.png) · [play 128 px](four-sheets/03-turn-128px.gif) · [play 256 px](four-sheets/03-turn-256px.gif) | Four pose anchors at 140 ms. One new intermediate turns the head and bib first; **that intermediate is review-only**, not in the original runtime XML. The review ping-pongs for repeated inspection, while the stock player turns once and then flips. |
| Landing/recovery | [source pixels 1×](four-sheets/04-soft-landing-1x-2by2.png) · [pack size 4×](four-sheets/04-soft-landing-4x-2by2.png) · [play 128 px](four-sheets/04-soft-landing-128px.gif) · [play 256 px](four-sheets/04-soft-landing-256px.gif) | Four exact soft-landing compression-to-recovery poses at 100 ms. The preview reverses its intermediate poses, not a claim that the engine repeats landing. |

![Role contact sheet](four-sheets/contact-sheet.png)

Visually examined FFmpeg decoder timeline snapshots for all four GIFs. It sampled complete ordered repeats at 50 fps, with exact holds across at least two cycle seams each. The original abrupt opening turn changed 259 native pixels; the head-first opening changes 101 and the latest maximum internal transition is 240, so the intervention did not simply move a larger jump one frame later. Waddle seam 158 versus internal max 175. See [decoded playback receipt](four-sheets/playback-receipt.json).

From this directory with Python 3/Pillow (and FFmpeg for the final timed replay):
```sh
python -B source_sheets.py --out four-sheets
python -B source_sheets.py --out four-sheets --verify --play
```

Verification rejects a different input XML, malformed sheet size or ground/pixel grid, duplicate pose, wrong frame order/holds/loop, and extra or missing media; it generates into a clean temporary directory and compares all 18 output files semantically. Use `--play-strip /tmp/penguin-loop-review.png` alongside `--play` to inspect actual decoded repeats. Draft only. Prior sources, native pack/GIFs and roster unchanged. No full master or Golden Reference #73 acceptance, native UI/RSS, or re-verification of the new intermediate in the Rust player is implied.
