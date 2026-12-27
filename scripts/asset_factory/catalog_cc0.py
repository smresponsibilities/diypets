#!/usr/bin/env python3
"""Scrape the pinned upstream license catalog and verify the pilot's CC0 rows."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from scrapling.fetchers import FetcherSession
from scrapling.spiders import Response, Spider

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = ROOT / "packs/pilot-3d/manifest.json"
LICENSE_URL = (
    "https://raw.githubusercontent.com/trebeljahr/quaternius-showcase/"
    "e47a86cdc6a7c57ea8c8e515602953da2e24c50e/LICENSES.md"
)


class QuaterniusLicenseSpider(Spider):
    name = "diypets-cc0-catalog"
    start_urls = [LICENSE_URL]
    allowed_domains = {"raw.githubusercontent.com"}
    robots_txt_obey = True
    concurrent_requests = 1
    concurrent_requests_per_domain = 1
    download_delay = 1.0
    autothrottle_enabled = True

    def __init__(self, pack_ids: list[str], **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.pack_ids = pack_ids

    def configure_sessions(self, manager: object) -> None:
        manager.add("default", FetcherSession(impersonate="chrome"))

    async def parse(self, response: Response):
        text = response.body.decode("utf-8")
        rows: list[dict[str, str]] = []
        for pack_id in self.pack_ids:
            pattern = re.compile(
                rf"\|\s*`{re.escape(pack_id)}`\s*\|[^|]+\|\s*CC0-1\.0\s*\|[^\n]*",
                re.IGNORECASE,
            )
            match = pattern.search(text)
            if not match:
                raise RuntimeError(f"Pinned license catalog has no CC0-1.0 row for {pack_id}")
            rows.append({"pack_id": pack_id, "license": "CC0-1.0", "proof": match.group(0).strip()})
        yield {"url": response.url, "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    pack_ids = sorted({asset["source_pack"] for asset in manifest["assets"]})
    result = QuaterniusLicenseSpider(pack_ids).start()
    if not result.completed or len(result.items) != 1:
        raise RuntimeError("Scrapling did not complete the pinned license-catalog request")

    scraped = result.items[0]
    if scraped["url"] != LICENSE_URL:
        raise RuntimeError(f"Unexpected license proof URL: {scraped['url']}")
    output = {
        "source_url": LICENSE_URL,
        "source_commit": manifest["source_commit"],
        "license": "CC0-1.0",
        "packs": scraped["rows"],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(f"Scrapling verified {len(scraped['rows'])} CC0-1.0 pack rows.")


if __name__ == "__main__":
    main()
