# Sea Otter #57 — original master and swimmer motion review

![The four swim poses and four back-float poses, enlarged four times](contact-sheet.png)

A left-facing sea otter with a blunt pale muzzle, round ear, broad hind feet and tapered tail. The fixed head keeps the eye and whisker line steady while the forepaw and hind flipper sweep and the tail bends from the pelvis. The belly-up idle rolls the light chest upward, closes the eye, lifts both paws, and breathes without a planted-foot baseline. No waterline, bubbles, outline effects, or sprite pixels borrowed from another mascot.

| Review material | Native 128 px | 2× |
|---|---|---|
| Swim: glide → power → tuck → reach | [GIF](swim-1x.gif) | [GIF](swim-2x.gif) |
| Back-float: rest → inhale → crest → exhale | [GIF](float-1x.gif) | [GIF](float-2x.gif) |

[Master](master.png) · [Swim 2×2](swim-sheet.png) · [Float 2×2](float-sheet.png) · [Exact local receipt](validation.json)

**Motion proof:** The art is independently drawn in `render.py`: a locked 64×64 integer grid exported to 128×128, fully transparent outside one connected silhouette. The face anchor patch matches byte-for-byte inside each cycle. Both the aft and forelimb regions move on each step, including wrap. Alpha centroid travel is **2.48 px** in swim and **1.21 px** in float. All exported GIF pixels match the lossless composites, four 140 ms frames at both scales. Equal timing is for comparing artwork; the final back-float idle should breathe slower. Five offline tests include four failing controls (duplicate pose, altered head, detached grid-aligned pixel, and open-eyed float).

```sh
python -B docs/sprite-concepts/sea-otter-57/render.py /tmp/diypets-otter-review
python -B docs/sprite-concepts/sea-otter-57/test_art.py
```

**Decision:** Approve or revise this master before completing the remaining [#73](https://github.com/smresponsibilities/diypets/issues/73) sheet sequence. Two prototype loops do not prove T-029 physics, turn/fall/recovery, XML parity, offline native loading, or the <5 MB RSS budget. No runtime, catalog, built-in roster, license, or packaging change; not a completed pack. #58 is not part of this change.
