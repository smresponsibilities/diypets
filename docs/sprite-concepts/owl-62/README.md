# Owl #62 — master approval, not a pack

![Four perch blink poses and four silent hoot poses, enlarged four times](contact-sheet.png)

A left-facing tufted owl for low-motion coding companionship: asymmetrical facial disks, dark pupil with a crisp catchlight, spotted warm breast, folded wing, separate talons. The head, tucked wing, tail, and feet are drawn independently on a 64×64 integer design grid and exported at **128×128** by nearest-neighbor. Both loops derive from the exact same master. Original polygon/pixel source is in `render.py`; no pixels, animation poses or licenses were taken from the #39 Owl/#43 Sparrow legacy previews.

| Review material | Native 128 px | 2× |
|---|---|---|
| Perch blink: open → half-lid → closed → re-open | [GIF](blink-1x.gif) | [GIF](blink-2x.gif) |
| Silent hoot: rest → inhale → open call → release | [GIF](hoot-1x.gif) | [GIF](hoot-2x.gif) |

[Transparent master PNG](master.png) · [Blink 2×2 sheet](blink-sheet.png) · [Hoot 2×2 sheet](hoot-sheet.png) · [Validation receipt](validation.json)

**What was tested:** Binary alpha and clear corners; one connected silhouette; exact integer-grid round-trip; identical tail/feet patch and bottom opaque row **117** (zero-based) in every frame; all adjacent and wrap poses change; exported 1× and 2× GIFs decode to the exact expected rendered pixels, four distinct frames at **140 ms**, infinite loop. Four tests include three negative controls: cloned poses, an off-grid pixel, and a grid-aligned detached island.

```sh
python -B docs/sprite-concepts/owl-62/render.py /tmp/diypets-owl-review
python -B docs/sprite-concepts/owl-62/test_art.py
```

**Decision:** Approve or revise the master before final authoring. The repeating blink here is an inspection loop; an in-app blink should be occasional. Hoot is visual only and does not add audio, build/MCP subscriptions, or triggers. Pending per [Golden Reference #73](https://github.com/smresponsibilities/diypets/issues/73): core walk/hop, turn, fall/surface/sleep, final signature clip timing, eSheep parity, native loader and RSS proof, owner approval. No built-in roster, catalog, binary packaging, or runtime changes. Do not count this as shipping #62 or recovering #39.
