# Triceratops: stage-one candidate (issue #22)

**Under review, not a sixth built-in.** The shipped roster and offline embedding
are unchanged. The previously closed #72 is not being reopened. Only its
original art and metadata were used, not its old embed/build changes.

Source: archived “Deskpet original art”, attributed to **SM** by [#22](https://github.com/smresponsibilities/diypets/issues/22)
and [#72](https://github.com/smresponsibilities/diypets/pull/72), audited from exact commit
`d8b2c08ff504b949f1c417a41def544352242797`. The script pins the digest of
each of the original XML, PNG, and icon. The original embedded PNG matches
`strip.png` byte-for-byte.

| Stage | Native review grid | What this establishes |
| :--- | :--- | :--- |
| 1. Gait | ![Four native walk contacts](01-gait-contacts.png) | Cells 2/127/3/128 all plant at pixel row 119. The following four swing cells lift 4 px; none was recentered. The recovered runtime walk is eight poses, not a complete new 16-frame gait. |
| 2. Idle / turn | ![Native idle and turn reference](02-idle-and-turn-review.png) | Two idle poses on row 119. Existing turn ID 7 reuses walk frames. This grid does not substitute for a proper authored turn. |
| 3. Fall / rest | ![Native fall and rest review](03-fall-and-rest-review.png) | Removed visibly detached sprite strips from 33 (sleep) and 43/47/51 (drag/fall/recover). The generated review preserves intentional foot/dust effects. The sleep endpoint lifts 6 px; grounded playback still needs review. |
| 4. Frill action | ![Four native species-action poses](04-frill-action.png) | Cell 53 faced right even though the runner mirrors at runtime. Removed edge debris, mirrored that original cell at integer scale. Its other three poses are untouched; the two rising signature frames lift 8 px. |

## Full ordered source roles

[Review four complete source-role strips and five moving GIFs](motion-roles/README.md).
These are the XML-ordered sequences, in contrast with the detail grids above.
Turn/climb reuse and repeated hard-fall/recovery poses are explicit; no native readiness claim.

## Compact review payload

The production parser allocates a 128×128 ARGB buffer for every atlas cell.
The recovered full layout has 160 positions (10 MiB of decoded frame pixels),
yet the XML refers to only 27 distinct cells. The same command writes an
optional `compact/` 9×3 bundle (1.6875 MiB of decoded frame pixels).
All animations refer to the same ordered pixels and retain timing/metadata;
the original cleaned full-grid candidate remains untouched. The hosted Rust
test parses both with the real loader, compares every frame reference and
executes fall/recovery against the compact version. The calculated drop applies
only to the ARGB frame vectors, not total RSS; the actual native memory gate
is still open.

## Reproduce

```sh
python scripts/validate_triceratops_candidate.py --out /tmp/triceratops-review
```

The generated XML and PNG are a paired, standalone **review fixture**, not a
shipping payload. The output also includes the original icon, four 4× dark
checkerboard grids, and 1×/2× 140 ms GIFs of walk/sleep/frill. The workflow adds
4.2-second 256×256 H.264 replays and an exact-source JSON receipt. No workstation
profile is required: parser/state checks and the selected-package Doctor and
generic Studio export smoke run in the hosted Linux job and use temporary paths.

Local run: checked the real XML, all 27 visible referenced cells, canonical
GroundY 119, a two-pixel transparent gutter (all edges and corners), required state
IDs, no gravity on climb, and no invalid transition. Observed 522 removed
nontransparent pixels across the five documented cells; only 53 was reflected.
No limbs/body/walk frames redrawn, interpolated, rescaled, or repositioned.
All three MP4s decode as 126 frames. Neither decoding nor the 4× review grids
certify every animation as production-ready.

**Still open:** retain the recovered original master as an identity reference;
recover or author a proper turn/vertical wall-grip, inspect the sleep/landing
alignment and eye/frill pixels at native scale, review signed-off complete authored
sheets (including gait), run real GUI import and Windows runner/Settings,
and measure the issue’s incremental RSS budget at 128 px. The review workflow
does not add an offline built-in or change the five-pack regression. Real package
inclusion is a separate change only after those gates pass.
