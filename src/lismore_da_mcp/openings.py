"""What could open at an address: the site first, then the businesses. ROADMAP.md U4.

Every other tool here starts with a business and asks about a site. This turns that round for
somebody who has premises, or is offered them, and no fixed idea. It runs a list of ordinary
businesses (`data/openings.py`) through what the other tools already know, and sorts them by what each
would still have to deal with.

What it must not become:

* **advice about trade.** It knows the planning rules and nothing about customers, rent or the
  building, and says so;
* **a forecast.** "Fewest extra steps" counts what is known to be extra. It is not a chance of approval,
  and an earlier approval nearby is something to read;
* **a refusal.** A use missing from the zoning table can still have another way in, so those are named as
  not allowed *by the table*.
"""

from dataclasses import dataclass, replace

from lismore_da_mcp import addresses, earlier_consent, parcels, precedents
from lismore_da_mcp.activities import does, kinds
from lismore_da_mcp.contributions import estimate_contribution
from lismore_da_mcp.data.openings import (
    ADDITIONAL_USES,
    BUSINESSES,
    CBD_PARKING_SUBURB,
    NOT_ON_THE_LIST,
    SIZE_LIMITS,
)
from lismore_da_mcp.data.parking import PARKING_RATES
from lismore_da_mcp.data.zones import ZONES
from lismore_da_mcp.landuse import ancestors, canonical_use, classify_land_use, lep_term_for, same_defined_use
from lismore_da_mcp.parking import cbd_spaces, estimate_spaces, resolve_parking_use, uses_schedule_1_in_cbd
from lismore_da_mcp.site_history import Site, describe, long_date, look_up, number, place

# With no floor area given, the figures are for this much, and are said to be.
COMPARED_AT_M2 = 100.0
# Outside the CBD, a use that needs this many spaces per 100m² is ruled out by most shops' car parks.
# A shop needs 4.4 and an office 3.3; a cafe needs 15.
A_LOT_OF_PARKING = 10

_STAY = canonical_use("tourist and visitor accommodation")


@dataclass(frozen=True)
class Premises:
    """An address, and what is known about it before any business is considered."""

    zone_code: str
    asked: str = ""
    matched: str = ""
    history: Site | None = None
    heritage: bool | None = None
    bushfire: bool | None = None
    floor_area_sqm: float | None = None
    existing_use: str = ""
    in_cbd: bool | None = None

    @property
    def area(self) -> float:
        return self.floor_area_sqm or COMPARED_AT_M2


# --- finding the site ------------------------------------------------------


def _mapped(constraints: dict, layer: str) -> bool | None:
    answer = constraints.get(layer, {}).get("answer")
    return {"affected": True, "not_within_a_mapped_area": False}.get(answer)


def outside_cbd_by_suburb(address: str) -> bool:
    """Whether an address is in a suburb the CBD parking map does not reach."""
    where = place(address)
    return bool(where and where.suburb and where.suburb != CBD_PARKING_SUBURB)


def find_premises(address: str = "", lot_dp: str = "", zone_code: str = "", floor_area_sqm: float | None = None,
                  existing_use: str = "", in_cbd: bool | None = None) -> Premises | dict:
    """The premises, or the refusal that says why they could not be placed."""
    address, zone = address.strip(), zone_code.strip().upper()
    zone = ZONES.get(zone, {}).get("redirect_to", zone)
    lot = parcels.lot_given(lot_dp, address)
    if not (address or lot or zone):
        return {"error": "Send an address, or lot_dp.",
                "note": parcels.WHERE_IT_IS.replace("It is", "The lot and plan number is")}
    matched, heritage, bushfire, history = "", None, None, None
    if address or lot:
        found = parcels.lookup_zone(lot) if lot else addresses.lookup_zone(address)
        # A zone from the caller stands in for one the map could not give, never for another council's land.
        if "error" in found and (not zone or "lga" in found):
            return found
        matched = found.get("matched_address", "")
        codes = [z["zone_code"] for z in found.get("zones", [])]
        if not zone and len(codes) > 1:
            return {"error": f"{matched} is in more than one zone: {', '.join(codes)}.",
                    "matched_address": matched,
                    "do_this": "Which businesses are allowed depends on where on the lot the building is. Ask "
                               "Council, then send this again with zone_code."}
        zone = zone or codes[0]
        constraints = parcels.lookup_constraints(lot) if lot else addresses.lookup_constraints(address)
        mapped = constraints.get("constraints", {})
        heritage, bushfire = _mapped(mapped, "heritage"), _mapped(mapped, "bushfire")
        history = look_up(address) if place(address) else look_up(lot_dp=lot)
    if zone not in ZONES:
        return {"error": f"Zone {zone} has no land use table in Lismore LEP 2012, so there is nothing to check "
                         "businesses against.",
                **({"matched_address": matched} if matched else {}),
                "do_this": "Ask Council's Duty Planner what applies to this land."}
    if in_cbd is None and outside_cbd_by_suburb(matched or address):
        in_cbd = False
    return Premises(zone, address or lot, matched, history, heritage, bushfire, floor_area_sqm or None,
                    existing_use.strip(), in_cbd)


# --- one business ----------------------------------------------------------


def _chain(use: str) -> set[str]:
    mapped = lep_term_for(use)
    term = mapped["term"] if mapped else use
    return {canonical_use(t) for t in (term, *ancestors(term))}


def additional_uses(address: str) -> dict | None:
    """The LEP Schedule 1 item for an address, or None. Item 9 is only on a map, so it is a note."""
    where = place(address)
    if not where:
        return None
    return next((entry for entry in ADDITIONAL_USES for at in entry["at"] or ()
                 if (named := place(at)) and named.covers(where)), None)


def _named_for_this_land(use: str, premises: Premises) -> dict | None:
    entry = additional_uses(premises.matched or premises.asked)
    # "Limited to" something else is not this business, except the galleries, which are on the list as that.
    named = {canonical_use(u.split(" (")[0]) for u in entry["uses"] if "concrete" not in u} if entry else set()
    return entry if named & _chain(use) else None


def verdict(use: str, premises: Premises) -> tuple[str, str]:
    """"yes", "ask" or "no" from the zoning table, and the sentence it rests on."""
    reading = classify_land_use(use, ZONES[premises.zone_code], premises.zone_code)
    assert reading is not None
    if reading["permissible"] is True:
        return "yes", reading["statement"]
    if _named_for_this_land(use, premises):
        return "yes", reading["statement"]
    return ("no" if reading["permissible"] is False else "ask"), reading["statement"]


def _refused_here(use: str, premises: Premises) -> list[str]:
    return [f"Council refused one here: {number(r['da'])}, on {long_date(r['decided'])}. Find out why first."
            for r in earlier_consent.refusals(use, premises.history)[:2]]


def extra_steps(use: str, premises: Premises) -> tuple[list[str], list[str]]:
    """What this business has to deal with that an ordinary shop does not: the big things, and the small ones."""
    big, small = _refused_here(use, premises), []
    entry = _named_for_this_land(use, premises)
    if entry and classify_land_use(use, ZONES[premises.zone_code])["permissible"] is not True:  # type: ignore[index]
        big.append(f"The zoning table on its own does not allow it, but LEP Schedule 1 item {entry['item']} does"
                   f"{' on part of this land' if entry['part'] else ''}. Check with Council that it covers your building.")
    limit = SIZE_LIMITS.get(use)
    if limit and premises.floor_area_sqm and premises.floor_area_sqm > limit.get("most_m2", float("inf")):
        big.append(f"{premises.floor_area_sqm:g}m² is too big. {limit['says']}")
    elif limit:
        small.append(limit["says"])
    if does("venue", use):
        big.append("Noise and patron numbers decide these, so allow for an acoustic report.")
    if does("alcohol", use):
        big.append("A liquor licence too, which generally has to wait for the consent.")
    if does("food", use):
        big.append("Food registration with Council, and trade waste approval for the kitchen.")
    elif does("trade_waste", use):
        small.append("Trade waste approval if anything but ordinary sewage goes down the drain.")
    if does("sensitive_or_hazardous", use):
        big.append("A stricter flood test: LEP clause 5.22 names this kind of use.")
        if premises.bushfire:
            big.append("The land is mapped as bushfire prone, which can bring in the Rural Fire Service.")
    if premises.in_cbd is False and _per_100m2(use) >= A_LOT_OF_PARKING:
        big.append(f"A lot of parking: at least {_per_100m2(use)} spaces for every 100m².")
    return big, small


def _rate(use: str) -> tuple[str | None, dict]:
    match = resolve_parking_use(use)[0]
    key = match.key if match and match.how != "fuzzy" else None
    return key, PARKING_RATES[key] if key else {}


def _outside(use: str, area: float) -> tuple[int, bool] | None:
    """Spaces outside the CBD for this floor area, and whether that is only the least it could be."""
    estimate = estimate_spaces(_rate(use)[1], area)
    if not estimate:
        return None
    exact = estimate["spaces_required"]
    least = exact if exact is not None else estimate.get("at_least")
    return None if least is None else (least, exact is None)


def _per_100m2(use: str) -> int:
    found = _outside(use, 100.0)
    return found[0] if found else 0


def parking_line(use: str, premises: Premises) -> str:
    """The car spaces for the floor area, on each side of the CBD line where that is not known."""
    key, entry = _rate(use)
    found = _outside(use, premises.area)
    if found:
        outside = f"{'at least ' if found[1] else ''}{found[0]}"
    else:
        # A rate by the practitioner or the work bay is told, and a missing one is said to be.
        first, plus, _ = (entry["rate"] if entry.get("spec") else "").partition(", plus")
        outside = f"{first}{' and more' if plus else ''}" or "ask Council"
    fixed = None
    if _STAY not in _chain(use) and not (key and uses_schedule_1_in_cbd(key)):
        fixed = (cbd_spaces(premises.area) or {}).get("spaces_required")
    if premises.in_cbd is False or fixed is None:
        return outside
    return str(fixed) if premises.in_cbd else f"In the CBD parking area: {fixed}. Outside it: {outside}."


def contribution_line(use: str, premises: Premises) -> str:
    """Council's Section 7.11 contribution for the floor area. Never assumes the catchment."""
    if premises.existing_use and same_defined_use(use, premises.existing_use):
        return "Only on what is added, because it is the same kind of use as now"
    estimate = estimate_contribution(use, {"gross_floor_area_m2": premises.area},
                                     existing_use=premises.existing_use or None)
    figures = estimate.get("net_contribution") or estimate.get("contribution")
    per = ""
    if not figures and estimate.get("rate_per_unit"):
        figures, per = estimate["rate_per_unit"], f" for each {estimate['charged_per'].lower().replace(' / ', ' or ')}"
    if not figures:
        return "No set rate, so Council works it out"
    low, high = min(figures.values()), max(figures.values())
    if not high:
        return "Nil, if Council accepts the present use as lawful"
    return f"${low:,.0f}{per}" if low == high else f"${low:,.0f} to ${high:,.0f}{per}"


def _street(premises: Premises):
    return place(premises.matched) or place(premises.asked)


def _street_address(address: str) -> str:
    """ "61 Keen Street" out of "Unit 5, 61 Keen Street, Lismore"."""
    return next((part.strip() for part in address.split(",") if place(part)), address)


def approved_nearby(use: str, premises: Premises) -> list[dict]:
    """Approvals of the same kind on the same street, newest first, leaving out this site's own."""
    here = _street(premises)
    if not here:
        return []
    own = set(premises.history.found) if premises.history else set()
    found = {}
    for kind in kinds(use):
        for r in precedents.group(kind).approved:
            there = place(r["address"])
            # The street without the number. Bridge Street in Nimbin is not the one in North Lismore.
            if there and r["da"] not in own and replace(there, low=here.low, high=here.high, suffix=here.suffix).covers(here):
                found[r["da"]] = r
    return sorted(found.values(), key=lambda r: r["decided"] or "", reverse=True)


def assess(business: dict, premises: Premises) -> dict:
    """Everything known about one business at these premises that bears on choosing it."""
    use = business["use"]
    answer, why = verdict(use, premises)
    told: dict = {"business": business["name"], "answer": answer, "zoning": why,
                  "_refused": bool(_refused_here(use, premises))}
    consent = earlier_consent.find(use, premises.history)
    nearby = approved_nearby(use, premises)
    told["_order"] = (not consent, -len(nearby))
    if answer != "yes" and not consent:
        return told | ({"_nearby": len(nearby)} if nearby else {})
    if consent:
        told["approved_here_before"] = (
            f"Council approved this here in {number(consent.da)} ({consent.use}), on {long_date(consent.approved)}"
            + (f", for {consent.hours}" if consent.hours[:1].isdigit() else "")
            + ". Ask whether that consent still covers these premises.")
    if nearby:
        listed = ", ".join(f"{number(r['da'])} at {_street_address(r['address'])}" for r in nearby[:2])
        told["approved_on_this_street"] = f"{len(nearby)} since {precedents.SINCE[:4]}, the latest being {listed}."
    big, small = extra_steps(use, premises)
    if answer != "yes":
        # Council approved it, so the table is not the end of it: a consent outlives a change of zoning.
        big.insert(0, "The zoning table does not allow this now, so it turns on whether that consent can still be used."
                   if answer == "no" else "The zoning table does not name this, so ask how Council reads it today.")
    if big:
        told["extra_steps"] = big
    if business.get("needs_room"):
        small.append("Usually wants a yard or a big floor.")
    if small:
        told["also"] = small
    told["car_spaces"] = parking_line(use, premises)
    told["contribution"] = contribution_line(use, premises)
    return told


# --- the whole answer ------------------------------------------------------


def _offered(premises: Premises) -> list[dict]:
    """The businesses worth raising at an address in this zone."""
    offered = []
    for business in BUSINESSES:
        if premises.zone_code not in business.get("only_in", (premises.zone_code,)):
            continue
        bigger = business.get("instead_of")
        if bigger and verdict(bigger, premises)[0] == "yes":
            continue
        offered.append(business)
    return offered


def _site(premises: Premises) -> dict:
    zone = premises.zone_code
    site: dict = {"asked_about": premises.asked or f"Zone {zone}"}
    if premises.matched:
        site["matched_address"] = premises.matched
        site["check"] = "If that is not the property, nothing below applies to it."
    site["zone"] = f"{zone} {ZONES[zone]['name']}"
    said = {True: "yes", False: "not mapped here", None: "not checked"}
    site["heritage"], site["bushfire_prone"] = said[premises.heritage], said[premises.bushfire]
    site["flood"] = "Not known. The State's flood map holds nothing for Lismore, so ask Council."
    if premises.history:
        decided = describe(premises.history)
        if decided.get("in_short"):
            site["decided_here"] = {"in_short": decided["in_short"], "as_of": decided.get("read_on"),
                                    **({"read_first": decided["read_first"]} if "read_first" in decided else {})}
    where = _street(premises)
    if where and any(e["at"] is None and e.get("suburb") == where.suburb for e in ADDITIONAL_USES):
        site["ask_about_the_rail_corridor"] = (
            "LEP Schedule 1 item 9 also allows shops, food and drink, entertainment and community uses on some "
            "land beside the rail corridor in South Lismore. Only a map says which, so ask Council.")
    return site


def _names(assessed: list[dict]) -> list[str]:
    return [a["business"] for a in assessed]


def _listed(assessed: list[dict], most: int = 4) -> str:
    # "Shop (clothes, gifts, books, groceries)" is a shop in a sentence.
    return "; ".join(name.split(" (")[0].lower() for name in _names(assessed)[:most])


def _in_short(premises: Premises, before: list[dict], refused: list[dict], few: list[dict], allowed: int,
              checked: int) -> str:
    if not allowed and not before:
        return (f"Zone {premises.zone_code}'s table names none of the {checked} kinds of business checked as allowed. "
                "That is not the final word, but it is an unlikely site for a business.")
    said = [f"Zone {premises.zone_code} allows {allowed} of the {checked} kinds of business checked."]
    if before:
        said.append(f"Council has approved this here before: {_listed(before)}.")
    if refused:
        said.append(f"Council has refused this here before: {_listed(refused)}.")
    if few:
        said.append(f"The fewest extra steps: {_listed(few)}.")
    return " ".join(said)


def _notes(premises: Premises) -> list[str]:
    area = f"{premises.area:g}m²"
    notes = [
        "This is about the planning rules. It does not know whether a business would pay its way there, what "
        "the rent is, or whether the building suits.",
        f"Car spaces and the contribution are for {area} of floor" + (
            "." if premises.floor_area_sqm else ", so that businesses can be compared. Send the real floor area.")
        + " The spaces are before any credit for the ones an existing building is treated as having.",
        "The contribution is Section 7.11, in the cheapest and the dearest catchment. "
        + ("It is the increase over the present use, for the same floor area."
           if premises.existing_use else
           "A lawful use already there is taken off it, often leaving nothing, so send the present or last use.")
        + " Council Policy 11.3.3 may waive it for a change of use in the CBD or South Lismore.",
        "Allowed means Council can approve it. Most new uses still need a development application, and Council "
        "decides each one on its own site.",
    ]
    if premises.heritage:
        notes.append("The site is mapped as heritage. Changes to the building can need consent, and LEP clause "
                     "5.10(10) can allow a use the zone does not, where the building is itself a heritage item.")
    return notes


def what_could_open(premises: Premises) -> dict:
    """The answer the `what_could_open_here` tool gives."""
    offered = _offered(premises)
    home = [assess(b, premises) for b in offered if b.get("home")]
    checked = [assess(b, premises) for b in offered if not b.get("home")]
    before = [a for a in checked if "approved_here_before" in a]
    rest = [a for a in checked if a not in before]
    allowed = sorted((a for a in rest if a["answer"] == "yes"), key=lambda a: a["_order"])
    few = [a for a in allowed if "extra_steps" not in a]
    more = [a for a in allowed if "extra_steps" in a]
    ask = [a for a in rest if a["answer"] == "ask"]
    table_says_no = [a for a in rest if a["answer"] == "no"]
    refused = [a for a in checked if a.pop("_refused")]
    yes = sum(a["answer"] == "yes" for a in checked)
    seen_nearby = {a["business"]: a["_nearby"] for a in ask if "_nearby" in a}
    at_home = {
        "allowed": [{k: v for k, v in a.items() if k in ("business", "extra_steps", "also")}
                    for a in home if a["answer"] == "yes"],
        "ask_council_first": [a["business"] for a in home if a["answer"] == "ask"],
    }
    for a in checked:
        for private in ("_order", "_nearby", "answer", "zoning"):
            a.pop(private, None)
    answer: dict = {
        "site": _site(premises),
        "in_short": _in_short(premises, before, refused, few, yes, len(checked)),
        "council_has_approved_here_before": before,
        "allowed_with_the_fewest_extra_steps": few,
        "allowed_with_more_to_sort_out": more,
        "only_if_somebody_lives_there": {k: v for k, v in at_home.items() if v},
        "ask_council_first": ask and {
            "businesses": _names(ask),
            **({"times_approved_on_this_street": seen_nearby} if seen_nearby else {}),
            "why": f"Zone {premises.zone_code}'s table does not name them. Its last line lets Council approve uses it "
                   "does not name, so they are possible, and the Duty Planner can say how Council reads it."},
        "not_allowed_by_the_zoning_table": table_says_no and {
            "businesses": _names(table_says_no),
            "not_the_final_word": "This is the LEP 2012 land use table only. A State policy can allow a use it does "
                                  "not, and a use already lawfully there may be able to carry on. Ask the free Duty "
                                  "Planner before giving up on a site."},
    }
    return {k: v for k, v in answer.items() if v} | {
        "not_checked": "Some businesses have no clear place in the LEP, so ask Council about them by name: "
                       f"{NOT_ON_THE_LIST}.",
        "how_to_read_it": _notes(premises),
        "next": "Pick one and run prepare_prelodgement_brief with it and this address. That is the full answer for "
                "one business: documents, charges, waiting time and what to ask before signing a lease.",
    }
