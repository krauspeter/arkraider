"""HTML snapshots on parser errors (REQ-053).

A page that broke the parser is saved under `<data_dir>/snapshots/<shop>/` so the
cause can be inspected and the page turned into a new test fixture (trimmed first -
see tests/fixtures/README.md). Snapshots are runtime data and git-ignored.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

_UNSAFE = re.compile(r"[^a-z0-9-]+")


def save_snapshot(directory: Path, shop: str, label: str, html: str, now: datetime) -> Path:
    """Write `html` to `directory/shop/<UTC timestamp>-<label>.html` and return the path."""
    safe_label = _UNSAFE.sub("-", label.casefold()).strip("-")[:60] or "page"
    folder = directory / _UNSAFE.sub("-", shop.casefold())
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{now.astimezone(UTC):%Y%m%dT%H%M%SZ}-{safe_label}.html"
    path.write_text(html, encoding="utf-8")
    return path
