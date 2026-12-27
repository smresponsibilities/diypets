# CC0 asset discovery and provenance

The pilot in [`packs/pilot-3d/manifest.json`](../packs/pilot-3d/manifest.json) is intentionally small: ten binary glTF models from Quaternius, pinned to one upstream repository commit. The pinned `LICENSES.md` identifies each selected pack as CC0-1.0 and links to its Quaternius source page. The model URL, source page, exact license-proof URL, and SHA-256 are recorded per asset. `verify_and_fetch.py` refuses to download a model unless its source URL is commit-pinned, its license row is CC0-1.0, its GLB magic is present, and its digest matches.

## Re-run the catalog audit

Python 3.10+ and the pilot requirements are needed for the Scrapling crawler:

```sh
python -m pip install -r scripts/asset_factory/requirements-pilot.txt
python scripts/asset_factory/catalog_cc0.py --output target/asset-factory/catalog.json
```

This reads the pinned upstream license catalog through Scrapling's HTTP spider, obeys robots.txt, limits requests to one at a time, and records the exact matching CC0 rows. It does not follow arbitrary links or use browser-challenge bypasses. If the upstream site blocks or changes the catalog, stop and review it manually rather than treating a missing response as proof of a license.

## Optional Agent-Reach-assisted discovery

On a local machine with `uv` and a supported coding agent, install the official GitHub release (not the unrelated PyPI package):

```sh
uv tool install https://github.com/Panniantong/Agent-Reach/releases/latest/download/agent-reach.zip && agent-reach setup
```

Use its GitHub or web reading channels to find candidate public asset catalogs, then open the original creator or pack page yourself. Search results are leads, not license evidence. Add an asset only after confirming an explicit CC0-1.0 dedication for the specific pack and its redistribution terms; record the exact upstream URL, immutable revision when available, license-proof URL, model filename, and locally computed SHA-256. Do not infer a model's license from a repository-wide code license, an aggregator listing, a preview image, or another model in the same collection. Do not scrape around access controls or ingest AI-generated artwork, traced SVGs, or raw street photographs.

## Render and compile the pilot

The CI workflow installs Blender on Linux and runs it headlessly with Cycles explicitly set to CPU. It imports the verified GLBs, renders eight 256×256 transparent orthographic cel views with Freestyle outlines, and produces a lazy pack plus `montage.svg` under `target/asset-factory/`. The boot manifest contains metadata and per-object manifest paths only; sprite PNGs stay in object-local files so requesting one object does not require loading the entire pack. The gzip budget is 450 KiB for the boot catalog.

For local metadata checks, run `npm run lint:packs` and `npm run check:bundle-budget`. Do not install or run Blender locally as a requirement for this pipeline; the headless render is the CI acceptance path.
