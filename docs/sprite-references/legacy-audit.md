# What can be recovered from the legacy sprite references?

At [`79a61362a`](https://github.com/smresponsibilities/diypets/tree/79a61362aed646f419fce92bd78e45ae8f000079), the fourteen strips under [#23](https://github.com/smresponsibilities/diypets/issues/23) through [#36](https://github.com/smresponsibilities/diypets/issues/36) are **one pose sequence in fourteen palettes**. Each has four genuinely different 32×32 frames, fully transparent corners and a constant lowest opaque row (y=28, zero-based). Those checks alone cannot establish that a texture is a cat, shark, or penguin.

![Fourteen strips, two-times nearest-neighbor; rows labeled with issue numbers](legacy-v0-comparison.png)

The audit compares the full alpha plane, then replaces each visible color with its first-seen index and compares the **whole** 128×32 layout. It ignores unused RGB under fully transparent pixels. All fourteen strips share alpha SHA-256 `8de0e14f942282f660823e9fc67537e97ad6e3844fbc9e9b8e8a77a22ed3b342` and normalized layout SHA-256 `c6fe3bea0a781b57f07b8d34b5c1c9c96e9cdefd22d2cd8f45319796aece304a`. Every walk GIF decodes to five 140 ms frames; the first and last are identical, doubling that pose’s dwell when looped. This is evidence about these files, not about untracked originals.

| Issues | Available here | Use / missing decision |
|---|---|---|
| #23–36 | Source strips, checkerboard previews and walk GIFs | Keep as template references. Pick an original, recognizable species-specific master before producing the four sheets. [Penguin #33](https://github.com/smresponsibilities/diypets/issues/33) and [new mascot #71](https://github.com/smresponsibilities/diypets/issues/71) are one family, not two deliverables. The yellow reference does not establish a waddle or species identity. |
| #37–45 | Nine contact sheets and nine decoded walk loops, not nine loadable packs. The #37 and #42 walk GIFs have 4 frames; the other seven have 8. Neither raw strip nor XML exists in those issue-reference directories. | Recover a matching transparent strip, source XML, archive checksum and per-pack attribution before testing embedded-frame parity, sleep/climb/fall, or selecting a master. The 5120×512 Owl/Sparrow contact sheets contain a rendered background and are not substitutes for source atlases. |
| [#46](https://github.com/smresponsibilities/diypets/issues/46) | No checked-in reference folder for the empty fox/slime legacy report. | Leave unresolved unless a verifiable source turns up. Do **not** substitute [`assets/fox/`](../../assets/fox/README.md): its README credits Michelle Tran’s *Fox Mate*, and `catalog.json` labels it `esheep`, not `made_by_sm`. Missing public bytes do not prove all copies were lost. |

[Archive issue #70](https://github.com/smresponsibilities/diypets/issues/70) describes prior original-vs-reference triage; [#73](https://github.com/smresponsibilities/diypets/issues/73) is the approval workflow. An issue’s “Deskpet original art” claim is not a new license decision; no community/eSheep source was relabeled. This audit changes no built-in pack, catalog, license, or release. No legacy XML loader or idle-memory result is claimed.

Reproduce from the repo root (Python + Pillow):

```sh
python scripts/test_legacy_sprite_references.py
python scripts/audit_legacy_sprite_references.py --contact-sheet comparison.png
```

The comparison is observational: a changed future sprite should appear in a new group, not break a test for being improved. The two control tests distinguish a palette swap from movement of a feature within an unchanged silhouette. The separate `python scripts/validate_sprites.py` gate remains the shipped five-pack check.
