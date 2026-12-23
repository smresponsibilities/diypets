# Triceratops #22: one complete archived walk cycle

![Native-size contact sheet: original 10-frame sequence and alternate eight-frame cycle; repeated frames outlined](contact-sheet.png)

| Clip | Decoded frame order | Timing |
| --- | --- | --- |
| [Archived walk](../../sprite-references/22/preview_walk.gif) | A B C D E F G H A B, then jumps from B back to A | 140 ms per frame; 1,400 ms per repeat |
| [Review cycle](walk-single-cycle.gif) | A B C D E F G H, then continues H → A | Same 140 ms per frame; 1,120 ms per repeat |

The eight poses match the independent [archive preview](../../sprite-references/22/preview.gif), which loops A–H at 200 ms. At 140 ms, the extra A/B at the end creates a brief A–B–A–B hitch before the next stride. The alternate loop drops only that exact replay. It keeps the original hard purple contours, shading, transparent edges, and native 128×128 placement. No repositioning, interpolated pixels, quantization, or new colors. The stored GIF prefix through the last kept frame is bit-for-bit identical to the source. The contact sheet shows the original and alternate on alternating light and dark backgrounds, with the replay outlined.

This is a **review clip**, not a judgment that the original is malformed. The old image and authored sleep holds are unchanged. The preserved eight poses also retain their original foot-height differences; this is not new ground-lock, runtime motion, hardware or memory proof. The recovered native pack is separate in [#104](https://github.com/smresponsibilities/diypets/pull/104); the visual reference audit is [#126](https://github.com/smresponsibilities/diypets/pull/126).

## Reproduce locally

With Python 3 and Pillow 13.0.0, from this directory:

```sh
python -B rebuild.py
python -B -m unittest -v test_review
```

[Receipt](receipt.json) records the exact inputs and decoded frame identities. Six local tests cover the real GIF block boundary, decoded pixel and duration parity, the replay boundary, a nonmatching tail, invalid input, and a clean rebuild of the committed artifacts.

## Browser playback comparison

Serve the repository root locally, then open
`http://127.0.0.1:8000/docs/sprite-concepts/triceratops-22-archive-cycle/browser-review.html`
in Chrome:

```sh
python -m http.server 8000 --bind 127.0.0.1
```

The viewer starts paused, offers keyboard-operable frame stepping and play/pause, and switches between light and dark preview backgrounds. At the eleventh step, the archived clip returns to A while the single cycle advances to C. The browser decodes the two committed GIFs directly; there are no interpolated frames, CDN dependencies, or requests outside the local review server. The download links remain available without a browser GIF decoder.

Run the independent Chromium readback from this directory:

```sh
CHROME=/path/to/chromium node test_browser_review.mjs
```

Verified with official Chrome Headless Shell 159.0.8154.112 on Linux: both clips decoded natively at 128 px and 140 ms, keyboard steps 1–10 matched pixels and step 11 diverged as expected, play/pause worked, both backgrounds were available, and no horizontal overflow at 320 px. This is browser review, not a native DIYPets release gate.
