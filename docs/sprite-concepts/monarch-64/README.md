# Butterfly #64 — Monarch master, flutter and landing

![Monarch flutter and landing poses, enlarged nearest-neighbor 4× from the 32px source](contact-sheet.png)

Original left-facing Monarch on a true **32×32** grid: long angular orange forewing, softer scalloped hindwing, black vein branches, pale margin spots, segmented body and club antennae. Every pose comes from the same master: only the wing projection, controlled root height and landing legs vary. No source art was copied. The <code>128px</code> pipeline tile is a lossless 4× nearest-neighbor export of the small source, not extra authored resolution.

| Pose study | 32px | 64px | Host 128px | Host 2× | Transparent 2×2 host sheet |
|---|---|---|---|---|---|
| Flutter: open → lift → press down → recover | [GIF](flutter-32px.gif) | [GIF](flutter-64px.gif) | [GIF](flutter-128px.gif) | [GIF](flutter-256px.gif) | [PNG](flutter-sheet-128.png) |
| Landing: approach → brake → touch → wings fold | [GIF](land-32px.gif) | [GIF](land-64px.gif) | [GIF](land-128px.gif) | [GIF](land-256px.gif) | [PNG](land-sheet-128.png) |

[Transparent 32px master](master-32.png) · [128px host master](master-128.png) · [Exact validation](validation.json)

**Verified:** binary alpha, clear margins, one connected silhouette (diagonal antenna pixels allowed), master equality and integer upscaling; every flutter step, including wrap, changes **179–245 source pixels** in the wing box. The flutter eye anchor stays within **2 source pixels** vertically. The approach drops **5 source pixels**, then touchdown and folded-wings poses use the exact same feet on y=26 (zero-based). All eight decoded GIFs match expected RGB at 140 ms/frame. Five offline tests passed, including four deliberate failures.

```sh
python -B docs/sprite-concepts/monarch-64/render.py /tmp/monarch-64-review
python -B docs/sprite-concepts/monarch-64/test_art.py
```

**Decision:** Approve or revise the master before the remaining [#73](https://github.com/smresponsibilities/diypets/issues/73) sheet sequence and runtime work. The repeated landing GIF restarts for inspection; landing is a one-shot action, not a repeating runtime takeoff/landing loop. Preview timing is not certified natural-speed flutter. Bee and Bat are not included. No engine flight paths, window events, XML, offline loader/RSS claims, shipping, catalog or roster changes.
