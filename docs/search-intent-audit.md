# DIYPets search intent audit — 2026-12-05

Source playbooks: Peetal commit 05a3062, docs/seo-top3-ranking-playbook.md, docs/people-also-ask-compact-keywords.md, docs/seo-action-and-agentic-playbook.md, docs/youtube-playbook-gap-resolution.md. Edward Sturm's primary checklist: https://edwardsturm.com/articles/on-page-seo-checklist/. Google Search Essentials: https://developers.google.com/search/docs/essentials. Descriptive URL guidance: https://developers.google.com/search/docs/crawling-indexing/url-structure.

| Intent | Canonical path | Primary phrase |
| --- | --- | --- |
| Product discovery | /diypets/ | free desktop pets |
| Windows installation | /diypets/desktop-pets-for-windows/ | desktop pets for Windows |
| Agent setup | /diypets/claude-code-desktop-pet/ | Claude Code desktop pet |
| Custom art and exports | /diypets/make-your-own-desktop-pet/ | make your own desktop pet |

Each phrase is front-loaded in the title, H1 and first visible prose sentence, and reflected in a natural description. New paths use the full phrase, not arbitrary length. Preserve the existing brand root. All guides link directly to the relevant product tool or release; all are linked from the homepage and sitemap. OG/Twitter metadata uses existing project artwork, not fabricated screenshots. No search volume, position, indexing, or click-through claims. Competitor examples from public search: OpenPets (openpets.dev), DeskSprite (desksprite.com), Desktamer (desktamer.com/blog/make-your-own-desktop-pet/). These establish distinct competing page intents, not keyword volume. No repeated near-identical platform pages or unsupported competitor comparisons.

Remaining gates: browser interaction and responsive checks, deployed URL/canonical/image fetches, parent-domain discovery links and sitemap discovery, Search Console ownership and query export. Query mining pattern for 4+ words: ^([^ ]+ ){3,}[^ ]+$. Use actual query/page impressions, CTR and position to prioritize future pages. Do not use the Google Indexing API for these ordinary product pages. Do not promise ranking from exact-match headings or llms.txt.
