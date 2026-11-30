# CPU-only DIYPets2DPro dataset factory

Independent branch; does not launch GPU training. Add the `build-2d-dataset` label to the same-repository draft PR after CPU checks pass. The workflow bundles the checked-out revision, authenticates via existing Kaggle secrets and pushes a private CPU script kernel. No credentials are embedded. Freeze successful kernel output manually as a private dataset named `diypets-2d-cc0-dataset`.

Run locally: `python -m pip install -r requirements.txt`, then `python -m unittest -v test_factory` and `python pack_shards.py --offline --count 2 --shards 2 --output smoke`.

Production is fail-closed: external asset discovery is best effort but missing any tier or 2,000 complete procedural identities prevents a successful freeze. Publisher evidence and asset hashes are logged; generated assets are dedicated under CC0-1.0. Only exact CC0 upstream declarations are accepted; no CC-BY fallback. Curated 2D entries need an upstream page that links directly to the asset, action, optional grid dimensions and row, optional pinned SHA-256. Ambiguous grids/actions are skipped. Objaverse metadata is filtered before download; actual armature and weights are checked in an isolated bpy worker. KayKit/itch download interstitials may need reviewed direct links; no paid downloads.

Shards are ordinary uncompressed tar containers with individually compressed PNG members, allowing random byte-offset reads and standard WebDataset dotted keys. Schema: `frame_0.png`, `frames_0_to_7.png` (8 horizontal RGBA frames), `meta.json` (numeric action and explicit flags), optionally `part_mask_0.png`, `joints_0.json`, `torso_inpaint_0.png`. Class/order and normalized joint coordinates follow PR #16. Tier B has no auxiliary files, not fabricated zeros. Existing PR #16 trainer needs a separate reader/loss integration for underscore shard names, dotted member keys and per-example masks; no change to that PR here.

QA checks every phase, 4-connectivity, transparent borders, conservative hole geometry (semantic rest-mask checks for supervised examples), <=2 px idle/walk baseline range. Lower-body arch classification in unlabelled frames is heuristic. A successful offline smoke is not proof of live external asset acceptance or Kaggle runtime completion.

Curated ZIP discovery includes CC0 publisher-linked Kenney platformer/animated character assets and ScratchIO Animated Wild Animals. Archive members require an unambiguous action name and strip geometry or consecutive frame numbering. These sources are candidates, not confirmed accepted assets until a live build.
