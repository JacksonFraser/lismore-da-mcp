"""Turning the Section 7.11 rates into a number for a specific proposal.

PLAN.md item 2.1. The contribution, not the lodgement fee, is usually the
largest single line in a commercial DA — an 80m2 cafe fitout attracts a
lodgement fee of a few hundred dollars and a contribution around $16,000 — so
this is the calculation a business most needs and least expects.

Two things here are load-bearing and easy to get wrong later:

**The catchment is never assumed.** Rates differ by catchment and for retail the
rural rate is the higher of the two, so defaulting to urban would understate a
rural proposal by 20%. Without a stated catchment every figure is returned.

**A change of use is charged on the increase, not the total** (plan section
2.7). A shop becoming a cafe is retail premises either way and may attract
nothing at all; an office becoming a cafe steps from 1.6 to 7 peak vehicle trips
per 100m2 and attracts most of the full rate. Getting this wrong in the
pessimistic direction talks a viable business out of a tenancy, and in the
optimistic direction leaves it with an unbudgeted consent condition.
"""

from lismore_da_mcp.data.contributions import (
    CATCHMENT_NOTE,
    CATCHMENTS,
    CONTRIBUTION_DISCOUNT_POLICY,
    DEVELOPMENT_TYPE_RATES,
    EXISTING_DEVELOPMENT_ALLOWANCE,
    HIERARCHY_TO_TYPE,
    INDEXATION,
    OTHER_DEVELOPMENT,
    PLAN_NAME,
    ROW_EXCLUSIONS,
)
from lismore_da_mcp.interpretations import cite_all
from lismore_da_mcp.landuse import ancestors, canonical_use, interpretation, lep_term_for, same_defined_use

# What each Table E2 base is counted in, and the argument that supplies it.
BASE_UNITS = {
    "100m2 GFA": ("gross_floor_area_m2", 100.0, "m2 of gross floor area"),
    "Dwelling": ("dwellings", 1.0, "dwellings"),
    "Bed / Site": ("beds_or_sites", 1.0, "beds or sites"),
}


def resolve_development_type(term: str) -> tuple[str | None, str | None]:
    """Map a proposed use onto a Table E2 row.

    Returns (key, how_it_matched). An everyday word is read as the LEP term it
    stands for (`lep_term_for`) and the LEP's own hierarchy (`ancestors`) is walked
    to the nearest term Table E2 covers, so "hairdresser" reaches the business
    premises row and "cafe" the retail one by the path every other tool uses.
    """
    key, how, _ = _resolve(term)
    return key, how


# Every term that names a Table E2 row, canonicalised -> (row key, the
# HIERARCHY_TO_TYPE term, or None where the row was named directly).
_ROW_FOR_TERM: dict[str, tuple[str, str | None]] = {
    canonical_use(term): (key, term) for term, key in HIERARCHY_TO_TYPE.items()
}
for _key, _entry in DEVELOPMENT_TYPE_RATES.items():
    _ROW_FOR_TERM[canonical_use(_key)] = (_key, None)
    _ROW_FOR_TERM[canonical_use(_entry["plan_name"])] = (_key, None)

_EXCLUDED = {canonical_use(term) for term in ROW_EXCLUSIONS}


def _resolve(term: str) -> tuple[str | None, str | None, str | None]:
    """As resolve_development_type, plus the HIERARCHY_TO_TYPE term that decided it.

    Which term decided it is what says whether a registered reading was relied
    on: 'food and drink premises' reaching the retail row, or 'warehouse or
    distribution centre' reaching the industry row, is a judgement, where 'shop'
    reaching retail premises is not.
    """
    if not term or not str(term).strip():
        return None, None, None

    direct = _ROW_FOR_TERM.get(canonical_use(term))
    if direct:
        return direct[0], "exact", direct[1]

    mapped = lep_term_for(term)
    start = mapped["term"] if mapped else term
    for link in [start, *ancestors(start)]:
        name = canonical_use(link)
        # A use the plan takes out of its parent's row stops the walk there.
        if name in _EXCLUDED:
            return None, None, None
        if name in _ROW_FOR_TERM:
            key, decided_by = _ROW_FOR_TERM[name]
            return key, f"via '{link}'", decided_by

    return None, None, None


# The Table E2 rows reached through a registered reading rather than by name.
# ROADMAP.md B1 — data/interpretations.py carries each one's alternative.
_READING_FOR_TERM = {
    "food and drink premises": "food_and_drink_charged_as_retail",
    "warehouse or distribution centre": "warehouse_charged_as_industry",
}


def _units(entry: dict, counts: dict) -> tuple[float | None, str]:
    """How many chargeable units the proposal has, in the base Table E2 uses.

    `None` means not supplied and `0` means zero — a previous use with no floor
    area is how a caller says the area is new (ROADMAP.md T1). The schema's
    `minimum: 0` keeps negatives out before this is reached.
    """
    argument, divisor, described = BASE_UNITS[entry["base"]]
    supplied = counts.get(argument)
    if supplied is None:
        return None, argument
    return supplied / divisor, described


def _rates(entry: dict, catchment: str | None) -> dict:
    if catchment:
        return {catchment: entry["rates"][catchment]}
    return dict(entry["rates"])


def _existing_use_allowance(
    result: dict,
    readings: list[str],
    term: str,
    entry: dict,
    gross: dict,
    counts: dict,
    catchment: str | None,
    existing_use: str,
    existing_counts: dict | None,
) -> dict:
    """Section 2.7: the allowance for the development already lawfully on the site.

    Sets `result["net_contribution"]` where a net can be stated, and appends any
    registered reading the net relies on to `readings`.
    """
    existing_key, existing_how = resolve_development_type(existing_use)
    allowance: dict = {"section": EXISTING_DEVELOPMENT_ALLOWANCE["section"]}
    if existing_key is None:
        allowance["allowed"] = None
        allowance["why_not"] = (
            f"'{existing_use}' does not map to a development type in Table E2, so the "
            "allowance cannot be quantified here. Council assesses it — see "
            "what_you_must_do."
        )
    elif existing_counts is None and same_defined_use(term, existing_use):
        # The same use, previous size not stated. The same-area default would
        # mean nothing new was built, so the net would be $0 by construction —
        # which is how DA 2024/198's new 14m² of bar area, charged $2,805.67 by
        # Council, was answered $0 (ROADMAP.md T1). The net lies between nil
        # and the gross; only the previous floor area says where.
        existing_entry = DEVELOPMENT_TYPE_RATES[existing_key]
        argument = BASE_UNITS[existing_entry["base"]][0]
        allowance["existing_development_type"] = existing_entry["plan_name"]
        allowance["allowed"] = None
        allowance["supply"] = f"existing_{argument}"
        allowance["at_most"] = gross
        allowance["why_not"] = (
            f"The previous use is the same use as the proposal, so the contribution is "
            f"charged only on what is added. Supply existing_{argument}: what the use "
            f"had before this application, or 0 for an area that is entirely new to it. "
            f"The net is between nil and the at_most figure, which is the charge if "
            f"all of it is new."
        )
        result["net_contribution"] = None
    else:
        existing_entry = DEVELOPMENT_TYPE_RATES[existing_key]
        # A change of use in the same tenancy keeps the same floor area unless
        # the caller says otherwise, which is the ordinary case.
        existing_units, _ = _units(
            existing_entry, counts if existing_counts is None else existing_counts)
        if existing_units is None:
            allowance["allowed"] = None
            allowance["why_not"] = (
                f"The previous use is charged per {existing_entry['base']}, which was "
                "not supplied."
            )
        else:
            existing_rates = _rates(existing_entry, catchment)
            credit = {
                name: round(rate * existing_units, 2)
                for name, rate in existing_rates.items()
            }
            net = {
                name: round(max(0.0, gross[name] - credit[name]), 2)
                for name in gross
            }
            allowance["existing_development_type"] = existing_entry["plan_name"]
            if existing_how != "exact":
                allowance["existing_interpreted_as"] = (
                    f"'{existing_use}' read as '{existing_entry['plan_name']}' {existing_how}"
                )
            if existing_entry["demand"] != entry["demand"]:
                readings.append("allowance_netted_as_totals")
            if existing_counts is None:
                readings.append("allowance_same_floor_area")
                allowance["assumption"] = (
                    "The previous use is taken to occupy the same floor area as the "
                    "proposal, which is the ordinary case for a change of use in an "
                    "existing tenancy. Supply the previous floor area if it differed."
                )
            allowance["allowance"] = credit
            result["net_contribution"] = net
            if all(value == 0 for value in net.values()):
                allowance["effect"] = (
                    "The previous use generated at least as much demand as the "
                    "proposal, so on these figures no contribution is payable. That is "
                    "a conclusion to put to Council with evidence, not to assume."
                )
            else:
                allowance["effect"] = (
                    "The contribution is charged on the increase in demand only. The "
                    "net figures above are what to budget."
                )
    allowance["existing_lawful_development"] = (
        EXISTING_DEVELOPMENT_ALLOWANCE["existing_lawful_development"]
    )
    allowance["what_you_must_do"] = EXISTING_DEVELOPMENT_ALLOWANCE["what_you_must_do"]
    return allowance


def _nil_at_any_size(
    term: str,
    entry: dict,
    catchment: str | None,
    existing_use: str | None,
    existing_counts: dict | None,
) -> dict | None:
    """The allowance where the previous use's rate already covers the new one.

    Section 2.7 charges the increase in demand. When the previous use is charged on
    the same base at a rate at least as high, the net is nil at every size, so long
    as the new use takes up no more of it than the old one did — so a missing floor
    area is no reason to withhold the answer. None where that cannot be said: a
    different base, a higher new rate, a stated previous size (then the proposal's
    own size decides), or the same use, where the question is what is being added.
    """
    if not existing_use or existing_counts is not None or same_defined_use(term, existing_use):
        return None
    existing_key, existing_how = resolve_development_type(existing_use)
    if existing_key is None:
        return None
    existing_entry = DEVELOPMENT_TYPE_RATES[existing_key]
    if existing_entry["base"] != entry["base"]:
        return None
    new_rates, old_rates = _rates(entry, catchment), _rates(existing_entry, catchment)
    if any(old_rates[name] < rate for name, rate in new_rates.items()):
        return None

    argument = BASE_UNITS[entry["base"]][0]
    measure = argument.replace("_m2", "").replace("_", " ")
    allowance = {
        "section": EXISTING_DEVELOPMENT_ALLOWANCE["section"],
        "existing_development_type": existing_entry["plan_name"],
        "existing_rate_per_unit": old_rates,
        "net": dict.fromkeys(new_rates, 0.0),
        "effect": (
            f"Nil, if the new use has no more {measure} than the old one did. The previous "
            f"use is charged at '{existing_entry['plan_name']}', which is no lower than "
            f"'{entry['plan_name']}', so the allowance covers the whole contribution at any "
            "size up to that. That is a conclusion to put to Council with evidence, not to "
            "assume."
        ),
        "if_it_is_bigger": (
            f"Supply {argument} and existing_{argument} — the extra is charged."
        ),
        "existing_lawful_development": (
            EXISTING_DEVELOPMENT_ALLOWANCE["existing_lawful_development"]
        ),
        "what_you_must_do": EXISTING_DEVELOPMENT_ALLOWANCE["what_you_must_do"],
    }
    if existing_how != "exact":
        allowance["existing_interpreted_as"] = (
            f"'{existing_use}' read as '{existing_entry['plan_name']}' {existing_how}"
        )
    return allowance


def discount_policy(
    term: str,
    existing_use: str | None = None,
    counts: dict | None = None,
    existing_counts: dict | None = None,
    in_area: bool | None = None,
) -> dict | None:
    """Whether Council Policy 11.3.3 lifts Council's contributions from this proposal.

    `applies` is True, False or None. None is the ordinary answer: the policy's area
    is drawn on two image maps, so without `in_area` nothing here can settle it. The
    whole thing is None where the policy has nothing to say — a site stated to be
    outside the area, a use that is not changing, or a residential proposal.

    The second condition (no additional Council water or sewer infrastructure) is
    never tested here, so True always travels with it.
    """
    if in_area is False or (existing_use and same_defined_use(term, existing_use)):
        return None
    # "Businesses", in the policy's words. The LEP's hierarchy, not the Table E2 row:
    # a dual occupancy has no single row and is still not a business.
    mapped = lep_term_for(term)
    start = mapped["term"] if mapped else term
    if "residential accommodation" in {canonical_use(u) for u in [start, *ancestors(start)]}:
        return None
    # With no previous use and no Table E2 row this may be a fence.
    if not existing_use and not in_area and not resolve_development_type(term)[0]:
        return None

    policy = CONTRIBUTION_DISCOUNT_POLICY
    result: dict = {
        "policy": policy["policy"],
        "adopted": policy["adopted"],
        "what_it_does": policy["exempts"],
        "provided_the_business": policy["conditions"],
        "source": policy["source"],
    }

    new = (counts or {}).get("gross_floor_area_m2")
    old = (existing_counts or {}).get("gross_floor_area_m2")
    if new is not None and old is not None and new > old * (1 + policy["gfa_increase_limit"]):
        return {
            **result,
            "applies": False,
            "why_not": (
                f"The proposal takes the floor area from {old:g}m² to {new:g}m², which is more "
                f"than the {policy['gfa_increase_limit']:.0%} increase the policy allows. If "
                "those figures are for the tenancy rather than the building, ask Council which "
                "it measures."
            ),
        }

    result["does_not_cover"] = policy["does_not_cover"]
    result["it_changes"] = policy["it_changes"]
    if in_area and existing_use:
        return {
            **result,
            "applies": True,
            "what_that_means": (
                "Council's Section 7.11 and Section 64 contributions are nil, so long as the "
                "business needs no additional Council water or sewer infrastructure. Name the "
                "policy in the application and ask for the exemption."
            ),
        }
    unknown = [] if in_area else [
        "whether the site is inside the policy's area — two outlines in Annexure A, which are "
        "images. The zone does not settle it, and neither does the DCP's CBD parking map"]
    if not existing_use:
        unknown.append("whether this is a change of use of an existing building")
    return {
        **result,
        "applies": None,
        "not_established": unknown,
        "ask": (
            "Is this site inside the area of Policy 11.3.3? If it is, Council's Section 7.11 and "
            "Section 64 contributions may be nil. Pass in_discount_policy_area once you know."
        ),
    }


def estimate_contribution(
    term: str,
    counts: dict,
    catchment: str | None = None,
    existing_use: str | None = None,
    existing_counts: dict | None = None,
) -> dict:
    """Estimate the Section 7.11 contribution for a proposal.

    `counts` carries whichever of gross_floor_area_m2 / dwellings / beds_or_sites
    the development type is charged on. `existing_use` triggers the section 2.7
    allowance for the development already lawfully on the site.
    """
    result: dict = {
        "plan": PLAN_NAME,
        "indexation": INDEXATION,
    }

    if catchment and catchment not in CATCHMENTS:
        return {
            **result,
            "error": f"Unknown catchment '{catchment}'.",
            "catchments": list(CATCHMENTS),
        }

    key, how, decided_by = _resolve(term)
    readings: list[str] = []
    if decided_by in _READING_FOR_TERM:
        readings.append(_READING_FOR_TERM[decided_by])
    if key is None:
        return {
            **result,
            "development_type": term,
            "contribution": None,
            "why_not": OTHER_DEVELOPMENT,
            "readings_relied_on": cite_all(["unlisted_use_gets_no_rate"]),
            "listed_development_types": [e["plan_name"] for e in DEVELOPMENT_TYPE_RATES.values()],
        }

    entry = DEVELOPMENT_TYPE_RATES[key]
    result["development_type"] = entry["plan_name"]
    result["charged_per"] = entry["base"]
    if how != "exact":
        result["interpreted_as"] = (
            f"'{term}' is charged as '{entry['plan_name']}' {how} in the LEP land use "
            "hierarchy. If Council classifies it differently the rate changes — retail is "
            "the highest non-residential rate in the plan, so this is worth confirming."
        )
        mapped = lep_term_for(term)
        if mapped:
            result["word_read_as"] = interpretation(mapped)
    if entry.get("note"):
        result["what_to_know"] = entry["note"]

    units, described = _units(entry, counts)
    if units is None:
        nil = _nil_at_any_size(term, entry, catchment, existing_use, existing_counts)
        if nil:
            readings.append("allowance_same_floor_area")
            result["contribution"] = None
            result["rate_per_unit"] = _rates(entry, catchment)
            result["net_contribution"] = nil.pop("net")
            result["existing_development_allowance"] = nil
            if not catchment:
                result["catchment"] = CATCHMENT_NOTE
            result["readings_relied_on"] = cite_all(readings)
            return result
        if readings:
            result["readings_relied_on"] = cite_all(readings)
        return {
            **result,
            "contribution": None,
            "why_not": (
                f"This use is charged per {entry['base']}. Supply {described} to get a "
                "figure — the rates below are per unit."
            ),
            "rate_per_unit": _rates(entry, catchment),
        }

    rates = _rates(entry, catchment)
    gross = {name: round(rate * units, 2) for name, rate in rates.items()}
    if entry["base"] == "100m2 GFA" and units != int(units):
        readings.append("contribution_pro_rata")
    if key == "tourist_accommodation" and catchment != "urban":
        readings.append("tourist_rural_published_figure")
    result["units"] = round(units, 4)
    result["units_described"] = described
    result["rate_per_unit"] = rates
    result["contribution"] = gross

    # Section 2.7 — the allowance for what is already lawfully on the site.
    if existing_use:
        allowance = _existing_use_allowance(
            result, readings, term, entry, gross, counts, catchment, existing_use, existing_counts)
        result["existing_development_allowance"] = allowance
    elif entry["demand"] == "non_residential":
        result["ask_about_the_allowance"] = (
            "If this is a change of use, the contribution is charged on the *increase* in "
            "demand over the use already lawfully on the site (section 2.7) — call again "
            "with the previous use to see the difference. It is often the whole bill."
        )

    if not catchment:
        result["catchment"] = CATCHMENT_NOTE

    if readings:
        result["readings_relied_on"] = cite_all(readings)

    result["pro_rata_note"] = (
        "Table E2 states the rate per unit; this applies it pro rata to the area or count "
        "given. Council performs the assessment and can reach a different figure, "
        "particularly on how gross floor area is measured."
    )
    return result
