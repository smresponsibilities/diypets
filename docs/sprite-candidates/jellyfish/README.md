# Moonbell Jellyfish #59: original master, pulse, and drift

**Review only.** This scope is one original Jellyfish, not an Octopus variant.
The native-pixel hood uses restrained sea-green opacity cues, an inky
underside and paired violet threads. Pale glints stay confined to the
upper bell; there are no flashing whites or particle effects. The
existing Swordfish and Whale references are not source inputs or reused art.

![Eight distinct native-target original pulse poses](contact-sheet.png)

## Motion and pixel evidence

- The eight native 32px bell poses are authored directly; variation comes
  from a changing canopy radius/height and thread curl, not interpolating
  or recentering a finished illustration. True integer-nearest preview
  scales are 128 pixels (runner target) and 256 pixels (2× target).
- Each unshifted alpha centroid is exactly x=15.5. The independent motion
  layer using ±1 native pixel X / ±2 Y reproduces the exact translated
  silhouette. The offset changes by at most 1 px per step, including wrap.
  A swimmer has no planted-foot requirement.
- Binary alpha, connected visible silhouette, at least a two-pixel
  transparent gutter even after drift, exact downsample round-trip, and
  eight distinct decoded frames retained at all preview sizes. Pulse
  wraps with 40 changed alpha positions rather than repeating a seam frame.
- [Pulse at 128px](pulse-128.gif) · [Pulse at 256px](pulse-256.gif)
  · [Drift at 128px](drift-128.gif) · [Drift at 256px](drift-256.gif)
  use 140 ms per frame. The optional calmer preview doubles each dwell:
  [128px](slow-drift-128.gif) · [256px](slow-drift-256.gif) ·
  [H.264](slow-drift.mp4). The video decodes as 134 frames. These are
  preview timings, not app settings or evidence of live T-029 integration.

```sh
python docs/sprite-candidates/jellyfish/render.py /tmp/jellyfish-review
```

Owner review of the bell silhouette and drift pace is next. After approval,
complete the ordered authored sheets including surface/turn/rest and a
swimmer-specific interaction, bind real T-029 movement, verify eSheep pack
validity, native Runner/Settings/Studio behavior, binary-only loading, and
the <5 MB stable incremental idle RSS gate. No installed mascot, full native
engine witness, or roster/release change in this draft.
