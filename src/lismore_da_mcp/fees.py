"""What a DA costs — the lodgement fee, and the rest of it.

The lodgement fee is a small fraction of what a business pays. See
`estimate_total_cost` below for the composition, and `data/contributions.py` for
the largest part of it.
"""

import math

from lismore_da_mcp.contributions import discount_policy, estimate_contribution
from lismore_da_mcp.data.contributions import (
    DEVELOPMENT_TYPE_RATES,
    DSP_DOLLARS,
    ROUS_BULK_WATER_CHARGE,
    SECTION_64_CHARGES,
    SECTION_64_INDEX_SEEN,
    SECTION_64_NOTES,
    SECTION_64_SEEN,
)
from lismore_da_mcp.data.fees import (
    AMENDED_PLAN_FEE_RATE,
    DA_FEE_BRACKETS,
    DA_FEE_DWELLING_THRESHOLD,
    DA_FEE_DWELLING_UNDER_100K,
    DA_FEE_NO_BUILDING_WORK,
    DA_FEE_SCHEDULE_YEAR,
    DESIGN_REVIEW_PANEL_FEE,
    DESIGNATED_DEVELOPMENT_FEE,
    INTEGRATED_DEVELOPMENT_FEE,
    IT_SERVICE_CHARGE_RATE,
    NOTIFICATION_FEES,
    PRESCRIBED_NOTICE_FEES,
    UNQUANTIFIED_CHARGES,
    schedule_status,
)


def calculate_da_fee(
    development_cost: float,
    involves_building_work: bool = True,
    is_dwelling: bool = False,
) -> dict:
    """Calculate the DA lodgement fee for an estimated cost of development.

    `involves_building_work=False` selects Schedule 4 item 2.7, the flat fee for
    development "not involving the erection of a building, the carrying out of a
    work, the subdivision of land, or the demolition of a building or work" — a
    pure change of use with no fitout. Priced off the cost brackets with a $0
    cost of works, that application was quoted $153 instead of $395.
    """
    if not involves_building_work:
        fee = DA_FEE_NO_BUILDING_WORK
        basis = (
            "EP&A Regulation Schedule 4 Part 2 Item 2.7 — development not involving the "
            "erection of a building, the carrying out of a work, the subdivision of land, "
            "or the demolition of a building or work. A flat fee, independent of cost."
        )
    elif is_dwelling and development_cost <= DA_FEE_DWELLING_THRESHOLD:
        fee = DA_FEE_DWELLING_UNDER_100K
        basis = (
            f"Council's fixed fee for a dwelling of ${DA_FEE_DWELLING_THRESHOLD:,} or "
            "less. Above that the cost brackets apply."
        )
    else:
        basis = "EP&A Regulation Schedule 4 Part 2 Item 2.1, by estimated cost of development."
        for upper, base, per_thousand, floor in DA_FEE_BRACKETS:
            if development_cost <= upper:
                # Schedule 4 charges the increment "for each $1,000, or part $1,000,
                # by which estimated cost exceeds" the bracket floor — so a partial
                # thousand is charged as a whole one. Interpolating linearly here
                # under-charged every cost that wasn't a round number of thousands.
                excess = max(0.0, development_cost - floor)
                fee = base + per_thousand * math.ceil(excess / 1000)
                break

    cost_estimate_requirement = "Applicant estimate"
    if development_cost > 100000:
        cost_estimate_requirement = "Qualified person estimate"
    if development_cost > 3000000:
        cost_estimate_requirement = "Registered Quantity Surveyor report"

    result = {
        "estimated_fee": round(fee, 2),
        "development_cost": development_cost,
        "basis": basis,
        "cost_estimate_requirement": cost_estimate_requirement,
        "fee_schedule_year": DA_FEE_SCHEDULE_YEAR,
        "note": (
            "This is the statutory DA lodgement fee only — it is not what the development "
            "will cost to approve. The parts and budget_at_least figures alongside this "
            "carry the rest."
        ),
        "currency_warning": (
            f"Calculated from the {DA_FEE_SCHEDULE_YEAR} EP&A Regulation Schedule 4 scale. "
            "Statutory fees are re-set each July — confirm against Council's current fees and "
            "charges before relying on this figure."
        ),
    }

    # A nil cost of works with building work still asserted is the shape of a
    # change of use that was priced off the wrong provision. Item 2.1 with $0
    # gives $153; Item 2.7 is a flat $395, and it is the correct one for a
    # change of use with no fitout. Said here as well as in the schema, where
    # the number is read.
    if involves_building_work and development_cost == 0:
        result["check_the_provision"] = (
            f"A nil cost of works was given and this was priced under Schedule 4 Item 2.1 at "
            f"${fee:,.2f}. If there is genuinely no building work — a pure change of use, no "
            f"fitout — the applicable provision is Item 2.7, a flat "
            f"${DA_FEE_NO_BUILDING_WORK:,.2f} independent of cost. Call again with "
            f"involves_building_work=false to price it that way. It is the higher figure, so "
            f"budgeting from this one under-quotes by "
            f"${DA_FEE_NO_BUILDING_WORK - fee:,.2f}."
        )

    # Only present when the scale is actually behind, so it means something when
    # it appears. The standing caveat above was already on every answer while
    # the scale sat two years stale, which is exactly why nobody noticed.
    stale = schedule_status()
    if stale:
        result["⚠️ FEE SCHEDULE OUT OF DATE"] = stale

    return result


def section_64_rates_now() -> dict:
    """About what one ET costs in each DSP area, all three lines, to the nearest $10.

    Lismore's 2016 rates at the factor Council was last seen to apply, plus Rous
    County Council's own charge. A rate, never a total: the ETs are Council's.
    """
    rates = {}
    for area, services in SECTION_64_CHARGES.items():
        lines = {
            f"council_{service}": round(rate * SECTION_64_INDEX_SEEN["factor"], -1)
            for service, rate in services.items() if rate is not None
        }
        if area not in ROUS_BULK_WATER_CHARGE["not_in"]:
            lines["rous_bulk_water"] = ROUS_BULK_WATER_CHARGE["per_ET"]
        rates[area] = {**lines, "all_lines": sum(lines.values())}
    return rates


def estimate_total_cost(
    development_cost: float,
    development_type: str | None = None,
    counts: dict | None = None,
    catchment: str | None = None,
    existing_use: str | None = None,
    existing_counts: dict | None = None,
    involves_building_work: bool = True,
    is_dwelling: bool = False,
    in_discount_area: bool | None = None,
) -> dict:
    """Everything Council will charge, with the parts named and the gaps stated.

    The lodgement fee is a fraction of it. For an 80m2 cafe the fee is a few
    hundred dollars and the Section 7.11 contribution is around $16,000, and a
    business that budgets the first and then meets the second is exactly the
    business "having issues with Council" this repo exists for.

    Everything quantifiable is summed into `budget_at_least`; everything that
    genuinely cannot be quantified from the documents in this repo is listed
    rather than estimated, because a made-up figure in a budget is worse than a
    named unknown.
    """
    lodgement = calculate_da_fee(development_cost, involves_building_work, is_dwelling)

    # p32: "Information & Technology Service Charge — 0.1% of estimated cost",
    # on every DA. Never mentioned in any discussion of DA fees.
    it_charge = round(development_cost * IT_SERVICE_CHARGE_RATE, 2)

    parts: dict = {
        "da_lodgement_fee": {
            "amount": lodgement["estimated_fee"],
            "basis": lodgement["basis"],
        },
        "information_technology_service_charge": {
            "amount": it_charge,
            "basis": f"{IT_SERVICE_CHARGE_RATE:.1%} of estimated cost of development, on "
                     "every DA and CDC.",
        },
        "advertising_and_notification": {
            "amounts": dict(NOTIFICATION_FEES),
            "basis": (
                "Council's Community Engagement Strategy fee, additional to the DA fee. "
                "Which tier applies is Council's call under its Community Participation "
                "Plan, so all are shown. Most business DAs that are notified at all fall "
                "in 'expected' or 'moderate'."
            ),
        },
    }

    known_total = lodgement["estimated_fee"] + it_charge
    included = ["da_lodgement_fee", "information_technology_service_charge"]
    policy = None
    contribution_counted = 0.0

    # Section 7.11 — usually the largest number on this page.
    if development_type:
        contribution = estimate_contribution(
            development_type,
            counts or {},
            catchment=catchment,
            existing_use=existing_use,
            existing_counts=existing_counts,
        )
        parts["section_7_11_contributions"] = contribution
        policy = discount_policy(development_type, existing_use, counts, existing_counts,
                                 in_discount_area)
        # A net of None is a refusal, not an absence: the allowance could not be
        # sized, and falling back to the gross with `or` would budget the whole
        # area as new — the opposite error to the $0 it replaced (ROADMAP.md T1).
        if "net_contribution" in contribution:
            payable = contribution["net_contribution"]
        else:
            payable = contribution.get("contribution")
        if policy and policy["applies"]:
            included.append("section_7_11_contributions")
            contribution["counted_as"] = 0.0
            contribution["why_it_is_counted_as_nil"] = (
                "Policy 11.3.3 exempts it — see contribution_discount_policy. The figures here "
                "are what the plan would charge without the policy."
            )
        elif payable is None and "net_contribution" in contribution:
            allowance = contribution.get("existing_development_allowance", {})
            parts["section_7_11_contributions"]["not_added_to_total"] = (
                "The previous use is the same use as the proposal and its size was not "
                f"given, so the contribution is not in budget_at_least. Supply "
                f"{allowance.get('supply', 'the previous floor area')} — it is at most "
                "the at_most figure under existing_development_allowance."
            )
        elif payable and (catchment in payable or not any(payable.values())):
            # A net of nil in every catchment needs no catchment to be counted.
            contribution_counted = payable.get(catchment, 0.0)
            known_total += contribution_counted
            included.append("section_7_11_contributions")
            # When the net is what set the total and the previous use's size was
            # assumed rather than stated, say so here, where the number is read.
            if (existing_use and existing_counts is None
                    and contribution.get("net_contribution")):
                parts["section_7_11_contributions"]["what_this_total_assumes"] = (
                    "The previous use is taken to occupy the same floor area, dwellings or "
                    "beds as the proposal, so the figure in budget_at_least is the increase "
                    "on that basis. If the proposal is larger than what it replaces, the "
                    "contribution is higher — supply existing_gross_floor_area_m2 (or "
                    "existing_dwellings / existing_beds_or_sites) to charge it on the real "
                    "increase."
                )
        elif payable:
            parts["section_7_11_contributions"]["not_added_to_total"] = (
                "The contribution differs by catchment and no catchment was given, so it "
                "is not included in budget_at_least. Add the figure for your catchment."
            )
    else:
        retail = DEVELOPMENT_TYPE_RATES["retail_premises"]["rates"]["urban"]
        parts["section_7_11_contributions"] = {
            "amount": None,
            "why_not": (
                "Supply development_type (and floor area, dwellings or beds) to get this. "
                "It is normally the largest single charge on a commercial DA — retail "
                f"premises are charged ${retail:,.2f} per 100m2 of floor area in the urban "
                "catchment, against a lodgement fee in the hundreds."
            ),
        }

    parts["section_64_water_and_wastewater"] = {
        "amount": None,
        "rates_per_ET": {area: dict(services) for area, services in SECTION_64_CHARGES.items()},
        "rates_are_in": f"{DSP_DOLLARS} dollars, indexed to Sydney CPI each 1 July since.",
        "about_per_ET_now": section_64_rates_now(),
        "how_that_was_worked_out": (
            f"Council's 2016 rates x {SECTION_64_INDEX_SEEN['factor']}, the factor on the latest "
            f"notice read ({SECTION_64_INDEX_SEEN['seen_in']}), so slightly low by now; plus Rous "
            "County Council's bulk water charge, which Council collects on the same notice. Water "
            "and sewer are assessed separately, so the ETs can differ between lines."
        ),
        "rous_county_council": {
            key: ROUS_BULK_WATER_CHARGE[key] for key in ("per_ET", "year", "status", "where")},
        "what_council_has_assessed": SECTION_64_SEEN,
        **SECTION_64_NOTES,
    }
    if policy and policy["applies"]:
        parts["section_64_water_and_wastewater"]["under_policy_11_3_3"] = (
            "Council's own water and sewer charges are nil under the policy. Rous County "
            "Council's bulk water charge is not covered by it and may still be payable."
        )

    parts["integrated_development"] = {
        "amounts": dict(INTEGRATED_DEVELOPMENT_FEE),
        "basis": (
            "Only if the DA is integrated development — needing an approval from a state "
            "agency as well as consent. The per-body amount is charged for each agency the "
            "application goes to, so run check_referrals: every referral it reports is a "
            f"possible extra ${INTEGRATED_DEVELOPMENT_FEE['per_approval_body']:,.0f}."
        ),
    }

    # Statutory notice fees can be several times a small café's other costs.
    parts["prescribed_notice_fees"] = {
        "amounts": dict(PRESCRIBED_NOTICE_FEES),
        "basis": (
            "EP&A Regulation 2021 Schedule 4 Part 3, charged in addition to the DA fee and to "
            "Council's own engagement-strategy notification fee above. These bite only where "
            "the development is designated, prohibited, nominated integrated, or otherwise "
            "required to be advertised — but where one applies it is large, and it is not in "
            "budget_at_least because nothing here can establish that it does."
        ),
    }
    parts["designated_or_reviewed_development"] = {
        "amounts": {
            "designated_development_additional_fee": DESIGNATED_DEVELOPMENT_FEE,
            "design_review_panel_referral": DESIGN_REVIEW_PANEL_FEE,
        },
        "basis": (
            "Both are conditional. The designated development fee is additional to the DA fee "
            "where Schedule 3 of the Regulation catches the proposal — no ordinary shop, café "
            "or workshop is designated development. The design review panel fee applies where "
            "Council refers the application to its panel, which is a Council decision rather "
            "than a threshold this server can test. Ask the Duty Planner whether either "
            "applies before budgeting; neither is included above."
        ),
    }

    policy_answer = {}
    if policy:
        policy_answer["contribution_discount_policy"] = policy
        if policy["applies"] is None and contribution_counted:
            policy["budget_at_least_if_it_applies"] = round(known_total - contribution_counted, 2)

    return {
        "budget_at_least": round(known_total, 2),
        **policy_answer,
        "what_that_covers": included,
        "what_it_leaves_out": [key for key in parts if key not in included],
        "parts": parts,
        "not_estimated": UNQUANTIFIED_CHARGES,
        "amended_plans": (
            f"If plans are amended after lodgement in a way that triggers renotification, "
            f"Council charges {AMENDED_PLAN_FEE_RATE:.0%} of the original DA fee again, plus "
            "the notification fee. Getting the application right the first time is cheaper "
            "than the fee schedule makes it look, and far cheaper in time."
        ),
        "caveat": (
            "Indicative only. Council issues the actual figures, and the contribution is "
            "calculated at determination and payable as a condition of consent. Ask the "
            "Duty Planner for a contributions estimate before you sign a lease — it is free "
            "and it is the single most useful question a business can ask."
        ),
    }
