"""What goes stale has a day to be looked at again. ROADMAP.md R6."""

import importlib
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from check_dated_facts import DATED_FACTS, due, markdown  # noqa: E402

HELD = [f for f in DATED_FACTS if f.held_at]
WORKFLOW = (ROOT / ".github/workflows/verify-against-council.yml").read_text()


@pytest.mark.parametrize("fact", HELD, ids=lambda f: f.held_at)
def test_the_register_is_about_the_figure_we_hold(fact):
    """Fails when a figure is changed without its dates: update both."""
    module, path = fact.held_at.split(":")
    name, *keys = path.split(".")
    value = getattr(importlib.import_module(f"lismore_da_mcp.data.{module}"), name)
    for key in keys:
        value = value[key]
    assert value == fact.holds


@pytest.mark.parametrize("fact", DATED_FACTS, ids=lambda f: f.what)
def test_each_has_a_day_after_it_was_read_and_a_way_to_check(fact):
    assert fact.as_of < fact.look_again
    assert fact.how


def test_every_script_it_names_exists():
    import re
    named = {n for f in DATED_FACTS for n in re.findall(r"(?:scripts/)?(\w+\.py)", f.how)}
    assert named
    assert [n for n in named if not (ROOT / "scripts" / n).exists()] == []


def test_due_is_by_date_and_longest_overdue_first():
    assert due(date(2026, 12, 22)) == []
    later = due(date(2027, 5, 3))
    assert [f.look_again for f in later] == sorted(f.look_again for f in later)
    assert any("Rous" in f.what for f in later)
    assert not any("fees and charges" in f.what for f in later)


def test_the_issue_says_nobody_has_checked_not_that_it_is_wrong():
    body = markdown(due(date(2027, 8, 3)))
    assert body.count("- [ ] ") == len(due(date(2027, 8, 3)))
    assert "Nothing says they are wrong" in body


def test_it_runs_on_the_schedule():
    assert "scripts/check_dated_facts.py --markdown" in WORKFLOW
