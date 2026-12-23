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

The ignored acceptance test is ready for the production parser/player. **Its Rust execution on this revision is pending**; the cloud restarted and its Rust compiler download was still unavailable during generation. No full native GUI, native RSS, approved Golden Reference #73 sheets or shipment. The candidate is contained under documentation and does not change a shipping roster, manifest, or app behavior.
