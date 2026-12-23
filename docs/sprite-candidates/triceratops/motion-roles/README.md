# Triceratops #22: four ordered source-role sheets

These are review derivatives of the cleaned, hash-pinned #72 source in the parent draft, not new or shipped sprites. They complement the four 2×2 detail grids with full ordered state rows. Every source sheet cell is 128 × 128 RGBA, keeps the original pixel placement, and is indexed by source tile in [the receipt](motion-roles.json). Blank slots are transparent padding, not poses.

| Review role | Complete ordered source row(s) | Moving preview |
| --- | --- | --- |
| 1. Gait | [Walk then fast walk](01-gait-source.png), one eight-pose row per state. State 8 uses the same art at a faster pace; there is no second authored gait. | [Walk, 200 ms per pose](walk.gif) |
| 2. Idle / turn | [Idle and reused turn](02-idle-and-turn-source.png). The turn row is recycled from the first three walk cells, not an authored turn. Independent wall grip/climb is also missing. | [Idle, XML cadence with holds preserved](idle.gif) |
| 3. Fall / rest | [Hard fall, recovery, soft fall, and sleep](03-fall-and-rest-source.png), top to bottom. These are separate rows, not one continuous animation. Recovery replays the first three hard-fall poses, exact RGBA pairs 45/49, 46/50, 47/51. A detached mark above 47/51 is visible and left untouched pending art intent review. | [Hard fall into recovery](hard-fall-and-recover.gif) · [Sleep](sleep.gif) |
| 4. Signature | [Four species-action poses](04-frill-source.png), the known original frill gesture. | [Frill, 300 ms per pose](frill-action.gif) |

The GIFs loop one XML sequence for inspection, not the full native state machine. Hard fall's 95 ms steps are encoded as 100/90/100/90 ms (GIF uses 10 ms ticks), followed by recovery at 150 ms. Identical consecutive idle/sleep poses are held for their combined time, never dropped from the transparent sheets. The visual previews use an opaque light background and GIF palette quantization; the tested maximum individual channel error was 14/255 and mean channel error per frame at most 1.519/255. The PNGs remain exact RGBA. A full gait, true turn/climb, native application playback, and incremental RSS aren't certified by this review.

## Alternate landing recovery

[Compare the source handoff and a new four-pose landing-to-stand proposal](../alternate-recovery/README.md). It does not replace or alter the source roles, pack or runtime.

## Regenerate and verify

From the repo root, download the three pinned sources to an isolated folder with the parent candidate’s own fetch method (its expected SHA-256 checks run before decoding):

```sh
python -c 'import sys; from pathlib import Path; sys.path.insert(0, "scripts"); import validate_triceratops_candidate as c; p=Path("/tmp/triceratops-source"); p.mkdir(exist_ok=True); c.fetch(p)'
cd docs/sprite-candidates/triceratops/motion-roles
python -B rebuild.py --source-dir /tmp/triceratops-source
DIYPETS_TRI_ORIGINAL=/tmp/triceratops-source python -B -m unittest -v test_review
```

Tested with Pillow 13.0.0. Six checks passed: all PNG cells/order including aliases, decoded GIF timing/color bounds, hold and fall rounding, invalid source rejection, and byte-identical regeneration of all ten assets from an empty output directory.
