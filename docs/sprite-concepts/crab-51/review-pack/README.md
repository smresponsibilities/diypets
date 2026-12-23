# Copper Pot · eSheep review candidate

Original issue #51 coordinate art. No copied Ferris or third-party pixels. Side-step and asymmetrical claw carry through independently drawn alert, quarter-turn/front, airborne and landing shapes. 112 px contact row; 24 native 128px frames, 9 XML IDs and embedded RGBA atlas.

![All authored states](contact-sheet.png)

[Side step](side-step-128px.gif) · [rest](rest-128px.gif) · [watch](watch-128px.gif) · [turn](turn-128px.gif) · [fall](fall-128px.gif) · [land](land-128px.gif).

Actual build verification: 18 decoded GIFs at 32/64/128 px showed exact authored timing, order and pixels; none repeats a pose within its clip. Verified binary alpha, clean margins, grounded contacts fixed at 112 px, and all airborne poses above that line. Embedded atlas matches exact RGBA PNG bytes, and frame and transition targets are in bounds. The GIFs illustrate authored motions, not live desktop playback. Soft and hard landing use the same drawn transition at different timing; the core engine applies the physical movement and final turn flip.

From repository root (Python 3 and Pillow):
```sh
python -B docs/sprite-concepts/crab-51/build_pack.py --out /tmp/diypets-crab-review
DIYPETS_CRAB_REVIEW_XML=/tmp/diypets-crab-review/deskpet.xml cargo test --locked --test crab_review_candidate -- --ignored
```

**Production Rust parser/state verified locally.** After restoring the compiler, the offline probe compiled byte-for-byte `deskpet_xml.rs` and `deskpet_state.rs` from `79a61362aed646f419fce92bd78e45ae8f000079` with matching direct dependency versions. It proved exact six-pose lead-foot order, border turn and direction flip, alert idle/rest, soft-fall and hard-toss landing and both returns to gait. The test source passes `rustfmt --check`. The checked-in ignored Cargo test carries the exact assertions. No full native GUI, native RSS, approved Golden Reference #73 sheets or shipment. The candidate is contained under documentation and does not change a shipping roster, manifest, or app behavior.
