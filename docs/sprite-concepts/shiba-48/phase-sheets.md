# Shiba #48: five original 2×2 motion sheets

The original Corgi and Shiba concept art is unchanged. These 20 review poses retain the pointed Shiba cheek and curled tail while supplying new geometry for faster steps, quarter/front look, settling, a tail-only signal, and a springy landing. Code-authored from the existing original master, with no imported pixels from shipped Dog or third-party artwork.

![All 20 authored poses in sheet order](phase-sheets/contact-sheet.png)

| Sheet | 1× / 4× transparent 2×2 and animated samples | Playback |
| --- | --- | --- |
| Fast trot | [1× PNG](phase-sheets/01-fast-trot-1x-2by2.png) · [4× PNG](phase-sheets/01-fast-trot-4x-2by2.png) · [animated 2× GIF](phase-sheets/01-fast-trot-64px.gif) · [animated 4× GIF](phase-sheets/01-fast-trot-128px.gif) | Four 140 ms frames, continuous cycle; 1× seam changes 98 pixels compared with 95 max internal after smoothing. |
| Look back | [1× PNG](phase-sheets/02-look-back-1x-2by2.png) · [4× PNG](phase-sheets/02-look-back-4x-2by2.png) · [animated 2× GIF](phase-sheets/02-look-back-64px.gif) · [animated 4× GIF](phase-sheets/02-look-back-128px.gif) | Four unique poses; ping-pong review order 1–2–3–4–3–2, holds 220/180/180/220/180/180 ms. |
| Curl into rest | [1× PNG](phase-sheets/03-curl-settle-1x-2by2.png) · [4× PNG](phase-sheets/03-curl-settle-4x-2by2.png) · [animated 2× GIF](phase-sheets/03-curl-settle-64px.gif) · [animated 4× GIF](phase-sheets/03-curl-settle-128px.gif) | Ping-pong poses, holds 180/180/180/420/180/180 ms. Longer pause at full curl. |
| Tail signal | [1× PNG](phase-sheets/04-tail-signal-1x-2by2.png) · [4× PNG](phase-sheets/04-tail-signal-4x-2by2.png) · [animated 2× GIF](phase-sheets/04-tail-signal-64px.gif) · [animated 4× GIF](phase-sheets/04-tail-signal-128px.gif) | Four 140 ms frames, continuous loop; seam 38 versus 42 max internal and forward body pixels locked. |
| Soft landing | [1× PNG](phase-sheets/05-soft-landing-1x-2by2.png) · [4× PNG](phase-sheets/05-soft-landing-4x-2by2.png) · [animated 2× GIF](phase-sheets/05-soft-landing-64px.gif) · [animated 4× GIF](phase-sheets/05-soft-landing-128px.gif) | Ping-pong review, holds 140/140/140/280/140/140 ms. Not a proposed repeating engine landing. |

The transparent authoring cells read top-left, top-right, bottom-left, bottom-right. They contain no labels, shadows or moving anchors; the labelled table is separate. Native feet remain on row 28 (inclusive), transparent tile margins checked, alpha binary, complete shapes eight-connected. The intermediate reversed frames in staged GIFs let reviewers repeatedly judge easing without falsely presenting a jump from a final rest or landing back into its start as runtime behavior.

From the Shiba directory, with Python 3 and Pillow:
```sh
python -B author_sheets.py --out phase-sheets
python -B author_sheets.py --out phase-sheets --verify
```

`--verify` renders into a clean temporary directory and rejects missing or extra media, wrong format/geometry, and mismatched decoded RGBA pixels, frame ordering, holds and loop mode. It also checks alpha/margins, registration, connected geometry, duplicate cells, and continuous-cycle seams. This deliberately compares decoded semantics instead of requiring identical encoder bytes across Pillow versions. 26 outputs: ten transparent sheets, fifteen actual GIFs at 32/64/128 px and one contact sheet. Review-only; no Shiba XML pack, desktop physics, shipped roster changes or GUI/RSS claims.

Independent playback review: FFmpeg played each 128 px GIF for 3.4 s (170 actual 50 fps samples), repeating at least two cycles in the correct order and at every authored hold. Rechecked the decoded playback frames visually. The look-back now rotates the head before swapping the body silhouette (first transition 336 → 161 changed native pixels; maximum internal 336 → 298). Curl compression now lowers in sequence rather than bouncing before the tuck (maximum internal 305 → 263). The fast-trot and tail-signal binaries were not changed by this polish pass.
