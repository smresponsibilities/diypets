# Legacy GIF playback QA: issues #22–#46

Corpus: all 35 GIFs publicly present at `docs/sprite-references/` in `79a61362aed646f419fce92bd78e45ae8f000079`. The verifier rejects different/missing bytes using the expected Git blob identities. It compares fully decoded RGBA frames, not palette indices or file dimensions alone. A static contact sheet was inspected as a cross-check. This audit is not verification of the lost private archive, runtime animation IDs, or a release pack.

| Issue(s) | Actual decoded result | Next review step |
| --- | --- | --- |
| #22 Triceratops | Old sleep: 5 playback frames, 3 unique, identical seam; old walk: 10/8 unique. Transparent corners across all three GIFs. | Keep actual source-repair draft #104 separate; do not promote the old preview. |
| #23–#36 palette-only legacy | All fourteen walk files decode to 5 frames, 4 unique; first and last pixels identical at 140ms, giving a doubled rest at wrap. Contact sheet confirms the same front-facing character across much of the catalog. | Archive references, not fourteen independently authored species. See #106 for strip-level comparison. #33's original replacement is reviewed separately in #121. |
| #37 Green Dragon | Preview 14/7 unique, identical wrap. Walk 4/4, transparent, max adjacent 4,773 changed pixels vs 3,997 at wrap. | Clip is a useful motion reference, not verified XML/sleep/fall. |
| #38 Hummingbird | 8/8 poses; `walk.gif` opaque black corners, but preview transparent. | Separate candidate writer owns #38; these are archived observations only. |
| #39 Owl | 8/8; both previews have the exact same pose pixels but 140 ms walk vs 150 ms preview. | Preserve old reference; modern Owl draft #109 serves #62, not recovered old XML. |
| #40 Parasaurolophus | 8/8 poses; opaque black corners in walk but transparent preview. | Export from transparent source; do not treat offset/ground coordinates as established from opaque GIF. |
| #41 Raptor | 8/8, exact same decoded poses across both GIFs at 140 vs 200 ms. | Distinct from T-Rex #111; missing authored runtime transitions. |
| #42 Shark | Preview 16/8, same first and last. Four-frame walk trim is 4/4; 2,991 wrap changed pixels vs 2,966 max adjacent. | Inspect wrap in water; trim does not prove full source. |
| #43 Sparrow | 8/8, both same decoded poses, 140 vs 200 ms. 6,231 pixels change at wrap vs 5,783 max adjacent. | Review transfer of weight into next cycle. |
| #44 Swordfish | 8/8, same poses at 140 vs 180 ms. Wrap 2,392 vs adjacent 2,355. | Small difference alone is not proof of a visual glitch; inspect bill/fluke arc. |
| #45 Whale | 8/8, same pose pixels. Only eight GIF delay bytes differ (140 vs 180 ms). At wrap, the tail moves 2.456 px vs 17.372 px during the 6→7 kick. | [Native-size tail diagnostic](whale-45/README.md): transparent eight-pose swim sheet; keep the authored timing. Waterline and source/runtime still unverified. |
| #46 Fox and Slime | No public GIF or source in these tracked paths. | Keep archive-only candidate until exact private source is recovered or absence independently attested. |

GIF timings are literal decoded holds; repeats can be intentional pauses. Opaque technical backdrops and smaller timing edits cannot confer binary-only readiness, native desktop playback, or new source provenance.

## Reproduce offline

Python 3 and Pillow are required. With the commit-pinned asset corpus available as `docs/sprite-references`, run:

```sh
cd docs/sprite-candidates/archive-gif-qa
python -B -m unittest -v test_inspect_gifs
python -B inspect_gifs.py ../../sprite-references --expected expected-blobs.json
```

The four tests cover duplicate seam with different delays, opaque corners, larger wrap than adjacent frames, and corrupt GIF rejection. `report.json` contains exact per-GIF timings, uniqueness, alpha and seam counts. No raster assets, issue statuses, production roster, and no Axolotl work changed.
