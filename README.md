# ArkRaider

> Personal stock & price monitor for hard-to-get gaming hardware.
> **ArkRaider notifies – every purchase is completed manually by a human.**

[![CI](https://github.com/krauspeter/arkraider/actions/workflows/ci.yml/badge.svg)](https://github.com/krauspeter/arkraider/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/krauspeter/arkraider/graph/badge.svg)](https://codecov.io/gh/krauspeter/arkraider)
![Python](https://img.shields.io/badge/python-3.13-blue)
![License](https://img.shields.io/badge/license-MIT-green)

**Status:** 🚧 M0 Foundation – repository, tooling and CI. The monitor itself arrives with M1a
(end of December 2026). See the [roadmap](docs/ROADMAP.md).

---

## The problem

New consoles and graphics cards sell out within minutes. Restocks happen at random times, and
by the time you notice, scalpers have bought everything and resell at twice the price.

**Goal:** buy at MSRP from the shop itself – by knowing about a restock within seconds, not by
being a faster bot. On top of that, ArkRaider records price and stock history to understand
restock patterns and, later, to predict them.

## What it does (planned)

| Feature | Milestone |
|---|---|
| Watch Alternate category & product pages, YAML watchlist | M1a |
| Telegram alert within 10 s: price vs. MSRP, shop, direct link | M1a |
| Price & stock history in SQLite, nightly backup | M1a |
| Quiet hours, system alerts via Home Assistant | M1b |
| Telegram buttons (bought / ignore / pause), Geizhals price history | M2 |
| Manufacturer shops (PlayStation Direct, NVIDIA FE, …) | M3 |
| Web dashboard with price charts | M4 |
| Arduino LED/buzzer on the desk | M5 |
| Drop prediction with explanations, chat over the history | M6 |

## Non-goals

ArkRaider deliberately does **not**:

- check out automatically – there is no add-to-cart or purchase code, and there never will be;
- bypass CAPTCHAs, waiting queues or any other bot protection;
- use proxies or rotate IPs – it runs from one home connection;
- support resale or any commercial use;
- store addresses or payment data – those stay in your shop accounts.

## Disclaimer & fair use

ArkRaider reads public product pages the way a person with a browser would, just regularly.
It is built to be a polite guest:

- it respects `robots.txt` and identifies itself with an honest user agent;
- every shop has a hard request cap (default 60 requests per hour) with backoff;
- when a shop shows bot protection, ArkRaider pauses that shop, alerts its owner and resumes
  more slowly – it never tries to get around it;
- each shop adapter documents the shop's terms of service.

This is a personal project, not affiliated with any shop or manufacturer. Use it responsibly and
at your own risk; you are responsible for complying with the terms of the shops you monitor.

## Architecture

Hexagonal ("ports and adapters"): the domain core has no I/O; shops, storage and notification
channels are adapters behind interfaces. Shared infrastructure (MQTT, Home Assistant, backups,
VPN, Grafana) lives in the separate [heimserver](https://github.com/krauspeter/heimserver) repo.
Decisions are recorded as [ADRs](docs/adr/).

```mermaid
flowchart LR
    subgraph shops [Shops - public pages]
        ALT[Alternate]
        GH[Geizhals - M2]
    end

    subgraph arkraider [ArkRaider - one container]
        SCH[Scheduler<br/>asyncio, rate limits]
        AD[Shop adapters]
        CORE[Domain core<br/>hit rules, state changes,<br/>cooldown - no I/O]
        BUS((Event bus))
        DB[(SQLite<br/>event history)]
        TG[Telegram notifier]
        MQ[MQTT ops notifier]
    end

    subgraph heimserver [heimserver]
        MOS[Mosquitto]
        HA[Home Assistant]
        BK[Backups / Tailscale]
    end

    SCH --> AD
    AD -->|HTTP, robots.txt| ALT
    AD -.-> GH
    AD --> CORE --> BUS
    BUS --> DB
    BUS --> TG -->|alerts| PHONE[Phone]
    BUS --> MQ --> MOS --> HA -->|system alerts| PHONE
    DB -.->|nightly dump| BK
```

## Quick start

> Filled in with M1a. Target: copy the example config, add a Telegram token, `docker compose up`.

Development setup (needs [uv](https://docs.astral.sh/uv/)):

```bash
git clone https://github.com/krauspeter/arkraider.git
cd arkraider
uv sync
uv run pre-commit install
uv run arkraider --version
```

## Configuration

Two files, both git-ignored – only the examples are committed:

| File | Content |
|---|---|
| `watchlist.yaml` | What to watch: MSRP, max price, tolerance, priority, shops with category pages and keyword filters. Start from [`watchlist.example.yaml`](watchlist.example.yaml). |
| `.env` | Secrets and settings, all prefixed `ARKRAIDER_`. Start from [`.env.example`](.env.example). |

```bash
cp watchlist.example.yaml watchlist.yaml
cp .env.example .env
uv run arkraider validate-config
```

`validate-config` checks both strictly – unknown keys, wrong prices, invalid URLs – and lists every
problem with the entry it belongs to:

```
watchlist.yaml: invalid watchlist
  - entry 'rtx-5080': msrp: Decimal input should have no more than 2 decimal places
  - entry 'rtx-5080': priorty: unknown key - typo?
```

### Telegram

Create a bot with [@BotFather](https://t.me/BotFather), send it any message, and look up your chat
id via `https://api.telegram.org/bot<token>/getUpdates`. Put both into `.env`
(`ARKRAIDER_TELEGRAM_BOT_TOKEN`, `ARKRAIDER_TELEGRAM_CHAT_ID`) and check the setup:

```bash
uv run arkraider notify-test   # sends one test message
```

An alert shows the product (linked), total price vs. MSRP in € and %, shop, delivery time and a
pre-order marker. Shop problems arrive in the same chat with an `[OPS]` prefix until they move to
Home Assistant (E09b). If Telegram is down, monitoring and history carry on; the error is reported
on the console.

## Running and history

```bash
uv run arkraider run          # poll every 2 minutes until Ctrl+C
uv run arkraider run --once   # one round, then exit
```

Alerts and ops messages are printed to the console and, if Telegram is configured, sent to
your chat. Everything observed is written to SQLite in `ARKRAIDER_DATA_DIR` (default `./data/arkraider.db`):

| Table | Content |
|---|---|
| `events` | Append-only: first seen, price and availability changes, restocks, hits, and an hourly heartbeat per unchanged offer – each with a full copy of the offer |
| `alerts` | Which events were alerted, and when and on which channel they were delivered |
| `system_events` | Shop paused, failing, recovered |
| `purchases` | Purchases made after an alert |

Money is stored in cents, timestamps in UTC. The schema is migrated with Alembic on every start;
after a restart the last known state is loaded, so a deploy does not repeat alerts.

## Development

Checks (the same as in CI):

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

## Repository layout

```
arkraider/
├── src/arkraider/   the monitor (Python 3.13)
├── tests/           unit, parser (HTML fixtures) and integration tests
├── docs/            requirements, roadmap, ADRs, checkout checklists
├── deploy/          Compose file for the home server
├── infra/ha/        Home Assistant package, copied into heimserver
├── notebooks/       data exploration (M6)
└── firmware/        Arduino notifier (M5)
```

## Documentation

- [Requirements](docs/REQUIREMENTS.md) – 203 numbered requirements (`REQ-xxx`), referenced from issues and commits
- [Roadmap](docs/ROADMAP.md) – milestones M0 – M6
- [Architecture decisions](docs/adr/)
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## About

Built by Peter Kraus – embedded software engineer (C/C++, automotive ECUs) expanding into Python
backends, data and machine learning.

## License

[MIT](LICENSE)
