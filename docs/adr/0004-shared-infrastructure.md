# 0004 – Shared infrastructure in heimserver, system alerts via MQTT → Home Assistant

- **Status:** accepted
- **Date:** 2026-12-09
- **Refs:** REQ-079, REQ-087, REQ-108, REQ-134, REQ-144, REQ-150, REQ-162, REQ-163, REQ-203

## Context

ArkRaider runs on the same mini PC as the `heimserver` stack, which already runs Mosquitto (MQTT)
and Home Assistant with push notifications to the phone, and plans Tailscale, backups and Grafana.
The original requirements planned a separate ntfy channel for system alerts and ArkRaider's own
Loki, Grafana, backup and Ansible setup.

## Options

**Where shared infrastructure lives**

1. **In ArkRaider** – everything visible in one repo, but duplicated work and two monitoring
   stacks on one small server.
2. **In heimserver** – built once and used by all projects (AquaPilot, ArkRaider, …); ArkRaider
   only exposes `/health`, `/metrics`, a backup target and a Home Assistant package.

**Channel for system alerts** (adapter paused, parser broken, too many failures)

1. ntfy.sh (public) – no operation needed, but one more app and the topic name is the only secret.
2. Self-hosted ntfy – full control, one more service to run.
3. **MQTT → Home Assistant** – uses what is already running; the same broker later drives the
   Arduino notifier (M5).
4. A second Telegram chat – no extra infrastructure, but mixes system noise into the alert app.

## Decision

Shared infrastructure option 2 and alert channel option 3.

- ArkRaider publishes system alerts to `arkraider/ops/<severity>` on the heimserver Mosquitto,
  with its own MQTT user and ACL.
- ArkRaider ships a Home Assistant package in `infra/ha/packages/arkraider.yaml`; it is copied into
  heimserver with its source commit noted, the same pattern as AquaPilot (heimserver ADR-0002).
- Until the MQTT notifier exists (M1b), system alerts go to Telegram with an `[OPS]` prefix.

## Consequences

- ntfy is dropped from the requirements.
- ArkRaider depends on heimserver for backup target, Tailscale and Grafana; the roadmap lists
  these dependencies with their status.
- If heimserver's backup is not ready for M1a, the nightly SQLite dump goes to a local volume first.
- The ArkRaider repo shows less infrastructure code on its own; the README links to heimserver.
