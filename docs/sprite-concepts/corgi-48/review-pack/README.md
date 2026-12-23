# Toffee Socks · Corgi review pack (#48)

The earlier original Corgi keeps its short legs, stocky profile, warm saddle and clipped rump. This review pack uses the recorded trot and lowered loaf plus hand-drawn attentive, quarter-turn, airborne and touchdown shapes. Retargeted two orphan cream pixels found in each of the two deepest loaf frames onto the rump in this derived pack only. All 24 exported silhouettes now remain connected (eight-neighbor alpha). The older draft source/review art, separate Shiba and shipped Dog remain untouched.

![All 24 authored poses](contact-sheet.png)

[Trot](trot-128px.gif) · [loaf](loaf-128px.gif) · [alert](alert-128px.gif) · [turn](turn-128px.gif) · [fall](fall-128px.gif) · [land](land-128px.gif).

24 native 128 px RGBA tiles, nine eSheep IDs, 112 px floor contact with clean air poses and byte-identical embedded/standalone PNG. 18 generated GIFs were decoded and compared locally at 32/64/128 px; the packaged review folder contains the native previews. Turn and landing are one-shot state transitions, not continuously looping gestures. The contact sheet was compared visually against the recorded Corgi identity.

From the root, using Python 3 plus Pillow:
```sh
python -B docs/sprite-concepts/corgi-48/build_pack.py --out /tmp/diypets-corgi-review
DIYPETS_CORGI_REVIEW_XML=/tmp/diypets-corgi-review/deskpet.xml cargo test --locked --test corgi_review_candidate -- --ignored
```

Local real Rust engine proof ran with byte-verified DIYPets parser/state modules at `79a61362aed646f419fce92bd78e45ae8f000079`, matching direct dependency versions and an offline locked mini-probe. It exercised ordered trot, border turn with direction flip, alert/loaf, both soft and hard landing states and return to gait; `rustfmt --check` passed. This is a review pack without a shipping roster/catalog change. Shiba remains art-only here; no native GUI, binary-only release, indoor placement, owner art approval, or RSS certification. No third-party art.
