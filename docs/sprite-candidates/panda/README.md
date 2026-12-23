# Standing Panda #53: original master and seated bamboo study

**Owner review only.** This is a new left-facing 32×32 biped with an ink
mask, dark sleeves, cream face, rounded ears and bamboo accent. It borrows no
pixels from legacy Bear (#26), shipped Polar Bear or the issue’s community
references. The checked-in source is integer-pixel polygon/ellipse code, not
an edited upstream mascot or a redesign that silently changes the roster.

![Six Panda prototype poses](contact-sheet.png)

Two points to review now: whether the dark patches and short feet read as a
standing Panda, and whether cradle → lift → nibble → lower reads as one seated
action with the paw holding the stem. The wave is a single arm-up design pose;
it is not presented as an authored wave loop.

| Visual proof | Local result |
|---|---|
| 32px art and true nearest-neighbor 128px / 256px | Exact round-trip back to original RGBA; connected foreground silhouette, binary alpha, clear corners |
| Paw baseline | Ground row 28 on all six poses; standing vs wave support-foot crop byte-identical; seated support-foot crop unchanged on all four steps |
| Distinct seated phases at both scales | Four distinct decoded 140 ms frames and intact wrap on each GIF; alpha changes 19 / 36 / 43 / 10 pixels including return to cradle |
| Actual video | 256×256 H.264 review loop, 126 frames, successfully decoded |

```sh
python docs/sprite-candidates/panda/render.py /tmp/panda-study
```

Reproduction CI checks the above pixel/gif invariants plus exact original master
SVG and semantic receipt. The current preview clips do not count as the full
four-sheet Golden Reference workflow. If approved, author a full bipedal
walk/turn, multi-frame wave, fall/contact/rest plus tests through real
eSheep, Runner, Settings, Studio and the incremental idle RSS gate. No
bare XML skeleton or catalog entry is shipped.
