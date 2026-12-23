# Duck #63 — original mallard master, waddle and dabble

![Mallard waddle and dabble frames, enlarged four times](contact-sheet.png)

Original left-facing mallard drawn on a **64×64 integer design grid** with a transparent **128×128 native master**. Emerald head, wide amber bill, slim cream neck ring, chestnut breast, white-edged blue wing speculum, curled rump tips and two independently articulated webbed feet. The old #24 palette-template strip and all third-party sprites are untouched.

| Pose study | Native 128 px | 2× | Transparent 2×2 |
|---|---|---|---|
| Waddle: plant → near step → transfer → far step | [GIF](waddle-1x.gif) | [GIF](waddle-2x.gif) | [Sheet](waddle-sheet.png) |
| Dabble: rest → lean → bill down → rise | [GIF](dabble-1x.gif) | [GIF](dabble-2x.gif) | [Sheet](dabble-sheet.png) |

[Master PNG](master.png) · [Exact motion receipt](validation.json)

**Verified:** Both loops start at the identical master. Integer scaling, binary alpha and cell padding survive all poses; each silhouette remains connected; the grounded bottom stays at y=117 (zero-based). Waddle web-toe pixels change on every step and on wrap. In the dabble, the toe strip is unchanged, the tail rises with the torso, and the mean amber bill highlight lowers from 46.64 to 101.75 px. Four GIFs decode to the exact expected RGB and 140ms timing. Five offline tests pass, with negative controls for duplicated motion, toe slip, root drift, and detached pixels.

```sh
python -B docs/sprite-concepts/mallard-63/render.py /tmp/mallard-63-review
python -B docs/sprite-concepts/mallard-63/test_art.py
```

**Decision:** Review the master first, then the remaining [#73](https://github.com/smresponsibilities/diypets/issues/73) visual sheets, XML, native loading and RSS proof. The dabble is a pose study only. No water simulation, footsteps, note placement or mischief. The optional Goose and any opt-in interaction contract remain separate. This does not close #63 or touch the product roster, catalog, runtime, license or packaging.
