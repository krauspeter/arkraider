# 0001 – Modular monolith with a hexagonal core

- **Status:** accepted
- **Date:** 2026-12-09
- **Refs:** REQ-034, REQ-142, REQ-145, REQ-148, REQ-185

## Context

ArkRaider polls shops, decides whether an offer is a hit, stores history and sends alerts. It is
built by one person in 3–6 h per week and runs on a small home server with a budget of < 300 MB
RAM. Later an AI part (training, prediction, LLM chat) is added, which has heavy dependencies.

## Options

1. **Microservices** (poller, rules, notifier as separate services with a broker) – independent
   scaling, but far more moving parts than one person can operate, and no real need to scale.
2. **Modular monolith** – one process, clear module boundaries, one container; the AI part as a
   second container because its dependencies (LightGBM, MLflow, LLM clients) are large and it
   runs on a different schedule.
3. **Script** – fastest start, but hard to test and to extend with new shops.

## Decision

Option 2, with a lightweight hexagonal structure:

- `domain/` – models and rules (hit rule, state changes, cooldown) with **no I/O**, so it can be
  tested with plain unit tests and an injectable clock (REQ-202).
- `adapters/` – shops, storage, notifiers behind small interfaces (ports). New shops are one module
  each and register in an in-code registry; Python entry points are prepared for external ones.
- An in-process event bus connects them (REQ-144).

## Consequences

- One image, one Compose service, one log stream – simple to run.
- Module boundaries are a convention, not enforced by the network; reviews have to keep the domain
  free of I/O imports.
- The AI part reads the history from the database (or an export) and never calls into the monitor.
