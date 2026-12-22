"""What goes on the one-page printed brief. `brief_page.py` draws it. ROADMAP.md A5.

The long brief is for reading at a desk; this is for a counter and a fifteen-minute
session. It keeps what the person carrying it will use there: the proposal, the
questions with room to write, and the money. Anything the page leaves out is counted
on the page, so nobody takes it for the whole of the advice.

It asks for no name: a brief does not need an applicant.
"""

from lismore_da_mcp.contributions import discount_policy, estimate_contribution
from lismore_da_mcp.data.contacts import CONTACT_INFO
from lismore_da_mcp.data.fees import (
    DA_FEE_SCHEDULE_YEAR,
    IT_SERVICE_CHARGE_RATE,
    NOTIFICATION_FEES,
    schedule_status,
)
from lismore_da_mcp.data.zones import ZONES
from lismore_da_mcp.fees import calculate_da_fee, section_64_rates_now
from lismore_da_mcp.landuse import NOT_A_LAND_USE, canonical_use, classify_land_use
from lismore_da_mcp.readiness import Proposal

# Five questions asked properly beat ten asked in a hurry. The rest are offered
# "if there is time" rather than dropped: the applicant chooses.
QUESTIONS_IN_THE_SESSION = 5

# What the applicant typed is printed as typed, never cut, so it has to be short
# enough to print. The worst case at these lengths still fits one page (a test).
PRINTABLE_LENGTH = {"proposed_use": 80, "existing_use": 80, "property_address": 120}

# Costs of works to show the lodgement fee at, since the brief does not take one.
EXAMPLE_COSTS = (50_000, 150_000)

_BLANK = "________"


def too_long_to_print(p: Proposal) -> dict[str, int]:
    """The arguments that are too long for the page, with the length each may be."""
    return {name: limit for name, limit in PRINTABLE_LENGTH.items() if len(getattr(p, name)) > limit}


def sheet(p: Proposal, questions: list[dict]) -> dict:
    """Everything printed, as text. `questions` is `readiness.open_questions` for `p`."""
    first, more = questions[:QUESTIONS_IN_THE_SESSION], questions[QUESTIONS_IN_THE_SESSION:]
    numbers = {q["key"]: n for n, q in enumerate(first, start=1)}
    duty = CONTACT_INFO["duty_planner"]
    also = [_on_paper(q, p) for q in more]
    if p.is_venue:
        # An acoustic report is paid for before lodging, so this cannot wait for
        # a request for information.
        also.insert(0, "Which noise criteria must the acoustic report meet? Ask for it in writing.")
    return {
        "title": "Questions for Council's Duty Planner",
        "where": f"{duty['service']}, {duty['days']} {duty['time']}, {duty['location']}. "
                 f"{duty['appointment']}. Council: {CONTACT_INFO['phone']}",
        "proposal": _proposal_rows(p),
        "ask_first": _ask_first(p),
        "questions": [{"ask": _on_paper(q, p), "cost": q["cost_if_unresolved"]} for q in first],
        "also": also,
        "charges_known": charges_known(p, numbers),
        "charges_unknown": charges_unknown(numbers),
        "foot": [
            f"Prepared with the Lismore DA assistant, an independent tool. Not made, reviewed or "
            f"endorsed by {CONTACT_INFO['council']}.",
            "Guidance only: Council decides, and what is said at a Duty Planner session does not "
            "bind it.",
        ],
    }


def _on_paper(question: dict, p: Proposal) -> str:
    """The question as the applicant would say it, with what they told us filled in."""
    return question.get("on_paper", question["ask_it_as"]).format(
        existing=p.existing_use or _BLANK, proposed=p.proposed_use or _BLANK, blank=_BLANK)


def _proposal_rows(p: Proposal) -> list[tuple[str, str]]:
    use = p.proposed_use
    if p.existing_use:
        use = f"{use} (now: {p.existing_use})"
    if p.floor_area_sqm:
        use += f", {p.floor_area_sqm:g}m²"
    states = [f"{name}: {_mapped(value)}" for name, value in
              (("Heritage", p.heritage), ("Bushfire", p.bushfire))]
    # No "no" for flood: the state map holds nothing for this council.
    flood = "Flood: yes" if p.flood else "Flood: ask Council, the State map has no data for Lismore"
    return [
        ("Site", p.property_address or _BLANK * 4),
        ("Proposal", use),
        ("Zone", _zone(p)),
        ("Mapped", ". ".join([flood, *states]) + "."),
    ]


def _mapped(value: bool | None) -> str:
    return "yes" if value else ("not at this point" if value is False else "not checked")


def table_reading(p: Proposal) -> dict | None:
    """The land use table's answer for this use, or None where it was not asked."""
    zone = ZONES.get(p.zone_code.upper())
    if not zone or canonical_use(p.proposed_use) in {canonical_use(t) for t in NOT_A_LAND_USE}:
        return None
    return classify_land_use(p.proposed_use, zone, p.zone_code.upper())


def _zone(p: Proposal) -> str:
    if not p.zone_code:
        return "Not known, so whether the use is allowed there has not been checked"
    reading = table_reading(p)
    if not reading or reading["permissible"] is None:
        return f"{p.zone_code}. Whether the use is allowed there is not settled"
    if reading["permissible"] is False:
        return f"{p.zone_code}. The LEP 2012 land use table prohibits this use"
    how = "without consent" if reading["category"] == "permitted_without_consent" else "with consent"
    return f"{p.zone_code}. The LEP 2012 land use table permits this use {how}"


def _ask_first(p: Proposal) -> str | None:
    """The one question that comes before the rest: can the use operate there at all."""
    if not p.zone_code:
        return "What zone is this address in, and is this use allowed there?"
    reading = table_reading(p)
    if reading and reading["permissible"] is True:
        return None
    if reading and reading["permissible"] is False:
        return (f"The LEP land use table prohibits this use in {p.zone_code}. Does a State policy "
                "(SEPP) or an existing use right allow it here?")
    return (f"Which defined land use term does Council put this under, and is it allowed in "
            f"{p.zone_code}?")


def _money(amount: float) -> str:
    return f"${amount:,.0f}"


def _see(numbers: dict, key: str) -> str:
    return f" (question {numbers[key]})" if key in numbers else ""


def charges_known(p: Proposal, numbers: dict) -> list[tuple[str, str]]:
    fees = [(cost, calculate_da_fee(cost)["estimated_fee"] + cost * IT_SERVICE_CHARGE_RATE)
            for cost in EXAMPLE_COSTS]
    lodgement = " or ".join(f"{_money(fee)} on {_money(cost)} of works" for cost, fee in fees)
    if p.takes_over_existing_premises:
        flat = calculate_da_fee(0, involves_building_work=False)["estimated_fee"]
        lodgement = f"{_money(flat)} with no building work, {lodgement}"
    year = f"{DA_FEE_SCHEDULE_YEAR} fees"
    if schedule_status():
        year += ", OUT OF DATE: ask for the current ones"
    return [
        ("DA lodgement", f"{lodgement} ({year})."),
        ("If neighbours are notified",
         f"{_money(min(NOTIFICATION_FEES.values()))} to {_money(max(NOTIFICATION_FEES.values()))} "
         "more."),
        ("Section 7.11 contribution", _contribution(p, numbers)),
    ]


def _span(by_catchment: dict, stated: str) -> str:
    """One figure per catchment, as the range from the cheapest to the dearest.

    `stated` narrows it. "Rural" is enough to: the two rural catchments may differ, so
    it still gives a range where they do.
    """
    kind = stated.lower().split("_")[0]
    by_catchment = {k: v for k, v in by_catchment.items() if k.split("_")[0] == kind} or by_catchment
    low = min(by_catchment, key=by_catchment.__getitem__)
    high = max(by_catchment, key=by_catchment.__getitem__)
    if by_catchment[low] == by_catchment[high]:
        return f"About {_money(by_catchment[low])}"
    names = [name.split("_")[0] for name in (low, high)]
    return (f"About {_money(by_catchment[low])} ({names[0]}) to {_money(by_catchment[high])} "
            f"({names[1]})")


def _contribution(p: Proposal, numbers: dict) -> str:
    counts = {"gross_floor_area_m2": p.floor_area_sqm} if p.floor_area_sqm else {}
    estimate = estimate_contribution(p.proposed_use, counts, existing_use=p.existing_use or None)
    policy = discount_policy(p.proposed_use, p.existing_use or None, counts)
    figures = estimate.get("net_contribution") if "net_contribution" in estimate \
        else estimate.get("contribution")
    if figures and not any(figures.values()):
        return "Nil, if Council accepts the existing use as lawful and the floor area does not grow."
    # A policy that may waive it is worth a line only where something is owed.
    waiver = (f" Nil if Council Policy 11.3.3 applies{_see(numbers, 'contribution_discount_policy')}."
              if policy and p.is_change_of_use else "")
    if not figures and "rate_per_unit" not in estimate:
        return f"The plan has no set rate for this use, so ask Council to work it out.{waiver}"
    if not figures:
        return f"{_span(estimate['rate_per_unit'], p.catchment)} per {estimate['charged_per'].replace('GFA', 'of floor area')}.{waiver}"
    basis = " on the increase over the existing use" if "net_contribution" in estimate else \
        ", less an allowance for any existing lawful use"
    return f"{_span(figures, p.catchment)}{basis}.{waiver}"


def charges_unknown(numbers: dict) -> list[tuple[str, str]]:
    per_et = [area["all_lines"] for area in section_64_rates_now().values()]
    return [
        ("Water and sewer charge",
         f"Section 64. Council decides how many equivalent tenements (ETs), which can be none{_see(numbers, 'section_64_charge')}. "
         f"One ET is about {_money(round(min(per_et), -3))} to {_money(round(max(per_et), -3))}, "
         "depending on the area."),
        ("After consent",
         "Construction and Occupation Certificates, inspections and the long service levy. Get "
         "quotes."),
    ]
