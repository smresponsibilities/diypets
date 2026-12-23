# Cockatiel #61 — original master and three motion studies

![Four poses each for perch, wing-assisted hop and beak chatter, at 4×](contact-sheet.png)

Original left-facing cockatiel on a **64×64 pixel design grid**. The **128×128 transparent master** has a backwards-swept yellow crest, mandarin cheek, slate hooked bill, grey body, white shoulder bar and long tapering tail. The three clips begin from the same pose. This records one species, the Cockatiel, not an African Grey variant. No legacy Owl, Hummingbird, Sparrow or generic bird sprite pixels were used.

| Pose study (not runtime behavior) | Native GIF | 2× GIF | Transparent 2×2 sheet |
|---|---|---|---|
| Perch: rest, slow blink, crest lift, settle | [1×](perch-1x.gif) | [2×](perch-2x.gif) | [PNG](perch-sheet.png) |
| Hop: rest, load, wing push, land | [1×](hop-1x.gif) | [2×](hop-2x.gif) | [PNG](hop-sheet.png) |
| Silent chatter: closed, open, wide, close | [1×](talk-1x.gif) | [2×](talk-2x.gif) | [PNG](talk-sheet.png) |

[Master PNG](master.png) · [Exact local motion receipt](validation.json)

**Verified:** Transparent corners and binary alpha; a single connected silhouette, no off-grid resizing; perch and chatter feet are unchanged and land at y=117 (zero-based). The hop lifts the entire silhouette by **8 px** above the contact line and widens the spread silhouette from 100 to 108 px; feet tuck and both wings unfold, rather than translating a frozen sprite. The chatter beak region changes at every phase and on wrap. All six GIFs decode with exact expected pixels and 140 ms per frame. Five review tests pass, including negative controls for clone frames, fake hop, drifting feet and detached art.

```sh
python -B docs/sprite-concepts/cockatiel-61/render.py /tmp/cockatiel-61-review
python -B docs/sprite-concepts/cockatiel-61/test_art.py
```

**Decision:** Approve or revise the master before the remaining [#73](https://github.com/smresponsibilities/diypets/issues/73) sequence. These short repeats are inspection-only. No actual speech, audio, event subscriptions, window flight, engine hopping, complete behavior sheets, XML, binary loading, or RSS measurement. This does not ship #61 or change built-in roster, catalog, packaging or attribution.
