# T-Rex #52: original master and four-pose sprint study

**Owner review, not part of the shipped roster.** The squat head, tiny forearms,
long counterweight tail, copper-gold top and moss underside are a new
left-facing design. This does not reuse, modify or relicense the legacy
Raptor (#41), the old Green Dragon archive (#37), or the shipped Stegosaurus.
The sources are deterministic game-art polygons in `render.py`, not borrowed
character assets. Approval is requested for this specific master and movement
direction before the rest of Golden Reference #73.

![Idle master and four separate contact/flight poses](contact-sheet.png)

| Pose | Ground | Evidence |
|---|---:|---|
| Standing reference | 28 | Full, unshifted 32×32 source frame |
| Contact A | 28 | Near foot planted; far foot folds |
| Flight A | 25 | Both feet clear; torso bob authored |
| Contact B | 28 | Far foot planted; near foot follows |
| Flight B | 25 | Both feet clear before wrapping back to contact A |

The review plates use the 128 px runner target and 256 px preview (2× target).
The 32 px master scales only by an integer, exactly byte-reversible when reduced
by nearest neighbor. All five drawings have transparent corners, binary alpha,
a connected alpha silhouette, and a fixed eye detail. All four neighboring
alpha masks (including loop wrap) differ by at least 92 native positions.
Decoded GIFs retain four distinct frames and 140 ms per frame at 128 px and
256 px. The local H.264 256×256 video decodes as 126 frames and is a normal
30 fps playback preview, not an additional source asset.

```sh
python docs/sprite-candidates/t-rex/render.py /tmp/diypets-t-rex-review
```

**Not passed or requested yet:** complete 16-frame gait, walk/turn, fall/rest,
species action, authored full four sheets, eSheep pack installation, native
runner/Settings/Studio and per-pet idle RSS. Source-only SVG is a master reference,
not a rig with independently validated joint animation. No catalog, package,
built-in, runtime API, or release changes.
