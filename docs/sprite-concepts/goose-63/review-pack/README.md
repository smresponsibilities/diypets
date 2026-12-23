# Cloud Honk · review-only eSheep pack for #63

Distinct original Goose concept; the [Mallard](https://github.com/smresponsibilities/diypets/pull/114) remains separate. A new registered three-quarter/front pivot, alert pause, airborne shape and compressed landing are supplied in addition to the earlier waddle, silent bill motion and tucked rest. Hand-shaped pixel coordinates preserve the white plumage, orange beak and long neck. No external art, audio, notes, tracks, click behavior or mischief implementation.

![All authored states, pictured at exact 4×](contact-sheet.png)

| Artwork | Runtime mapping |
| --- | --- |
| [Waddle](waddle-128px.gif) | 1; mirrored after border pivot |
| [Silent bill gesture](honk-128px.gif) | 20; stationary visual only; not auto-triggered |
| [Alert/watch](watch-128px.gif) and [tucked rest](rest-128px.gif) | 2/12 and 13 |
| [Pivot](turn-128px.gif) | 7; 4 authored poses and one engine direction flip |
| [Airborne](fall-128px.gif) and [landing](land-128px.gif) | 4/5 and 9/10; shared landing drawings at distinct soft/hard timing |

Engine pack: 28 authentic 128 px tiles, 7×4 layout, 10 XML IDs, embedded atlas with exact standalone PNG bytes. Grounded and air support are separated with explicit `GroundY=116`. Every generated 32/64/128 px GIF (21 total) was decoded and matched to authored pixel/timing samples. Contact sheet visually inspected. This does not claim live desktop GIF playback.

With Python 3 and Pillow from the repo root:
```sh
python -B docs/sprite-concepts/goose-63/build_pack.py --out /tmp/diypets-goose-review
DIYPETS_GOOSE_REVIEW_XML=/tmp/diypets-goose-review/deskpet.xml cargo test --locked --test goose_review_candidate -- --ignored
```

The offline Rust probe compiled the byte-verified production parser and state machine from `79a61362aed646f419fce92bd78e45ae8f000079` with matching direct dependency versions. It parsed the generated XML and verified real ordered waddle, stationary silent gesture, border flip and opposite-direction step, idle/rest, soft fall and hard toss, then recovered to gait. The Rust test source also passes `rustfmt --check`. This is a review-only pack, not a shipped pet; no native GUI, interactive install, RSS, final #73 master approval or optional mischief behavior was tested.
