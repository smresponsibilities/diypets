# Pebble Scout · review-only eSheep pack

Original 32 px art drafted for #71 alongside the distinct #33 archive; AI-assisted coordinate drawing. The new stance and flipper shapes were drawn directly from that master, not copied from legacy art. The eSheep pack contains 32 nonempty native 128 px tiles with explicit `GroundY=112`; every authored contact pose is registered to it. The 128 px art is exact integer 4× scaling.

![All authored states](contact-sheet.png)

| State | Authored frames | Native XML IDs |
| --- | --- | --- |
| [Waddle](waddle-128px.gif) / [fast-step](fast-128px.gif) | Independent six-phase tracks | 1 / 8 |
| [Sit](sit-128px.gif) / [doze](doze-128px.gif) | Folded pelvis, eye closures and recovery heights | 2/12, 13 |
| [Turn](turn-128px.gif) | left → quarter → front → opposite quarter; player flips only afterward | 7 |
| [Airborne](fall-128px.gif) / [landing](land-128px.gif) | Four distinct flipper and foot clearances, four squash/recovery poses; dragging reuses airborne frames; soft and hard landing reuse contact art at different pacing | 4/5, 9/10 |

The GIFs are offline sprite previews, not captures of a moving native desktop window. They show authored XML holds; movement tempo in the real player also depends on its speed setting. All 21 generated GIFs (native art, 2× and 4×) were decoded and compared frame-by-frame to expected pixels and delays. The historical #33 files and five shipped built-ins remain unchanged.

## Reproduce

From the repository root with Python 3 and Pillow:
```sh
python -B docs/sprite-concepts/penguin-71/build_pack.py --out /tmp/diypets-penguin-review
DIYPETS_PENGUIN_REVIEW_XML=/tmp/diypets-penguin-review/deskpet.xml cargo test --locked --test penguin_review_candidate -- --ignored
```

Local engine verification compiled the production parser/state modules from base `79a61362aed646f419fce92bd78e45ae8f000079` into a small offline probe using the repo's pinned direct dependencies. This exercised a real XML parse and ordered waddle and fast step; left-border turn, direction flip and rightward departure; sit and doze; normal fall into a soft landing; hard-toss landing and return to gait. The ignored test reuses those assertions in a full repo checkout without changing ordinary builds. The cloud workspace lacked native display/GTK, so full launcher, tray, Settings, Creator, OS rendering and incremental RSS were **not** verified. No package/built-in roster entry, wall climb, approved final 16-frame gait, or Golden Reference #73 sign-off. The review XML embeds its own PNG and needs no sibling raster to parse; its custom installation flow and launch are still unverified.
