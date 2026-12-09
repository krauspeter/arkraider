# 0003 – Polling strategy: category page as pre-filter, product page on change

- **Status:** accepted
- **Date:** 2026-12-09
- **Refs:** REQ-041, REQ-045, REQ-048, REQ-051, REQ-176

## Context

The requirements asked for a 2-minute interval **per item** (REQ-045) and a hard cap of
60 requests per hour **per shop** (REQ-176). One item at 2 minutes already needs 30 requests per
hour, so the cap allowed only two items – the watchlist should hold 5–20.

Pre-check of Alternate (2026-12-09):

- `robots.txt` allows product and category pages; `/rest/` and `*.json` are disallowed, so there
  is no public JSON API to use.
- **Category pages** list 24 products with price and availability in the HTML (no JSON-LD).
- **Product pages** carry a full schema.org `Product`/`Offer` in JSON-LD: price, availability,
  seller, condition, shipping cost, delivery time; the 13-digit EAN sits in `gtin8`.
- A plain HTTP client with an honest user agent gets HTTP 200 without a challenge. The site runs
  behind Cloudflare, so too many requests would likely get the home IP blocked.

## Options

1. **Category page as pre-filter, product page on change** – one request covers up to 24 items;
   the product page is fetched only when price or availability on the category page changed.
2. **Interval per priority, product pages only** – high = 2 min, medium = 10 min, low = 30 min;
   simple, but only one or two items can be "high".
3. **Raise the cap** to 300–600 requests per hour – simplest code, highest risk of being blocked.

## Decision

Option 1. Each watchlist entry names the category page it appears on. The scheduler polls each
category page every 2 minutes; the adapter parses all products on it with `selectolax`. If a
watched product's price or availability changed, the adapter fetches its product page and uses
the JSON-LD `Offer` as the authoritative data (seller, condition, shipping, EAN). The cap of
60 requests per hour per shop stays a hard limit in the rate limiter.

## Consequences

- With 2–3 category pages, normal operation needs about 30–45 requests per hour, leaving room for
  product-page fetches and, later, shorter intervals in launch windows (REQ-046).
- Two parsers per shop (category HTML and product JSON-LD), each with its own fixtures.
- A product that drops off its category page (e.g. sorting, pagination) is not seen until it
  reappears; the watchlist entry may fall back to polling its product page at a slow interval.
- The category-page parser depends on Alternate's HTML structure and is the part most likely to
  break – covered by the "pause + alert + save snapshot" rule (REQ-036, REQ-053).

## Addendum 2026-12-09 – pagination and sorting

Building the adapter showed that categories have more than one page: the RTX 5080 category lists
44 products, 24 per page. Polling every page would multiply the requests again.

Alternate offers `?s=price_asc` (cheapest first). A hit is by definition at or below the price
limit, so it is always among the cheapest products – the **first page sorted by price** is enough.
The adapter adds `s=price_asc` and drops any `page` parameter itself; the watchlist keeps the plain
category URL.

Remaining risk: the sort includes products that cannot be bought. If more than 24 unavailable
products were cheaper than an available hit, the hit would be on page 2. With real prices (cheapest
RTX 5080 on 2026-12-09: 1,879 €, MSRP 1,169 €) this is far away; if it ever matters, an entry can
list `product_ids` to be checked on their product pages.
