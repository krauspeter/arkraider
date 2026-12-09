# Security policy

## Supported versions

Only the latest release on `main` is supported.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's
[private vulnerability reporting](https://github.com/krauspeter/arkraider/security/advisories/new)
instead. You can expect a first answer within a week.

## Design rules that keep ArkRaider safe

- **No secrets in the repo.** Tokens live in `.env` locally and in Docker secrets on the server;
  only `.env.example` is committed. gitleaks runs in pre-commit, GitHub secret scanning on every
  push.
- **No personal data.** Addresses and payment data are never stored – they stay in the shop
  accounts.
- **No exposure to the internet.** Health and metrics endpoints are bound to the LAN; remote
  access only via VPN.
- **No purchases.** ArkRaider has no checkout code, so a compromised instance cannot buy
  anything.
