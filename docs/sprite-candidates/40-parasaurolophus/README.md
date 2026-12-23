# Parasaurolophus #40: restore the archived walk's intended transparency

![Eight decoded original poses at exact 2×](contact-sheet.png)

![128px repaired animation](transparent-walk-128px.gif) ![256px nearest-neighbor review](transparent-walk-256px.gif)

Issue #40 identifies the archived Parasaurolophus as first-party “Made by SM” art. No new character lines, third-party art or downloaded replacement images were used. The source is the tracked GitHub archive at `79a61362aed646f419fce92bd78e45ae8f000079`; the authoring XML/atlas is still missing from this tracked copy.

The two public original GIFs are exactly 34,180 bytes each and differ in only 16 bytes: eight frame delay lows and eight Graphic Control Extension transparency indices. The old 140 ms walk sets index 0 transparent in every frame. That punches holes in dark body pixels while making the actual black canvas opaque. The 200 ms preview retains the correct per-frame transparency indices. The native repair copies exactly those **eight one-byte indices** into the old walk, preserving 140 ms timing and the full compressed image/color table bytes. No matte guessing, RGB re-encoding or global color key.

`archive-walk-source.png` is a decoded 8-frame strip, not a claim of original authoring source. `contact-sheet.png` is a dark checkerboard visual review. Verify:

```sh
cd docs/sprite-candidates/40-parasaurolophus
python -B recover_preview.py ../../sprite-references/40 --verify
```

Both GIFs decode to exact intended visible RGBA at all eight positions in original order. The native loop seam changes 4,751 visible pixels, under the observed maximum internal transition of 4,881; all adjacent frames differ. All four corners transparent per frame. Local visual review read the crest, dark markings, tail and leg cycles against checkerboard. These are pixel facts; the GIF files do not prove native rendering, perfectly fixed feet, full authored 4-sheet animation, versioned pack/IDs, rights of absent files, or <5MB idle RSS. The old files and production roster remain unchanged.
