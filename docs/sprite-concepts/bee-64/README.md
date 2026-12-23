# Pollen Parcel · bee anatomy for #64

![Four hover poses above four grooming poses](contact-sheet.png)

A 32-pixel, left-facing bumblebee carrying one orange pollen basket. The cream rump
is clipped rather than pointed. Hover keeps the eye and basket level as the
leading wing rolls from upright to swept back. In the second loop the foreleg
brushes the face while the loaded hind leg folds inward. The body does not slide.

| Native master | Hover | Pollen comb |
| --- | --- | --- |
| ![Master at integer 4×](master-128.png) | ![Hover at integer 4×](hover-128px.gif) | ![Pollen comb at integer 4×](comb-128px.gif) |

**Status:** review-only master and two motion studies, not a built-in pack.
This is the bee variant of [#64](https://github.com/smresponsibilities/diypets/issues/64);
the [Monarch](https://github.com/smresponsibilities/diypets/pull/116) is a separate anatomy,
not a palette template. No bat or completed pack is claimed.

**Source and reproduction:** original coordinate artwork encoded in `render.py`,
authored with OpenAI assistance for this contribution under the repository MIT
license; no outside art, fonts, downloads, or legacy sprite samples. PNG masters
and strips are RGBA, scaled with nearest-neighbor only. GIFs use an opaque
checkerboard for review, loop at 140 ms, and are supplied at 32 and 128 px.
From this directory with Python 3 and Pillow installed:

    python render.py
    python -B -m unittest -v test_art.py

The tests decode the committed GIFs, check their playback order and timing, lock
the eye and body, distinguish wing-only hover from grooming, and compare every
generated image against the checked-in result. These are art checks, not native
runner or RAM tests. Approval of the master precedes four-sheet production, XML
and animation IDs, packaged launcher/gallery/Studio acceptance, and measurement
of incremental idle RSS at 128 px under the #73 process.
