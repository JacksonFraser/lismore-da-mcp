#!/usr/bin/env python3
"""List what this server says that is due to be looked at again. ROADMAP.md R6.

`verify_against_council.py` notices when a document it holds changes. It cannot
notice a figure that came from a notice, a draft, a web page or a count, or a law
nobody has fetched again. Each of those is in DATED_FACTS with a day to look again.

    python scripts/check_dated_facts.py              # exit 1 if anything is due
    python scripts/check_dated_facts.py --markdown   # the due ones, as an issue body

Run with the document check every quarter (.github/workflows/verify-against-council.yml).
Needs nothing but the standard library.
"""

import argparse
import sys
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class DatedFact:
    what: str
    # Where the figure is, as "module:NAME" or "module:NAME.key", and what it holds.
    # tests/test_dated_facts.py compares them, so changing one means coming here.
    # None for something that is not a value in data/.
    held_at: str | None
    holds: object
    as_of: date
    look_again: date
    how: str


DATED_FACTS = [
    DatedFact(
        "Council's fees and charges, and the statutory DA fee scale",
        "fees:DA_FEE_SCHEDULE_YEAR", "2026-27", date(2026, 7, 1), date(2027, 7, 15),
        "CLAUDE.md, 'The July ritual'."),
    DatedFact(
        "Rous County Council's bulk water charge per ET, which came from a draft",
        "contributions:ROUS_BULK_WATER_CHARGE.per_ET", 10990, date(2026, 4, 15), date(2027, 2, 1),
        "Find the adopted 2026/27 Statement of Revenue Policy on rous.nsw.gov.au, or ask Rous. "
        "Then update the figure, its status and the extract in documents/fees/."),
    DatedFact(
        "The index factor on Council's Section 64 rates",
        "contributions:SECTION_64_INDEX_SEEN.factor", 1.2875, date(2025, 10, 8), date(2027, 2, 1),
        "Read a Notice of Determination issued since July with a Section 64 table: "
        "scripts/validate_against_tracker.py harvest, then fetch."),
    DatedFact(
        "Council Policy 11.3.3, which can waive contributions",
        "contributions:CONTRIBUTION_DISCOUNT_POLICY.adopted", "8 September 2026 (version 4.0)",
        date(2026, 12, 22), date(2027, 8, 1),
        "Check the version on Council's policy page. It has changed three times since 2022."),
    DatedFact(
        "How long business DAs take",
        "timing:OBSERVED_TURNAROUND.median_days", 62, date(2026, 9, 27), date(2027, 5, 1),
        "scripts/validate_against_tracker.py harvest, and keep the DA numbers and dates this time."),
    DatedFact(
        "Conditions Council has put on real consents",
        "observed:OBSERVED_CONDITIONS.flood_evacuation_plan.out_of", 15, date(2026, 9, 27),
        date(2027, 5, 1),
        "The same harvest: read the new notices and recount."),
    DatedFact(
        "What Council has decided at each site, read off its DA Tracker",
        "site_history:READ_ON", "2026-12-22", date(2026, 12, 22), date(2027, 5, 1),
        "scripts/build_site_history.py harvest, then build. It reads the same tracker as the two above."),
    DatedFact(
        "Which noise conditions still work at a licensed venue",
        None, None, date(2026, 9, 7), date(2027, 5, 1),
        "Read the NSW Government page named in "
        "documents/business/nsw-licensed-venue-sound-rules-summary.txt."),
    DatedFact(
        "The Section 7.11 rates, which are the plan's and not indexed",
        "contributions:PLAN_BASE_QUARTER", "December 2023", date(2024, 7, 1), date(2027, 8, 1),
        "Check whether Council has amended the 2024-2041 plan. It can change the rates without a "
        "new plan (section 2.6)."),
    DatedFact(
        "The text of the Lismore LEP 2012",
        None, None, date(2026, 7, 27), date(2027, 2, 1),
        "scripts/fetch_lep_full.py, then the LEP audits. Nothing else notices an amendment."),
    DatedFact(
        "The text of the EP&A Regulation 2021",
        None, None, date(2026, 8, 6), date(2027, 2, 1),
        "scripts/fetch_epa_regulation.py, then audit_timing.py and audit_readiness.py."),
    DatedFact(
        "The package versions in constraints.txt",
        None, None, date(2026, 12, 22), date(2027, 2, 1),
        "The file says how. A pin also holds back security fixes."),
]


def due(today: date | None = None) -> list[DatedFact]:
    """What to look at again, longest overdue first."""
    today = today or date.today()
    return sorted((f for f in DATED_FACTS if f.look_again <= today), key=lambda f: f.look_again)


def markdown(facts: list[DatedFact]) -> str:
    lines = ["These are due to be looked at again. Nothing says they are wrong, only that nobody has "
             "checked since the date given. Update the figure if it moved, and the dates in "
             "`scripts/check_dated_facts.py` either way.", ""]
    lines += [f"- [ ] **{f.what}** (as of {f.as_of:%-d %B %Y}). {f.how}" for f in facts]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--today", type=date.fromisoformat, help="pretend it is this day")
    args = parser.parse_args()

    facts = due(args.today)
    if args.markdown:
        print(markdown(facts), end="")
    elif not facts:
        print(f"Nothing due. {len(DATED_FACTS)} dated facts.")
    else:
        for fact in facts:
            print(f"DUE {fact.look_again}  {fact.what}\n    {fact.how}")
    return 1 if facts else 0


if __name__ == "__main__":
    sys.exit(main())
