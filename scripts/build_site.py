#!/usr/bin/env python3
"""Build the website: `site/template.html` with the app's own answers put in.

    PYTHONPATH=src python scripts/build_site.py           # write site/index.html
    PYTHONPATH=src python scripts/build_site.py --check   # exit 1 if it is out of date

The page shows what people can ask and what comes back. Every answer on it is asked of the
tools here and quoted, never written by hand: `Answer.quote` refuses words the tool did not
say. What is ours is the question, the headings and what a figure is a figure of. When a tool
changes what it says, tests/test_site.py fails until this has been run again.

Nothing here uses the network. `site/sample-brief.pdf` (and the picture of it) is not built
here: it is what the live server gave for a cafe at 135 Keen Street, Lismore. To replace it,
ask prepare_prelodgement_brief for the same thing with format "pdf".
"""

import argparse
import asyncio
import json
import os
import re
import sys
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from unittest.mock import patch

from lismore_da_mcp.data.fees import DA_FEE_SCHEDULE_YEAR
from lismore_da_mcp.data.site_history import READ_ON
from lismore_da_mcp.server import call_tool
from lismore_da_mcp.site_history import long_date

SITE = Path(__file__).resolve().parent.parent / "site"


def _flat(text: str) -> str:
    return " ".join(text.split())


def _strings(value) -> list[str]:
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return [_flat(str(value))]


class Answer:
    """What a tool said, and the only way to quote it."""

    def __init__(self, tool: str, **arguments):
        # The samples give the zone themselves, so the page never depends on a map service.
        with patch.dict(os.environ, LISMORE_ADDRESS_LOOKUP="off"):
            text = asyncio.run(call_tool(tool, arguments))[0].text
        try:
            self.data = json.loads(text)
        except ValueError:
            self.data = text
        if isinstance(self.data, dict) and "error" in self.data:
            raise ValueError(f"{tool} refused the sample: {self.data['error']}")
        self._said = _strings(self.data)

    def quote(self, text: str, *sentences: int) -> str:
        """`text` as the tool said it, or only the numbered sentences of it, from 0."""
        text = _flat(text)
        parts = [text]
        if sentences:
            each = re.split(r"(?<=[.?!]) (?=[A-Z'])", text)
            parts = [each[n] for n in sentences]
        for part in parts:
            if not any(part in said for said in self._said):
                raise ValueError(f"not something the tool said: {part!r}")
        return " ".join(parts)


@dataclass
class Sample:
    slug: str
    ask: str
    # (label, text or list of texts): the label is ours, the text is the tool's.
    says: list[tuple[str, str | list[str]]]
    # (figure, what it is a figure of): the figure is the tool's.
    figures: list[tuple[str, str]] = field(default_factory=list)


def _money(amount: float) -> str:
    return f"${amount:,.0f}"


def _lease() -> Sample:
    a = Answer("prepare_prelodgement_brief", proposed_use="cafe", zone_code="E2",
               property_address="135 Keen Street, Lismore", weekly_rent=800)
    section = a.data.split("BEFORE YOU SIGN A LEASE")[1].split("1. THE PROPOSAL")[0]
    points = dict(_flat(p).strip(" -").split(": ", 1) for p in section.split("•")[1:])
    return Sample(
        "lease", "I want to open a cafe at 135 Keen Street, Lismore. The rent is $800 a week. "
                 "What should I know before I sign the lease?",
        [("Is the use allowed there?", a.quote(points["Is the use allowed there"])),
         ("Do you need a DA?", a.quote(points["Do you need a DA"], 0, 1)),
         ("Rent while you wait", a.quote(points["Rent while you wait"], 0, 1)),
         ("Council's contribution", a.quote(points["Council's contribution"])),
         ("The building", a.quote(points["The building"])),
         ("What to ask the landlord for", a.quote(points["What to ask the landlord for"]))])


def _industrial() -> Sample:
    a = Answer("check_permissibility", land_use="cafe", zone_code="E4")
    return Sample(
        "zone", "Can I put a cafe in an industrial unit?",
        [("Under the zoning", a.quote(a.data["detail"])),
         ("Before you give up on it", a.quote(a.data["scope_of_this_answer"], 2, 3))])


def _cost() -> Sample:
    a = Answer("calculate_da_fees", development_type="cafe", development_cost=50_000,
               gross_floor_area_m2=80, existing_use="office")
    contribution = a.data["parts"]["section_7_11_contributions"]
    return Sample(
        "cost", "What will Council charge me to turn an 80m² office into a cafe, with $50,000 of work?",
        [("The contribution might be nothing", a.quote(a.data["contribution_discount_policy"]["ask"], 0, 1)),
         ("Credit for the old office", a.quote(contribution["existing_development_allowance"]["what_you_must_do"])),
         ("Before you sign", a.quote(a.data["caveat"]))],
        [(_money(a.data["budget_at_least"]), "to lodge the DA"),
         (_money(contribution["net_contribution"]["urban"]), "contribution to Council, at the urban rate")])


def _parking() -> Sample:
    a = Answer("get_parking_rates", development_type="cafe", floor_area_sqm=80, seats=40, num_employees=6)
    which = a.data["which_rate_applies"]
    inside, outside = (a.quote(which[k]).split(" ")[0] for k in ("inside_the_cbd", "outside_the_cbd"))
    return Sample(
        "parking", "How many parking spaces does an 80m² cafe need, with 40 seats and 6 staff?",
        [("Which one is yours?", a.quote(which["unresolved"], 0)),
         ("Where the line is", a.quote(which["how_to_settle_it"], 0)),
         ("How sure is the higher one?", a.quote(a.data["what_to_check"], 0, 2)),
         ("Where it comes from", a.quote(a.data["source"]))],
        [(inside, "spaces inside the Lismore CBD"), (outside, "spaces anywhere else")])


def _others() -> Sample:
    a = Answer("find_precedents", proposed_use="cafe")
    cafes = a.data["what_happened"][0]
    asked = cafes["what_council_asked_of_them"]
    return Sample(
        "others", "How have other cafes gone with Council?",
        [("What happened", a.quote(cafes["in_short"])),
         *((f"{c['condition']}, on {a.quote(c['on'])}", a.quote(c["do"]))
           for c in asked["on_most_of_them"] if c["condition"] in ("Food premises", "Trade waste", "Hours of operation")),
         ("How to read it", a.quote(a.data["how_to_use_it"][0], 1))])


def _wait() -> Sample:
    a = Answer("get_assessment_timeline", weekly_rent=800)
    rent = a.data["rent_while_you_wait"]
    middle, slow = rent["a_middling_wait"], rent["a_slow_one"]
    return Sample(
        "wait", "How long will Council take, and what is that in rent at $800 a week?",
        [("In short", a.quote(rent["in_short"])),
         ("On top of that", a.quote(rent["what_it_leaves_out"])),
         ("What you can do about it",
          a.quote(a.data["how_long_business_das_have_taken"]["what_the_slow_ones_shared"]["note"], 1))],
        [(f"{middle['days']} days", f"the middle one, about {_money(middle['rent'])} in rent"),
         (f"{slow['days']} days", f"a slow one, about {_money(slow['rent'])}")])


def _signs() -> Sample:
    awning = Answer("get_signage_requirements", sign_type="under awning")
    frame = Answer("get_signage_requirements", sign_type="A-frame")
    need = awning.data["do_you_need_an_application"]
    return Sample(
        "signs", "Can I hang a sign under my awning, and put an A-frame on the footpath?",
        [("Under the awning", f"{awning.quote(need['label'])}. {awning.quote(need['meaning'], 0)}"),
         ("How big", awning.quote(awning.data["size"]["standard"])),
         ("The A-frame", f"{frame.quote(frame.data['do_you_need_an_application']['label'])}. "
                         f"{frame.quote(frame.data['road_reserve']['consequence'], 0)}")])


def _approvals() -> Sample:
    a = Answer("get_other_approvals", proposed_use="cafe")
    waste = next(x for x in a.data["approvals"] if x["approval"].startswith("Liquid Trade Waste"))
    return Sample(
        "approvals", "Once I have the DA, what else does a cafe need before it opens?",
        [*((a.quote(when).split(" — ")[0].rstrip("."), [a.quote(n) for n in names])
           for when, names in a.data["when_each_one_happens"].items()),
         ("The one that surprises people", a.quote(waste["watch_out_for"], 0, 1))])


def _flood() -> Sample:
    a = Answer("get_flood_requirements", development_type="commercial", is_change_of_use=True)
    why = a.data["why_not_established"]
    return Sample(
        "flood", "Is my shop going to have a flood problem?",
        [("What it can't tell you", a.quote(a.data["automated_mapping"])),
         ("Who can", a.quote(why["how_to_settle"][1])),
         ("What to ask for", a.quote(why["how_to_settle"][0])),
         ("What the level is", a.quote(a.data["flood_planning_level"]["how_calculated"]))])


SAMPLES = (_lease, _industrial, _cost, _parking, _others, _wait, _signs, _approvals, _flood)


def _html(sample: Sample, is_open: bool) -> str:
    figures = "".join(f"<div><b>{escape(n)}</b> {escape(of)}</div>" for n, of in sample.figures)
    rows = ""
    for label, said in sample.says:
        body = (f"<p>{escape(said)}</p>" if isinstance(said, str)
                else "<ul>" + "".join(f"<li>{escape(s)}</li>" for s in said) + "</ul>")
        rows += f"\n<h3>{escape(label)}</h3>\n{body}"
    return (f'<details name="sample" id="{sample.slug}"{" open" if is_open else ""}>\n'
            f"<summary>{escape(sample.ask)}</summary>\n<div class=\"answer\">"
            + (f'\n<div class="figures">{figures}</div>' if figures else "") + f"{rows}\n</div>\n</details>")


def build() -> str:
    page = (SITE / "template.html").read_text(encoding="utf-8")
    fill = {
        "SAMPLES": "\n".join(_html(make(), n == 0) for n, make in enumerate(SAMPLES)),
        "FEES_YEAR": DA_FEE_SCHEDULE_YEAR,
        "READ_ON": long_date(READ_ON),
    }
    for name, value in fill.items():
        if f"[[{name}]]" not in page:
            raise ValueError(f"site/template.html has no [[{name}]]")
        page = page.replace(f"[[{name}]]", value)
    return page


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if out of date")
    args = parser.parse_args()
    built, page = build(), SITE / "index.html"
    if args.check:
        if not page.exists() or page.read_text(encoding="utf-8") != built:
            print("site/index.html is out of date. Run: PYTHONPATH=src python scripts/build_site.py")
            return 1
        return 0
    page.write_text(built, encoding="utf-8")
    print(f"wrote {page} ({len(built):,} characters)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
