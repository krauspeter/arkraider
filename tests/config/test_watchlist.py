from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from arkraider.config import WatchlistError, load_watchlist
from arkraider.domain.models import Priority
from tests.domain.factories import NOW

REPO_ROOT = Path(__file__).resolve().parents[2]

VALID = """\
version: 1
entries:
  - id: ps5-pro
    name: PlayStation 5 Pro
    msrp: 899.99
    priority: high
    shops:
      alternate:
        category_urls: [https://www.alternate.de/Gaming/PS5-Pro]
        exclude: [Bundle]
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "watchlist.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def problems_for(tmp_path: Path, text: str) -> list[str]:
    with pytest.raises(WatchlistError) as caught:
        load_watchlist(write(tmp_path, text))
    return caught.value.problems


def test_example_watchlist_in_the_repo_is_valid() -> None:
    watchlist = load_watchlist(REPO_ROOT / "watchlist.example.yaml")

    assert [e.id for e in watchlist.entries] == ["rtx-5090", "rtx-5080", "ps5-pro", "switch-2"]


def test_valid_watchlist_is_loaded(tmp_path: Path) -> None:
    entry = load_watchlist(write(tmp_path, VALID)).entries[0]

    assert entry.priority is Priority.HIGH
    assert entry.shops["alternate"].exclude == ["Bundle"]


def test_prices_are_read_exactly_not_as_float(tmp_path: Path) -> None:
    entry = load_watchlist(write(tmp_path, VALID)).entries[0]

    assert entry.msrp == Decimal("899.99")


def test_missing_file_explains_what_to_do(tmp_path: Path) -> None:
    with pytest.raises(WatchlistError, match=r"file not found - copy watchlist\.example\.yaml"):
        load_watchlist(tmp_path / "missing.yaml")


def test_yaml_syntax_error_reports_the_line(tmp_path: Path) -> None:
    problems = problems_for(tmp_path, "entries:\n  - id: [unclosed\n")

    assert problems[0].startswith("line 3: YAML syntax error")


@pytest.mark.parametrize("text", ["", "- just\n- a list\n"])
def test_top_level_must_be_a_mapping(tmp_path: Path, text: str) -> None:
    assert problems_for(tmp_path, text) == [
        "the file must contain a mapping with an 'entries' list"
    ]


def test_all_problems_are_reported_with_their_entry(tmp_path: Path) -> None:
    text = """\
entries:
  - id: rtx-5080
    name: RTX 5080
    msrp: 1169.999
    priorty: high
    shops: {}
  - name: no id
    msrp: 1
    shops:
      alternate:
        category_urls: [not-a-url]
"""
    assert problems_for(tmp_path, text) == [
        "entry 'rtx-5080': msrp: Decimal input should have no more than 2 decimal places",
        "entry 'rtx-5080': shops: Dictionary should have at least 1 item after validation, not 0",
        "entry 'rtx-5080': priorty: unknown key - typo?",
        "entry #2: id: Field required",
        "entry #2: shops.alternate.category_urls[0]: "
        "Input should be a valid URL, relative URL without a base",
    ]


def test_invalid_id_gets_a_readable_hint(tmp_path: Path) -> None:
    problems = problems_for(tmp_path, VALID.replace("id: ps5-pro", "id: PS5 Pro"))

    assert problems == [
        "entry 'PS5 Pro': id: use only lowercase letters, digits and '-' (e.g. 'rtx-5080')"
    ]


def test_entry_level_rule_violations_are_reported(tmp_path: Path) -> None:
    text = VALID.replace(
        "    priority: high\n",
        "    priority: high\n"
        "    active_from: 2027-01-02T00:00:00+01:00\n"
        "    expires_at: 2027-01-01T00:00:00+01:00\n",
    )

    assert problems_for(tmp_path, text) == [
        "entry 'ps5-pro': active_from must be before expires_at"
    ]


def test_naive_timestamps_are_rejected(tmp_path: Path) -> None:
    text = VALID.replace("    priority: high\n", "    expires_at: 2027-01-01 12:00:00\n")

    assert problems_for(tmp_path, text) == [
        "entry 'ps5-pro': expires_at: timestamp must be timezone-aware"
    ]


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    entry = VALID.split("entries:\n", 1)[1]
    text = f"entries:\n{entry}{entry}"

    assert problems_for(tmp_path, text) == ["entries: duplicate entry ids: ps5-pro"]


def test_at_least_one_entry_is_required(tmp_path: Path) -> None:
    assert problems_for(tmp_path, "entries: []\n") == [
        "entries: List should have at least 1 item after validation, not 0"
    ]


def test_unsupported_version_is_rejected(tmp_path: Path) -> None:
    problems = problems_for(tmp_path, VALID.replace("version: 1", "version: 2"))

    assert problems == ["version: Input should be 1"]


def test_active_entries_respect_their_window(tmp_path: Path) -> None:
    text = VALID.replace("    priority: high\n", "    expires_at: 2026-12-09T10:00:00+00:00\n")
    watchlist = load_watchlist(write(tmp_path, text))

    assert watchlist.active(NOW - timedelta(minutes=1)) == watchlist.entries
    assert watchlist.active(NOW) == []
