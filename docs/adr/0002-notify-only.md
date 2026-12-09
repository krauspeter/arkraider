# 0002 – Notify only: no auto-checkout, no bypassing of bot protection

- **Status:** accepted
- **Date:** 2026-12-09
- **Refs:** REQ-008, REQ-050, REQ-099, REQ-177, REQ-181, REQ-183

## Context

Tools in this space often go further than notifying: they add items to the cart, check out
automatically, solve CAPTCHAs, skip waiting queues and rotate proxies. That is exactly what makes
hardware launches unfair for people buying for themselves, it violates most shops' terms, and it
would make this repo something no employer wants to see.

## Options

1. **Full bot** – fastest possible purchase; unfair, against shop terms, legally and ethically
   questionable.
2. **Notify, and help the human be fast** – alert within seconds, direct link, prepared shop
   accounts and per-shop checklists; the purchase itself is manual.

## Decision

Option 2. ArkRaider contains **no** code that adds to a cart, checks out, solves CAPTCHAs, skips
queues or hides its identity. If a shop shows bot protection, the adapter pauses, raises a system
alert and resumes more slowly – it never tries to get around it. A waiting queue is treated as a
*signal* that a drop is happening, not as an obstacle.

## Consequences

- Some drops will be missed because a human is slower than a bot. That is accepted.
- Pull requests that add checkout automation, CAPTCHA solving or proxy rotation are rejected
  (CONTRIBUTING.md).
- Because there is no checkout code, no payment data or addresses are ever needed (REQ-183).
