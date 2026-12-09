"""The watchlist file (REQ-055, REQ-056, REQ-062, REQ-065).

The file is validated strictly when it is loaded: unknown keys (typos), missing
fields and wrong values are reported together, each with the entry it belongs to,
so a broken watchlist never starts a half-working monitor.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from arkraider.domain.models import WatchEntry


class Watchlist(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    version: Literal[1] = 1
    entries: list[WatchEntry] = Field(min_length=1)

    @field_validator("entries")
    @classmethod
    def _ids_are_unique(cls, entries: list[WatchEntry]) -> list[WatchEntry]:
        counts = Counter(entry.id for entry in entries)
        duplicates = sorted(entry_id for entry_id, n in counts.items() if n > 1)
        if duplicates:
            msg = f"duplicate entry ids: {', '.join(duplicates)}"
            raise ValueError(msg)
        return entries

    def active(self, now: datetime) -> list[WatchEntry]:
        return [entry for entry in self.entries if entry.is_active(now)]


class WatchlistError(Exception):
    """The watchlist could not be loaded; `problems` lists every reason."""

    def __init__(self, path: Path, problems: Sequence[str]) -> None:
        self.path = path
        self.problems = list(problems)
        super().__init__(str(self))

    def __str__(self) -> str:
        lines = [f"{self.path}: invalid watchlist"]
        lines += [f"  - {problem}" for problem in self.problems]
        return "\n".join(lines)


class _DecimalLoader(yaml.SafeLoader):
    """Safe YAML loader that reads numbers with a decimal point as `Decimal`.

    `msrp: 899.99` would otherwise become the float 899.9900000000000091...,
    which is not a valid price with two decimal places.
    """


def _construct_decimal(loader: yaml.SafeLoader, node: yaml.Node) -> Decimal:
    value = loader.construct_scalar(node)  # type: ignore[arg-type]
    return Decimal(str(value).replace("_", ""))


_DecimalLoader.add_constructor("tag:yaml.org,2002:float", _construct_decimal)


def load_watchlist(path: Path) -> Watchlist:
    """Read and validate a watchlist file; raises `WatchlistError` with all problems."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        hint = "copy watchlist.example.yaml and adjust it"
        raise WatchlistError(path, [f"file not found - {hint}"]) from None

    try:
        data = yaml.load(text, Loader=_DecimalLoader)  # noqa: S506 - safe loader subclass
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"line {mark.line + 1}: " if mark is not None else ""
        problem = getattr(exc, "problem", None) or str(exc)
        raise WatchlistError(path, [f"{where}YAML syntax error: {problem}"]) from None

    if not isinstance(data, dict):
        raise WatchlistError(path, ["the file must contain a mapping with an 'entries' list"])

    try:
        return Watchlist.model_validate(data)
    except ValidationError as exc:
        problems = [
            _describe(err["loc"], _FRIENDLY.get(err["type"], err["msg"]), data)
            for err in exc.errors()
        ]
        raise WatchlistError(path, problems) from None


# Clearer wording for the errors people actually make when editing YAML by hand.
_FRIENDLY = {
    "extra_forbidden": "unknown key - typo?",
    "string_pattern_mismatch": "use only lowercase letters, digits and '-' (e.g. 'rtx-5080')",
}


def _describe(loc: tuple[int | str, ...], msg: str, data: dict[str, Any]) -> str:
    """Turn a pydantic error location into 'entry 'rtx-5080': shops.alternate: ...'."""
    msg = msg.removeprefix("Value error, ")
    prefix = ""
    if len(loc) >= 2 and loc[0] == "entries" and isinstance(loc[1], int):
        prefix = f"entry {_entry_label(data, loc[1])}"
        loc = loc[2:]

    parts: list[str] = []
    for item in loc:
        if isinstance(item, int) and parts:
            parts[-1] += f"[{item}]"
        else:
            parts.append(str(item))
    field = ".".join(parts)

    location = ": ".join(p for p in (prefix, field) if p)
    return f"{location}: {msg}" if location else msg


def _entry_label(data: dict[str, Any], index: int) -> str:
    entries = data.get("entries")
    if isinstance(entries, list) and index < len(entries) and isinstance(entries[index], dict):
        entry_id = entries[index].get("id")
        if entry_id:
            return f"'{entry_id}'"
    return f"#{index + 1}"
