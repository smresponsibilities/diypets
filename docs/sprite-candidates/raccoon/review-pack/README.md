# Midnight Pocket · Raccoon eSheep review pack #47

Preserves the original 32 px mask, tail stripes, body palette and both original #108 art pixels (idle and snack offering). Adds separately drawn four-paw stepping, wide faster steps, two more snack actions, breathing rest and sit, front pivot, airborne, compression/recovery, and three offset wall-grip poses. Original first-party coordinate artwork with OpenAI assistance, no downloaded art or cursor/input behavior.

![All 44 frames pictured at exact integer scale](contact-sheet.png)

| Motion | Example | XML |
| --- | --- | --- |
| Walk / quicker wider gait | [walk](walk-128px.gif) / [fast walk](fast-walk-128px.gif) | 1 / 8 |
| Stationary snack, idle, sit, nap | [snack](snack-128px.gif) / [idle](idle-128px.gif) / [sit](sit-128px.gif) / [nap](nap-128px.gif) | 20 / 2 / 12 / 13 |
| Pivot and direction change | [turn](turn-128px.gif) | 7 |
| Drag pose, fall and contact/recovery | [fall](fall-128px.gif) / [land](land-128px.gif) | 4 / 5 / 9 / 10 |
| Explicit wall climb; not an automatic border action | [climb](climb-128px.gif) | 19 |

Technical evidence: 44 authored 128 px tiles, 11×4 self-contained atlas, exactly 12 unique XML IDs. Embedded PNG bytes equal the standalone tile atlas. Grounded contact at 112 px; fall poses clear the floor reference; three explicit wall grip renders share a nominal left-paw registration at x=16. The 30 GIFs generated at 32/64/128 px matched expected decoded order, pixels and holds; all clip poses differ. At 1× the walk wrap changes 28 pixels versus maximum internal 60, and the fast walk wrap 57 versus 70. Turn and landing are **one-shot transitions** in the actual engine; their looping preview GIFs are not claims of animation continuity at their wraps. Visually checked all contact-sheet rows.

Regenerate with Python 3 and Pillow, and use the ignored Rust test with a disposable output:
```sh
python -B docs/sprite-candidates/raccoon/build_pack.py --out /tmp/diypets-raccoon-review
DIYPETS_RACCOON_REVIEW_XML=/tmp/diypets-raccoon-review/deskpet.xml cargo test --locked --test raccoon_review_candidate -- --ignored
```

A local offline probe compiled the byte-verified DIYPets parser and state modules from base `79a61362aed646f419fce92bd78e45ae8f000079`. Passed authentic XML parse, ordered walk and fast walk, stationary snack with original pixels, border-driven turn/flip, idle/rest, explicit upward wall movement and exit to fall, soft and hard landing and return to gait. `rustfmt --check` passed for the test. This does not validate a real window’s wall coordinates, automatic climb, GUI, apps/Studio, actual idle RSS, owner master or Golden Reference #73 sign-off. The shipped roster and original draft art are unchanged.
