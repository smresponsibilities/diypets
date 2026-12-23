**New:** [parser-verified eSheep candidate, real gait, wall climb and authored transitions](review-pack/README.md). The original master and gesture evidence remain valid and unchanged below.

# Raccoon #47: native master and snack gesture

**Original art study, pending approval.** This is the proposed left-facing
raccoon identity: ringed tail, charcoal face mask, ginger snack and low-to-ground
stance. It is intentionally not an installed mascot, not a re-use of the Dog
pack, and not borrowed from another desktop pet.

![Raccoon idle master and snack-offering pose](poses.png)

- Hand-authored 32×32 raster coordinates in `render.py`.
- Both figures have a fully transparent perimeter at the outer corners, omit
  shadows and retain strictly binary alpha. The PNG at 128×128 is true
  nearest-neighbor 4×; scaling back recovers the native RGBA bytes.
- The gesture changes 41 pixels, restricted to the face/front paw and the
  held snack. The hind foot is byte-identical and the lowest supported row
  remains 27 on both figures. No recentering or rescaling hides drift.
- The snack raising/dipping render is a single alternate pose, not a loop or
  a production input-stealing effect. It requires no pointer automation.

Reproduce with `python docs/sprite-candidates/raccoon/render.py /tmp/raccoon-study`.
The next stage, after the master is approved, is authored four-contact walk
and fast walk; then idle/turn, climb/fall/rest, and a true signature snack
action. A separate validated pack will need native cutouts/loop videos,
eSheep IDs and transitions, Studio and installed runner/Settings smoke, and
the measured <5 MB incremental idle RSS gate. No catalog or five-pack roster
changes are made here.
