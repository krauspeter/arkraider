# ArkRaider – Roadmap

> Derived from [`REQUIREMENTS.md`](REQUIREMENTS.md) (REQ-001 – REQ-203).
> Planning basis: 3–6 h per week (REQ-005), MVP core by end of December 2026, MVP complete by mid-January 2027 (REQ-006).
> Last updated: 2026-12-09 (see [Changelog](#changelog))

## Overview

| Milestone | Version | Theme | Target | Effort |
|---|---|---|---|---|
| **M0** | `v0.0.x` | Foundation – repo, tooling, CI | ✅ 2026-12-09 | ~8 h |
| **M1a** | `v0.1.0` | **MVP core** – Alternate, Telegram alerts, history, backup, running 24/7 | 2026-12-31 | ~14 h |
| **M1b** | `v0.1.x` | **MVP complete** – ops alerts via Home Assistant, quiet hours, templates, metrics | 2027-01-18 | ~10 h |
| **M2** | `v0.2.0` | Reliable, interactive & more data – feedback, Geizhals, smarter scheduling | 2027-02-28 | ~25 h |
| **M3** | `v0.3.0` | More shops – manufacturer shops, queue detection | 2027-03-28 | ~15 h |
| **M4** | `v0.4.0` | Dashboard – web UI, charts, demo mode | 2027-05-09 | ~25 h |
| **M5** | `v0.5.0` | Embedded signal – Arduino LED/buzzer via MQTT | 2027-05-30 | ~10 h |
| **M6** | `v1.0.0` | Insights – drop prediction & LLM chat over history | 2027-07-25 | ~35 h |
| – | – | Backlog – deferred ideas | – | – |

Why this order: the MVP core starts **collecting history before the end of December**, protected by a nightly backup and an uptime check. Geizhals follows directly in M2 because one shop with 5–20 items produces few restock events; by the time M6 begins there are ~6 months of real price and restock data to train and backtest on (REQ-115, REQ-029).

```mermaid
gantt
    title ArkRaider roadmap
    dateFormat  YYYY-MM-DD
    axisFormat  %b %y
    section Core
    M0 Foundation              :m0, 2026-11-25, 2026-12-14
    M1a MVP core (v0.1.0)      :crit, m1a, 2026-12-15, 2026-12-31
    M1b MVP complete           :m1b, 2027-01-01, 2027-01-18
    M2 Reliable & more data    :m2, 2027-01-19, 2027-02-28
    M3 More shops              :m3, 2027-03-01, 2027-03-28
    section Product
    M4 Dashboard               :m4, 2027-03-29, 2027-05-09
    M5 Embedded signal         :m5, 2027-05-10, 2027-05-30
    section AI
    Data collection (passive)  :data, 2027-01-01, 2027-07-25
    M6 Insights (v1.0.0)       :m6, 2027-05-31, 2027-07-25
```

### How this maps to GitHub (REQ-188 – REQ-190)

- **Milestone** = one row in the table above (`M1a – MVP core (v0.1.0)`).
- **Epic** = issue labelled `epic`, title `[E06] Shop adapter: Alternate`, with a task list linking its stories. Epic IDs are stable; an epic that moves keeps its ID.
- **Story** = issue labelled `story` + area label (`area:adapter`, `area:notify`, …), body ends with `Refs: REQ-xxx`.
- Every PR references its story (`Closes #42`), uses Conventional Commits (REQ-192), and release-please cuts the version when a milestone closes (REQ-193, REQ-194).
- GitHub Projects board with a *Roadmap* view grouped by milestone (REQ-189).

### Dependencies on the heimserver repo (REQ-203)

Shared infrastructure is built once in `heimserver`, not here. ArkRaider only provides endpoints, a backup target and a Home Assistant package.

| Needed by | heimserver provides | Status (2026-12-09) |
|---|---|---|
| M1a (E10) | Docker host on the mini PC, backup target for the nightly SQLite dump | Server running; backup scripts planned, not built |
| M1b (E09) | Mosquitto user `arkraider` + ACL, Home Assistant with the ArkRaider package | Mosquitto + HA running |
| M2 (E13) | Tailscale, weekly external backup, Grafana + Loki | Tailscale planned (phase 1); Grafana in phase 3 |

---

## M0 – Foundation · `v0.0.x` · target 2026-12-14 · **done 2026-12-09** (except the Project board)

**Goal:** an empty but professional repo – every later PR runs through linting, typing, tests and secret scanning.
**Done when:** CI is green on `main`, `uv run arkraider --version` works, README explains the project.

### E01 – Repository & tooling
- [x] Create public repo `arkraider`, MIT license, branch protection on `main` — REQ-009, REQ-172, REQ-179, REQ-180
- [x] uv project, Python 3.13, `src/arkraider` layout, Typer entry point — REQ-131, REQ-139 – REQ-141
- [x] ruff (lint + format), mypy strict, pytest + coverage config — REQ-151, REQ-165, REQ-167
- [x] pre-commit with ruff, mypy, gitleaks — REQ-170, REQ-178
- [x] Monorepo skeleton: `src/`, `tests/`, `docs/`, `docs/adr/`, `deploy/`, `infra/ha/`, `notebooks/`, `firmware/` — REQ-185

### E02 – CI & release automation
- [x] GitHub Actions: lint, typecheck, tests, coverage upload, Docker build (no push yet) — REQ-168, REQ-169
- [x] Codecov + CI badges in README — REQ-174
- [x] Dependabot (pip/uv, GitHub Actions, Docker) — REQ-171
- [x] release-please with Conventional Commits, SemVer — REQ-192 – REQ-194

### E03 – Documentation skeleton
- [x] README: problem & motivation, non-goals, disclaimer & fair-use rules, quickstart placeholder — REQ-008, REQ-099, REQ-181, REQ-186
- [x] Mermaid architecture diagram (hexagonal: core, adapters, notifiers, storage; heimserver as neighbour) — REQ-148, REQ-187, REQ-203
- [x] `SECURITY.md`, `CONTRIBUTING.md` — REQ-184, REQ-199
- [x] ADR-0001 modular monolith, ADR-0002 notify-only / no auto-checkout — REQ-008, REQ-142, REQ-195
- [x] ADR-0003 polling strategy: category page as pre-filter, product page on change, 60 req/h cap — REQ-045, REQ-176
- [x] ADR-0004 shared infrastructure in heimserver; system alerts via MQTT → Home Assistant — REQ-087, REQ-203
- [x] Add `docs/REQUIREMENTS.md` and this `ROADMAP.md`; create GitHub milestones — REQ-189
- [ ] Set up GitHub Project board with *Roadmap* view (needs the `project` scope for `gh`) — REQ-189

---

## M1a – MVP core · `v0.1.0` · target 2026-12-31

**Goal:** ArkRaider watches the RTX 5090 / 5080 and console category pages at Alternate, sends a Telegram alert on a hit and records history – 24/7 on the home server, backed up every night.
**Done when:** a real restock or price change has triggered a correct alert, history has been recording for ≥ 3 days without manual intervention, and a restore from the nightly backup has been tested once.

### Pre-check (done 2026-12-09)
- [x] Alternate `robots.txt`: product and category pages allowed; `/rest/` and `*.json` disallowed — REQ-048
- [x] Product page: full schema.org `Product`/`Offer` JSON-LD (price, availability, seller, condition, shipping cost, delivery time; EAN in `gtin8`) — REQ-051
- [x] Category page: 24 products per page with price + availability in HTML, no JSON-LD — REQ-045
- [x] Plain HTTP client with an honest user agent gets HTTP 200, no challenge; site runs behind Cloudflare — REQ-177
- [x] Alternate's terms of service: AGB (sections 1–21) cover purchases only, no clause on automated access; note in the adapter docstring — REQ-175

### E04 – Domain core
- [x] Pydantic models: `Product` (EAN, variants), `Offer` (incl. currency), `WatchEntry`, `Event` — REQ-016, REQ-017, REQ-073, REQ-147
- [x] Injectable clock for all time-dependent logic — REQ-202
- [x] Hit rule engine: in stock and ≤ max price incl. shipping, per-item tolerance (default 0 %) — REQ-067 – REQ-069
- [x] State-change detection: back in stock, pre-order flag — REQ-021, REQ-070
- [x] Duplicate suppression: state change + configurable cooldown (30 min) — REQ-075, REQ-076
- [x] New-only and shop-sold-only filters — REQ-019, REQ-022

### E05 – Watchlist & configuration
- [x] YAML watchlist: name, MSRP, max price, shops, category page per shop, priority (low/med/high), active window, launch date, expiry — REQ-026, REQ-055, REQ-056, REQ-058, REQ-061
- [x] Initial watchlist: RTX 5090, RTX 5080, consoles — REQ-015
- [x] Strict schema validation with clear error messages (Pydantic Settings) — REQ-065, REQ-146
- [x] `watchlist.example.yaml` committed, real watchlist git-ignored; `.env` for secrets — REQ-062, REQ-063

### E06 – Adapter framework & Alternate adapter
- [x] `ShopAdapter` interface + in-code registry — REQ-033, REQ-034, REQ-145
- [x] Shared HTTP layer: `httpx` async client, honest user agent, `robots.txt` check — REQ-042, REQ-047, REQ-048
- [x] Per-domain rate limiter with hard cap (60 req/h) + exponential backoff — REQ-048, REQ-049, REQ-176
- [x] Alternate category-page parser (`selectolax`): product ID, price, availability for all items on the page — REQ-041, REQ-043, REQ-045
- [x] Product-page fetch only on change; JSON-LD `Offer` extractor as default strategy — REQ-045, REQ-051
- [x] Bot protection / Cloudflare challenge detected → pause adapter + ops alert, resume slower — REQ-177
- [x] Parser broken → pause + ops alert; save HTML snapshot as new fixture — REQ-036, REQ-053
- [x] Fixture-based parser tests (category + product page); ToS note in adapter docstring — REQ-054, REQ-175

### E07 – Scheduler
- [x] asyncio scheduling loop, default interval 2 min per category page — REQ-045, REQ-143
- [x] In-process event bus (monitor → storage → notifiers) — REQ-144
- [x] Retry with backoff; ops alert after N consecutive failures — REQ-049
- [x] Monitor: category page as pre-filter, product page only for possible hits; pause/slowdown per shop — REQ-036, REQ-177

### E08 – Storage & history
- [x] SQLAlchemy 2.0 + SQLite, Alembic migrations — REQ-103, REQ-104, REQ-109
- [x] Append-only event table: price snapshots, availability changes, alerts, purchases — REQ-105, REQ-114
- [x] Write on change + hourly heartbeat snapshot; unlimited retention; UTC timestamps — REQ-106, REQ-107, REQ-112
- [x] Restart restores the last state and recent alerts from history - a deploy repeats no alert

### E09a – Telegram alerts
- [ ] `Notifier` interface; Telegram notifier via plain Bot API call with `httpx` — REQ-079, REQ-080, REQ-201
- [ ] Content: name, price vs. MSRP, shop, direct link, delivery time — REQ-071, REQ-081
- [ ] Ops alerts temporarily to Telegram with `[OPS]` prefix (until E09b) — REQ-087

### E10a – CLI & first deployment
- [x] CLI: `check <shop> <url>` (`validate-config` done in E05; `run [--once]` done in E07, console output until E09a) — REQ-131
- [x] Dockerfile + Compose, < 300 MB RAM, health endpoint bound to the LAN — REQ-150, REQ-154, REQ-158, REQ-182
- [x] structlog JSON logging — REQ-149
- [ ] Deploy to the home-server mini PC, 24/7 — REQ-153, REQ-155, REQ-157
- [ ] Nightly SQLite `.backup` into the heimserver backup target; restore tested once — REQ-108, REQ-203 *(daily backup, `arkraider backup` and restore steps done; mounting the heimserver target and one restore on the server are open)*
- [ ] Healthchecks.io ping from the scheduler loop; alert when it stops — REQ-159 *(ping done; creating the check on healthchecks.io and setting the URL on the server are open)*

**Release:** `v0.1.0`, README quickstart, pin repo on GitHub — REQ-200.

---

## M1b – MVP complete · `v0.1.x` · target 2027-01-18

**Goal:** the MVP as specified – quiet nights, proper system alerts on the phone via Home Assistant, observable.
**Done when:** all MVP-phase requirements are delivered and history has been recording without gaps since M1a.

### E04b – Domain core, part 2
- [ ] New all-time-low alert — REQ-070
- [ ] Plausibility check for outlier prices (flag in alert) — REQ-052
- [ ] Group multiple hits, cheapest first — REQ-074
- [ ] Per-entry GPU partner filter — REQ-018
- [ ] `owner` field in data model for later profiles — REQ-064

### E09b – Notifications, part 2
- [ ] MQTT ops notifier: `arkraider/ops/…` on the heimserver Mosquitto (own user + ACL) — REQ-087, REQ-144
- [ ] Home Assistant package in `infra/ha/packages/arkraider.yaml`, copied into heimserver like AquaPilot — REQ-163, REQ-203
- [ ] Jinja2 templates per event type and channel; German default, configurable — REQ-091, REQ-092
- [ ] Priority → loud/silent; quiet hours (night = high priority only) — REQ-083, REQ-084
- [ ] Latency test: detection → push < 10 s — REQ-089

### E10b – Operations & docs
- [ ] Prometheus `/metrics` (LAN only) — REQ-150, REQ-182
- [ ] Entry points for external adapters prepared — REQ-145
- [ ] Per-shop purchase checklists in `docs/checkout/` — REQ-093, REQ-094

**Release:** first GIF in README, LinkedIn milestone post (REQ-012, REQ-200).

---

## M2 – Reliable, interactive & more data · `v0.2.0` · target 2027-02-28

**Goal:** you can react to alerts from your phone, purchases are tracked, history covers many shops via Geizhals, and updates deploy themselves safely.

### E11 – Telegram interaction
- [ ] Switch Telegram notifier to aiogram 3 — REQ-201
- [ ] Inline buttons: Bought / Ignore / Pause — REQ-085
- [ ] "Bought" records the purchase at the alerted price (editable) and asks whether to keep watching — REQ-060, REQ-095
- [ ] Bot command `/add <url> <max-price>` and `/list` — REQ-057
- [ ] Weekly digest: lows, trends, system health — REQ-086

### E16 – Price comparison source *(moved from M3)*
- [ ] Check Geizhals/idealo `robots.txt` and terms of service first — REQ-048, REQ-175
- [ ] Geizhals/idealo adapter for price history across shops — REQ-029
- [ ] Bundle handling: count only if the price fits — REQ-020

### E12 – Smarter scheduling
- [ ] Dynamic intervals: 30–60 s in launch windows, slower at night – within the request cap — REQ-046, REQ-176
- [ ] Launch date in watchlist: reminder 24 h before (check shop logins & payment data) — REQ-026, REQ-100
- [ ] Config hot reload — REQ-066

### E13 – Ops hardening
- [ ] CI builds & pushes image to GHCR; server pulls automatically — REQ-156, REQ-160, REQ-169
- [ ] Updates only at night and never inside a launch window — REQ-164
- [ ] Nightly smoke test: one live request per adapter — REQ-054, REQ-173
- [ ] Hook into heimserver: weekly external backup, Tailscale access, Grafana dashboard + Loki logs — REQ-108, REQ-134, REQ-161, REQ-162, REQ-203

### E14 – Purchase statistics
- [ ] Purchases & savings report (vs. typical scalper price) in CLI and digest — REQ-097

---

## M3 – More shops · `v0.3.0` · target 2027-03-28

**Goal:** cover the manufacturer shops that matter for consoles and GPUs.

### E15 – Manufacturer shop adapters
Order decided by relevance to the current watchlist (REQ-031).
- [ ] PlayStation Direct — REQ-028
- [ ] NVIDIA Founders Edition (via its German partner shop) — REQ-028
- [ ] Steam/Valve, Microsoft Store, Nintendo Store — REQ-028
- [ ] Playwright strategy for JavaScript-only shops, started on demand only — REQ-044, REQ-158

### E17 – Shop health
- [ ] Queue-it / waiting-room detection as its own event type (drop signal, never bypassed) — REQ-035
- [ ] Shop reliability score: success rate, false alarms, latency — REQ-040
- [ ] Add-to-cart deep links where the shop officially supports them — REQ-082

---

## M4 – Dashboard · `v0.4.0` · target 2027-05-09

**Goal:** a clean web UI that looks good on screenshots and in interviews.

### E18 – Web app foundation
- [ ] FastAPI + HTMX, component library, dark mode follows the system setting — REQ-128, REQ-132, REQ-135
- [ ] Simple password login, home network/VPN only — REQ-133
- [ ] Responsive layout, English UI with i18n prepared — REQ-130, REQ-137

### E19 – Views
- [ ] Watchlist with live status per shop — REQ-129
- [ ] Price history charts with MSRP line and all-time low (ECharts) — REQ-129, REQ-136
- [ ] Drop countdown for announced launches — REQ-101
- [ ] Product images & metadata — REQ-025

### E20 – Demo mode & showcase
- [ ] `docker compose --profile demo up` starts with anonymised sample data — REQ-111, REQ-138
- [ ] README GIF of dashboard + alert flow — REQ-186, REQ-197
- [ ] API for the home-server notification app (loose coupling) — REQ-011, REQ-163

---

## M5 – Embedded signal · `v0.5.0` · target 2027-05-30

**Goal:** a physical signal on your desk – the bridge from embedded to software (REQ-198).

### E21 – Arduino notifier
- [ ] Firmware in `firmware/` (Arduino Nano): LED colour per priority, buzzer for high priority — REQ-152
- [ ] Transport: MQTT via the heimserver Mosquitto (already used by AquaPilot); serial over USB only as fallback — REQ-144
- [ ] `ArduinoNotifier` plug-in using the standard notifier interface — REQ-145
- [ ] Wiring diagram + photo in docs; ADR for the transport choice — REQ-195

---

## M6 – Insights · `v1.0.0` · target 2027-07-25

**Goal:** ArkRaider predicts *when and where* the next drop is likely, explains why, and answers questions about its history.

### E22 – Data & exploration
- [ ] Export to CSV + Parquet — REQ-110
- [ ] Notebooks: restock patterns by weekday/hour/shop — REQ-126
- [ ] Anonymised sample dataset published in the repo — REQ-111

### E23 – Drop prediction
- [ ] Statistical baseline (weekday/hour frequencies + announced launches) — REQ-117, REQ-120
- [ ] LightGBM model trained on the home server (CPU) — REQ-117, REQ-118
- [ ] Backtesting harness with clear metrics; ML must beat the baseline — REQ-122
- [ ] MLflow experiment tracking — REQ-123
- [ ] Explained predictions ("70 % Thu 10–12, because 4 of the last 6 restocks…") in alerts & dashboard — REQ-121
- [ ] Target-price suggestion from history — REQ-023, REQ-078
- [ ] Runs as a separate module & container — REQ-125

### E24 – Chat over history
- [ ] Pluggable LLM provider: local (Ollama) and API — REQ-119
- [ ] Telegram `/ask` command: "When was a 5080 last under 1,100 €?" (text-to-query over the event table) — REQ-116

**Release:** `v1.0.0`, LinkedIn milestone post, write-up "Lessons learned" (REQ-012).

---

## Backlog (deferred, not scheduled)

| Item | REQ |
|---|---|
| More categories: trading cards & merch, event tickets | REQ-014 |
| Foreign shops (Amazon.fr/.it …) | REQ-037 |
| Deal sites (mydealz RSS), coupons | REQ-038, REQ-072 |
| Local store stock (Frankfurt area) | REQ-039 |
| Tags / groups in watchlist | REQ-059 |
| Multiple profiles (family) | REQ-064 |
| Clan Discord channel | REQ-090 |
| Delivery & withdrawal-period reminders | REQ-098 |
| External history import (Keepa etc.) | REQ-113 |
| PostgreSQL migration | REQ-103 |
| MkDocs Material docs site on GitHub Pages | REQ-196 |

## Explicit non-goals

No auto-checkout · no bypassing CAPTCHAs, queues or bot protection · no proxies · no resale or commercial use · no storage of addresses or payment data · no budget limits · no auto-opening links on the PC — REQ-008, REQ-050, REQ-077, REQ-096, REQ-102, REQ-183.

## Risks & mitigations

| Risk | Mitigation |
|---|---|
| Holidays squeeze the MVP timeline | M1 split: M1a is the smallest useful core (one shop, Telegram, history, backup); everything else is M1b in January without blocking data collection |
| M0 already late (target was 2026-12-06) | M0 is mostly mechanical; if it slips past 2026-12-14, release-please and Codecov move to just before `v0.1.0` |
| Shop layout changes break parsers | JSON-LD first, fixtures from real snapshots, nightly smoke test, auto-pause + ops alert |
| Shops block the home IP (Alternate runs behind Cloudflare) | Category page as pre-filter keeps requests at ≤ 60/h per shop; backoff, slow-down after a challenge is detected; no workaround by design |
| heimserver backup/Tailscale not ready in time | M1a needs only the backup target; until then the nightly dump goes to a local volume. Tailscale is only needed from M2 |
| Not enough restock events for ML | Geizhals in M2 broadens the data; statistical baseline is a valid deliverable; M6 can extend while data accumulates |

---

## Changelog

**2026-12-09 – roadmap review**
- M1 split into **M1a MVP core** (2026-12-31) and **M1b MVP complete** (2027-01-18); M0 target moved to 2026-12-14; later milestones shifted by about one week.
- Alternate pre-check recorded; polling via category page as pre-filter (ADR-0003 added to E03).
- ntfy dropped: system alerts go to Telegram in M1a and via MQTT → Home Assistant from M1b (ADR-0004 added to E03).
- Telegram via plain `httpx` in the MVP, aiogram 3 from M2.
- Nightly backup and uptime check moved from M2 into M1a.
- Shared infrastructure (Tailscale, external backup, Grafana, Loki, Ansible) moved to the heimserver repo; new section *Dependencies on the heimserver repo*.
- Geizhals/idealo (E16) moved from M3 to M2.
- Arduino transport: MQTT first, serial as fallback.
- Initial watchlist: RTX 5090 / 5080 and consoles.
