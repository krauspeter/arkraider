# ArkRaider – Requirements

> Personal stock & price monitor for hard-to-get gaming hardware.
> ArkRaider **notifies** – the purchase is always completed manually by a human.
>
> Status: v1 baseline, collected 2026-11-24 · revised 2026-12-09 (see [Changelog](#changelog)) · 203 requirements (REQ-001 – REQ-203)

## How to read this document

| Column | Meaning |
|---|---|
| **ID** | Stable requirement ID. Referenced in issues, PRs and ADRs (`Refs: REQ-045`). |
| **Decision** | The chosen option. |
| **Phase** | Proposed delivery phase, used to derive the roadmap (see below). |

**Phases**

| Phase | Goal |
|---|---|
| `MVP` | One shop, Telegram alerts, YAML watchlist, history in SQLite, CI – running 24/7 on the home server (core by end of Dec 2026, complete by mid-Jan 2027) |
| `v1` | More shops, web dashboard, Docker/Ansible deployment hardening, observability |
| `AI` | Drop prediction, LLM chat over history, MLflow, notebooks |
| `Later` | Nice-to-haves, explicitly deferred |
| `Non-goal` | Deliberately out of scope |

---

## 1. Vision & goals

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-001 | Main goals | Buy items at MSRP + portfolio project; observe price history; understand restock patterns; find deals | MVP |
| REQ-002 | Audience | Single user (me); code is open source | MVP |
| REQ-003 | Portfolio vs. personal value | Equally important | – |
| REQ-004 | Success after 6 months | Presentable in job interviews | – |
| REQ-005 | Time budget | 3–6 h per week | – |
| REQ-006 | MVP deadline | Split: MVP core by 2026-12-31, MVP complete by 2027-01-18 | MVP |
| REQ-007 | Launch-event deadline | None; real drops are used as test cases | – |
| REQ-008 | Non-goals | No auto-checkout · no bypassing bot protection (CAPTCHA, queues, proxy rotation) · no resale / commercial use | Non-goal |
| REQ-009 | Repository name | `arkraider` | MVP |
| REQ-010 | Language | English for code, commits and docs | MVP |
| REQ-011 | Long-term direction | Part of the home-server ecosystem | v1 |
| REQ-012 | Public progress log | LinkedIn post at milestones only | – |

## 2. Products & categories

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-013 | Initial categories | Consoles, graphics cards | MVP |
| REQ-014 | Future categories | Trading cards & merch, event tickets | Later |
| REQ-015 | Watchlist size at start | 5–20 items; initial focus: RTX 5090 / RTX 5080 and consoles | MVP |
| REQ-016 | Product identity | EAN + product URL per shop | MVP |
| REQ-017 | Variants | One product with variants (e.g. disc/digital) | MVP |
| REQ-018 | GPU board partners | Configurable per watchlist entry | MVP |
| REQ-019 | Accepted condition | New only | MVP |
| REQ-020 | Bundles | Count only if the price fits | v1 |
| REQ-021 | Pre-orders | Reported, flagged separately | MVP |
| REQ-022 | Marketplace sellers | Excluded – sold by the shop itself only | MVP |
| REQ-023 | MSRP source | Manual per item; later suggested from history | MVP / AI |
| REQ-024 | Region | Germany only | MVP |
| REQ-025 | Product images & metadata | Later (with dashboard) | v1 |
| REQ-026 | Release calendar | Maintained manually (launch date in watchlist) | MVP |

## 3. Shops & sources

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-027 | Retailers | Alternate | MVP |
| REQ-028 | Manufacturer shops | PlayStation Direct, NVIDIA Founders Edition, Steam/Valve, Microsoft Store, Nintendo Store | v1 |
| REQ-029 | Additional sources | Price comparison (Geizhals/idealo) – first source after the MVP, for richer history (AI) | v1 |
| REQ-030 | Shops in MVP | 1 (Alternate) | MVP |
| REQ-031 | Order of new shops | By relevance to the current watchlist | v1 |
| REQ-032 | Shop login | None – public pages only | MVP |
| REQ-033 | Adding a shop | One Python module per shop | MVP |
| REQ-034 | Adapter location | Main repo, behind a plugin interface | MVP |
| REQ-035 | Waiting queues (e.g. Queue-it) | Own event type ("queue active" = drop signal); never bypassed | v1 |
| REQ-036 | Layout change / parser breaks | Pause adapter + send alert | MVP |
| REQ-037 | Foreign shops | Later | Later |
| REQ-038 | Deal sites (e.g. mydealz) | Later | Later |
| REQ-039 | Local store stock (Frankfurt area) | Later | Later |
| REQ-040 | Shop reliability score | Stored (success rate, false alarms, latency) | v1 |

## 4. Data acquisition

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-041 | Acquisition method | Per shop: API/JSON → HTML parsing → headless as last resort. Alternate: no public JSON (`/rest/`, `*.json` disallowed in `robots.txt`) → category-page HTML + product-page JSON-LD | MVP |
| REQ-042 | HTTP client | `httpx` | MVP |
| REQ-043 | HTML parser | `selectolax` | MVP |
| REQ-044 | Headless browser | Playwright, only where unavoidable | v1 |
| REQ-045 | Default poll interval | 2 min per **category page** (pre-filter, up to 24 items per request); product page fetched only when price or availability changed. Keeps the request cap (REQ-176) | MVP |
| REQ-046 | Dynamic intervals | Yes – 30–60 s inside launch windows, slower at night | v1 |
| REQ-047 | Concurrency model | `asyncio` | MVP |
| REQ-048 | Politeness | Rate limit + backoff per domain; respect `robots.txt` | MVP |
| REQ-049 | Errors & timeouts | Retry with backoff; alert after N consecutive failures | MVP |
| REQ-050 | Proxies | None – home IP only | Non-goal |
| REQ-051 | Availability detection | schema.org JSON-LD first, shop-specific fallback (category pages carry no JSON-LD; Alternate stores the 13-digit EAN in `gtin8`) | MVP |
| REQ-052 | Plausibility check | Outlier prices flagged in the alert | MVP |
| REQ-053 | HTML snapshots | On parser errors only (reused as test fixtures) | MVP |
| REQ-054 | Parser test data | Stored HTML fixtures in CI (MVP); nightly live check see REQ-173 | MVP |

## 5. Watchlist & configuration

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-055 | Watchlist storage | YAML in MVP; later UI with sync | MVP / v1 |
| REQ-056 | Entry fields | Name, MSRP, max price (defaults to MSRP), shops, category page per shop, priority, active window, launch date, expiry | MVP |
| REQ-057 | Adding items | Edit YAML; later bot command (`/add <url> <price>`) | MVP / v1 |
| REQ-058 | Priority levels | Low / medium / high (drives interval, loudness, quiet hours) | MVP |
| REQ-059 | Tags / groups | Later | Later |
| REQ-060 | After purchase | Bot asks whether to keep watching | v1 |
| REQ-061 | Expiry date | Optional per entry | MVP |
| REQ-062 | Config in Git | `watchlist.example.yaml` committed; real watchlist git-ignored | MVP |
| REQ-063 | Secrets | `.env` locally, Docker secrets on the server | MVP |
| REQ-064 | Multiple profiles | Later (data model gets an `owner` field now) | Later |
| REQ-065 | Config validation | Strict schema validation on startup (Pydantic) | MVP |
| REQ-066 | Hot reload | Config changes picked up without restart | v1 |

## 6. Price logic & filters

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-067 | Hit rule | Configurable per item; default: in stock and ≤ max price (max price defaults to MSRP) | MVP |
| REQ-068 | Shipping costs | Included in the comparison price | MVP |
| REQ-069 | Tolerance above MSRP | Per item, default 0 % | MVP |
| REQ-070 | Additional alert types | Back in stock; new all-time low | MVP |
| REQ-071 | Delivery time | No filter; shown in the alert | MVP |
| REQ-072 | Coupons / discounts | Later | Later |
| REQ-073 | Currency | EUR only; currency field stored | MVP |
| REQ-074 | Multiple hits at once | Grouped, cheapest first | MVP |
| REQ-075 | Duplicate suppression | Alert on state change + cooldown | MVP |
| REQ-076 | Cooldown | Configurable, default 30 min | MVP |
| REQ-077 | Payment-method discounts | Not considered | Non-goal |
| REQ-078 | Target-price suggestion | From history | AI |

## 7. Notifications

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-079 | Channels | Telegram (alerts); MQTT → Home Assistant push (system alerts). ntfy dropped | MVP |
| REQ-080 | Primary channel | Telegram | MVP |
| REQ-081 | Message content | Name, price vs. MSRP, shop, direct link | MVP |
| REQ-082 | Add-to-cart link | Yes where the shop officially offers one; fallback product page | v1 |
| REQ-083 | Urgency levels | Coupled to priority (loud / silent) | MVP |
| REQ-084 | Quiet hours | At night only high-priority alerts | MVP |
| REQ-085 | Feedback buttons | Bought / ignore / pause (Telegram inline buttons) | v1 |
| REQ-086 | Digest | Weekly summary | v1 |
| REQ-087 | System alerts | Separate channel: MQTT topic `arkraider/ops/…` on the heimserver Mosquitto, pushed by Home Assistant. Until that exists: Telegram with `[OPS]` prefix | MVP |
| REQ-088 | Recipients | Me only | MVP |
| REQ-089 | Latency (detection → push) | < 10 s | MVP |
| REQ-090 | Clan Discord integration | Later | Later |
| REQ-091 | Message templates | Jinja2 template per event type and channel | MVP |
| REQ-092 | Message language | Configurable, default German | MVP |

## 8. Purchase support (manual)

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-093 | Speeding up manual checkout | Prepared shop accounts + per-shop checklist; direct link | MVP |
| REQ-094 | Checklist location | Markdown in `docs/` | MVP |
| REQ-095 | Recording purchases | Via "Bought" button in the alert | v1 |
| REQ-096 | Monthly budget limit | No | Non-goal |
| REQ-097 | Purchase statistics | Yes (e.g. savings vs. scalper prices) | v1 |
| REQ-098 | Delivery / withdrawal reminder | Later | Later |
| REQ-099 | No auto-checkout in README | Stated explicitly | MVP |
| REQ-100 | Pre-launch reminder | 24 h before a known launch: check logins & payment data in the shops | v1 |
| REQ-101 | Drop countdown | In the dashboard, plus reminder shortly before start | v1 |
| REQ-102 | Auto-open link on PC | No | Non-goal |

## 9. Data storage & history

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-103 | Database | SQLite, later PostgreSQL | MVP |
| REQ-104 | ORM | SQLAlchemy 2.0 | MVP |
| REQ-105 | Stored data | Price snapshots, availability changes, sent alerts + feedback, purchases | MVP |
| REQ-106 | Write rate | On change + periodic heartbeat snapshot | MVP |
| REQ-107 | Retention | Unlimited | MVP |
| REQ-108 | Backups | Nightly SQLite `.backup` in the MVP (protects history for AI); weekly external via the heimserver backup (REQ-203) | MVP / v1 |
| REQ-109 | Migrations | Alembic | MVP |
| REQ-110 | Export | CSV + Parquet | AI |
| REQ-111 | Public sample dataset | Yes, anonymised excerpt in the repo | AI |
| REQ-112 | Time zones | Store UTC, display local time | MVP |
| REQ-113 | External history import (Keepa etc.) | Later | Later |
| REQ-114 | Event sourcing | Lightweight: append-only event table for state changes | MVP |

## 10. AI & analytics

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-115 | When | Directly after the MVP, once there are a few weeks of history | AI |
| REQ-116 | Features | Restock/drop prediction; LLM chat over history | AI |
| REQ-117 | Modelling approach | Statistical baseline first, then ML (LightGBM) | AI |
| REQ-118 | Training location | Home server / spare PC (CPU) | AI |
| REQ-119 | LLM provider | Pluggable: local (Ollama) + API | AI |
| REQ-120 | Signals | Weekday/time-of-day patterns + announced launch dates | AI |
| REQ-121 | Explainability | Predictions come with a reason | AI |
| REQ-122 | Evaluation | Backtesting on history | AI |
| REQ-123 | Experiment tracking | MLflow | AI |
| REQ-124 | Cross-shop product matching | Rules (EAN + URLs) are sufficient | MVP |
| REQ-125 | Deployment of AI part | Separate module & container | AI |
| REQ-126 | Notebooks | `notebooks/` for exploratory analysis | AI |

## 11. User interface

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-127 | Main UI | Telegram bot in MVP, web dashboard afterwards | MVP / v1 |
| REQ-128 | Web framework | FastAPI + HTMX | v1 |
| REQ-129 | Dashboard views | Watchlist + live status per shop; price history charts | v1 |
| REQ-130 | Mobile | Responsive web | v1 |
| REQ-131 | CLI | Typer (e.g. `arkraider check alternate <url>`) | MVP |
| REQ-132 | Dark mode | Follows system setting | v1 |
| REQ-133 | UI login | Simple password, home network only | v1 |
| REQ-134 | Remote access | VPN: Tailscale, provided by the heimserver (REQ-203) | v1 |
| REQ-135 | Design level | Clean, using a component library | v1 |
| REQ-136 | Charts | ECharts | v1 |
| REQ-137 | UI language | English, i18n-ready | v1 |
| REQ-138 | Demo mode | Yes – starts with sample data | v1 |

## 12. Architecture & tech stack

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-139 | Language | Python | MVP |
| REQ-140 | Python version | 3.13 | MVP |
| REQ-141 | Package manager | uv | MVP |
| REQ-142 | Architecture style | Modular monolith (AI part as separate container) | MVP |
| REQ-143 | Scheduler | Custom asyncio loop (per-domain rate limits, dynamic intervals) | MVP |
| REQ-144 | Internal messaging | In-process event bus; MQTT (heimserver Mosquitto) for system alerts, later for Arduino and other consumers | MVP / v1 |
| REQ-145 | Plugin mechanism | In-code registry + Python entry points | MVP |
| REQ-146 | Configuration library | Pydantic Settings | MVP |
| REQ-147 | Data models | Pydantic | MVP |
| REQ-148 | Hexagonal architecture | Lightweight: I/O-free domain core, adapters for shops/DB/notifiers | MVP |
| REQ-149 | Logging | structlog, JSON output | MVP |
| REQ-150 | Monitoring | Health endpoint (MVP core) + Prometheus metrics (MVP); Grafana in the heimserver stack (REQ-203) | MVP / v1 |
| REQ-151 | Type checking | mypy (strict) | MVP |
| REQ-152 | Embedded extra | Arduino with LED/buzzer signalling hits | v1 |

## 13. Operations & home server

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-153 | Host | Home server (mini PC) | MVP |
| REQ-154 | Containers | Docker Compose | MVP |
| REQ-155 | Server OS | Debian/Ubuntu Server | MVP |
| REQ-156 | Deployment | CI builds image → GHCR → server pulls | v1 |
| REQ-157 | Availability target | 24/7 | MVP |
| REQ-158 | Resource budget | Minimal, < 300 MB RAM in normal operation | MVP |
| REQ-159 | Host outage | External uptime check (Healthchecks.io ping) raises an alert – in the MVP core, gaps in history must not go unnoticed | MVP |
| REQ-160 | Image registry | GitHub Container Registry | v1 |
| REQ-161 | Infrastructure as code | Compose file in this repo; server provisioning (Ansible or similar) in the heimserver repo (REQ-203) | v1 |
| REQ-162 | Central logs | Loki + Grafana in the heimserver stack (REQ-203) | v1 |
| REQ-163 | Integration with home-server notification app | Via MQTT / API only (loose coupling); Home Assistant package shipped in this repo and copied into heimserver (same pattern as AquaPilot) | MVP / v1 |
| REQ-164 | Maintenance window | Automatic at night, never inside a launch window | v1 |

## 14. Quality, tests & CI

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-165 | Coverage target | Core logic > 90 %, overall > 75 % | MVP |
| REQ-166 | Test types | Unit, parser tests with fixtures, integration | MVP |
| REQ-167 | Test framework | pytest | MVP |
| REQ-168 | CI system | GitHub Actions | MVP |
| REQ-169 | CI steps | ruff (lint + format), mypy, tests + coverage, Docker build (MVP); push to GHCR (v1, REQ-156) | MVP / v1 |
| REQ-170 | Pre-commit hooks | Yes | MVP |
| REQ-171 | Dependency updates | Dependabot | MVP |
| REQ-172 | Workflow | Pull requests, protected `main` | MVP |
| REQ-173 | Nightly smoke test | One live request per adapter | v1 |
| REQ-174 | Badges | Codecov + CI badges | MVP |

## 15. Fair use, security & legal

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-175 | Shop terms of service | Short ToS note per adapter | MVP |
| REQ-176 | Request cap | Configurable with a hard upper limit (e.g. 60 req/h per shop) | MVP |
| REQ-177 | Bot protection / CAPTCHA detected | Pause adapter, alert, then resume slower – never bypass | MVP |
| REQ-178 | Secret leaks | gitleaks in pre-commit + GitHub secret scanning | MVP |
| REQ-179 | License | MIT | MVP |
| REQ-180 | Visibility | Public from day one | MVP |
| REQ-181 | Disclaimer | In README, incl. fair-use rules | MVP |
| REQ-182 | Network exposure | LAN + VPN only; health/metrics endpoints bound to the LAN from day one | MVP |
| REQ-183 | Personal data (address, payment) | Never stored – stays in the shop accounts | MVP |
| REQ-184 | SECURITY.md | Yes | MVP |

## 16. GitHub repository & portfolio

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-185 | Repo layout | Monorepo (monitor, AI, firmware) | MVP |
| REQ-186 | README content | Problem & motivation, architecture diagram, screenshots/GIF, quickstart | MVP |
| REQ-187 | Diagrams | Mermaid in Markdown | MVP |
| REQ-188 | GitHub features | Issues, Projects, Milestones, Releases | MVP |
| REQ-189 | Roadmap | GitHub Projects roadmap view + `ROADMAP.md` | MVP |
| REQ-190 | Issue structure | Epics + stories, linked to REQ IDs | MVP |
| REQ-191 | Branching | GitHub Flow | MVP |
| REQ-192 | Commit convention | Conventional Commits | MVP |
| REQ-193 | Versioning | SemVer with GitHub Releases | MVP |
| REQ-194 | Changelog | Automated with release-please | MVP |
| REQ-195 | Architecture decisions | ADRs in `docs/adr` | MVP |
| REQ-196 | Docs site | Later: MkDocs Material + GitHub Pages | Later |
| REQ-197 | Demo | GIF in README + local demo mode | v1 |
| REQ-198 | What the repo should show | Clean architecture, testing culture & CI, AI/data skills, bridge from embedded to software | – |
| REQ-199 | CONTRIBUTING.md | Yes, short | MVP |
| REQ-200 | Profile pin + LinkedIn | Yes, from MVP on | MVP |

## 17. Additions (2026-12-09)

| ID | Requirement | Decision | Phase |
|---|---|---|---|
| REQ-201 | Telegram client | MVP: plain Bot API call via `httpx` (send only, no extra dependency); from interactive features on: aiogram 3 (asyncio-native, fully typed) | MVP / v1 |
| REQ-202 | Testable time | Injectable clock in the domain core (cooldown, quiet hours and launch windows are tested without real time) | MVP |
| REQ-203 | Shared infrastructure | Tailscale, backups, Grafana/Loki, Mosquitto and Home Assistant live in the heimserver repo; ArkRaider only provides `/health`, `/metrics`, a backup target and an HA package | MVP |

---

## Changelog

**2026-12-09 – roadmap review**
- Polling: category page as pre-filter, product page on change (REQ-041, REQ-045, REQ-051) – resolves the conflict between a 2-min interval per item and the 60 req/h cap (REQ-176).
- MVP split into core (2026-12-31) and complete (2027-01-18) (REQ-006).
- ntfy dropped; system alerts via MQTT → Home Assistant (REQ-079, REQ-087, REQ-144, REQ-163).
- Backup and uptime check moved into the MVP to protect history for the AI phase (REQ-108, REQ-159).
- Shared infrastructure moved to the heimserver repo (REQ-134, REQ-150, REQ-161, REQ-162, REQ-203).
- Contradictions fixed: CI image push (REQ-169), nightly live check (REQ-054), network exposure (REQ-182), missing MSRP and launch-date fields (REQ-056).
- Initial watchlist focus (REQ-015); Geizhals first source after the MVP (REQ-029).
- New: REQ-201 – REQ-203.
