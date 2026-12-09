# Test fixtures

Saved shop pages for parser tests (REQ-054). Tests never make live requests.

## Alternate (`alternate/`)

Captured 2026-12-09 from alternate.de and **trimmed** before committing: only the markup
the parsers read is kept.

| File | Source | Kept |
|---|---|---|
| `listing-rtx5080.html` | category RTX 5080, page 1 (24 of 44, 14 in stock) | product boxes without images, bullet lists and ratings |
| `listing-ps5pro.html` | category PS5 Pro (3 products, none orderable) | same |
| `product-in-stock.html` | product page ASUS RTX 5060 Ti, in stock | Product JSON-LD without description, images and ratings |
| `product-out-of-stock.html` | product page PS5 Pro, out of stock | same |

## Adding a fixture from a snapshot

When a parser breaks, ArkRaider saves the page under `data/snapshots/<shop>/` (git-ignored).
To turn it into a fixture, trim it the same way – keep the product boxes or the JSON-LD,
drop images, descriptions, ratings, scripts and tracking – and add a row above. Do not commit
whole shop pages.
