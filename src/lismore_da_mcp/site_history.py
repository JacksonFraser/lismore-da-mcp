"""What Council has already decided at a site. ROADMAP.md U1.

A small bar was refused in 2026 on the two lots where a café had been approved a year
before, with its hours limited "to ensure reasonable expectations of residential
amenity". That was public, and the first thing anyone should have read.

Matched by address, by lot, and by both together. Neither is enough alone: Council files
that café under 133 Keen Street, the state's address service only knows 135, and an
application at 10 Carrington Street is on the same two lots.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from statistics import median
from typing import Self

from lismore_da_mcp import addresses, parcels
from lismore_da_mcp.data.conditions import TOPICS
from lismore_da_mcp.data.contacts import CONTACT_INFO
from lismore_da_mcp.data.notices import HOURS, PEOPLE, WHY_REFUSED
from lismore_da_mcp.data.site_history import APPLICATIONS, LOTS, READ_ON, SINCE, STREETS

# Newest first, and enough for all but a shopping centre. The rest are named, not dropped.
SHOWN = 12

# What ties two lots into one site is a business on both. A festival, a walking track or a
# row of murals is on many lots that have nothing else in common.
_LOTS_OF_ONE_SITE = 2
_NOT_ONE_SITE = re.compile(r"\bevents?\b|festival|mardi ?gras|\bmarkets?\b|track\b|artwork", re.I)

# The date the contributions plan fixes for "existing lawful development".
_ALLOWANCE_DATE = "2024-01-01"

_KINDS = {"st": "street", "rd": "road", "ave": "avenue", "av": "avenue", "dr": "drive", "ct": "court",
          "pl": "place", "ln": "lane", "hwy": "highway", "cl": "close", "pde": "parade", "tce": "terrace"}
_PLACE = re.compile(r"(\d+)([A-Z]?)(?:\s*-\s*(\d+)[A-Z]?)?\s+([A-Z][A-Z' .]*?)\s+(" +
                    "|".join(sorted(addresses.ROAD_TYPES, key=len, reverse=True)) + r")\b\.?", re.I)
# One town with several names, where people and Council often give different ones.
_TOWN = {"", "lismore", "east lismore", "north lismore", "south lismore", "lismore heights",
         "girards hill", "goonellabah", "loftville"}

_NEW_USE = re.compile(r"chang\w* (of|the|in) use|\buse of\b|fit.?out", re.I)
_CHANGES_A_CONSENT = re.compile(r"\bs(ec|ection)?\.? ?(4\.5[56]|96)|modif", re.I)
_HOURS = re.compile(r"\bhours\b|\btrading\b|patrons?\b|\d ?[ap]m\b", re.I)


@dataclass(frozen=True)
class Place:
    """A street number, or a run of them, on one road."""

    low: int
    high: int
    suffix: str
    road: str
    kind: str
    suburb: str = ""

    def covers(self, other: Self) -> bool:
        """Whether this is the property `other` names. 54A is not 54."""
        same_road = self.road == other.road and (not other.kind or self.kind == other.kind)
        same_number = self.low <= other.high and other.low <= self.high
        # A run ("48-52") has no suffix to compare.
        same_suffix = self.suffix == other.suffix or self.low != self.high or other.low != other.high
        return same_road and same_number and same_suffix and self._same_locality(other)

    def _same_locality(self, other: Self) -> bool:
        ours, theirs = self.suburb, other.suburb
        # Country roads are numbered end to end, whichever locality each number is in.
        return (not ours or not theirs or ours == theirs or self.kind in ("road", "highway")
                or (ours in _TOWN and theirs in _TOWN))


def place(text: str) -> Place | None:
    """The street address in "Unit 3, 21 Conway Street, Lismore", or None."""
    hits = list(_PLACE.finditer(text or ""))
    if not hits:
        return None
    hit = hits[-1]
    low = int(hit.group(1))
    high = int(hit.group(3) or low)
    kind = hit.group(5).lower()
    suburb = re.sub(r"\bNSW\b|\b\d{4}\b|[.,]", " ", text[hit.end():], flags=re.I)
    return Place(low, max(low, high), hit.group(2).upper(), addresses._normalise(hit.group(4)),
                 _KINDS.get(kind, kind), " ".join(suburb.split()).lower())


@dataclass(frozen=True)
class Site:
    """What was asked about, and each application found there with how it was found."""

    asked: str
    found: dict[str, str] = field(default_factory=dict)
    lots: tuple[str, ...] = ()
    where: Place | None = None
    error: dict | None = None


def _places(application: dict) -> list[Place]:
    own = place(application["address"])
    also = [place(a) for a in application.get("also_at", [])]
    return [p for p in (own, *also) if p]


CHANGE_OF_USE = re.compile(r"\bchang\w*\s+(?:of|the|in)\s+(?:the\s+)?use\b", re.I)

_PLACES = {da: _places(a) for da, a in APPLICATIONS.items()}
_LOTS_OF: dict[str, list[str]] = {}
for _lot, _das in LOTS.items():
    for _da in _das:
        _LOTS_OF.setdefault(_da, []).append(_lot)


def _covered(where: Place) -> bool:
    return any(addresses._normalise(street) in where.road for street in STREETS)


def _lot_id(parcel: parcels.Parcel) -> str:
    # The tracker was asked for a strata plan as a whole.
    return f"//{parcel.plan}" if parcel.is_strata else f"{parcel.lot}/{parcel.section}/{parcel.plan}"


def _lot_name(lot_id: str) -> str:
    lot, section, plan = lot_id.split("/")
    return parcels.Parcel(plan, lot, section).label


def long_date(iso: str) -> str:
    return f"{date.fromisoformat(iso):%-d %B %Y}"


def number(da: str) -> str:
    """As Council writes it: 'DA 2025/38', and 'DA 2019/17/3' for a change to DA 2019/17."""
    return f"DA {da.removesuffix('/1')}"


def days_to_decide(record: dict) -> int | None:
    """Lodged to decided, for one Council approved or refused itself.

    None for one that was withdrawn, went to court or is still waiting, which says nothing
    about how long a decision takes.
    """
    decided_here = record["outcome"] == "refused" or (
        record["outcome"].startswith("approved") and "court" not in record["outcome"])
    # Council's own dates are the wrong way round on three records.
    if not decided_here or not record["lodged"] or not record["decided"] or record["decided"] < record["lodged"]:
        return None
    return (date.fromisoformat(record["decided"]) - date.fromisoformat(record["lodged"])).days


def days_to_decide_changes_of_use(since: str) -> list[int]:
    """The days for each new change of use lodged since a day, shortest first.

    A change to an earlier consent is another kind of application and is left out.
    """
    days = [days_to_decide(r) for r in APPLICATIONS.values()
            if r["da"].endswith("/1") and (r["lodged"] or "") >= since and CHANGE_OF_USE.search(r["what"])]
    return sorted(d for d in days if d is not None)


def middle_wait_by_request() -> tuple[int, int, int]:
    """The middle days to decide where Council asked for more, where it did not, and how many that is.

    Over every application whose page has been read. The harder ones are asked about more, so
    the difference is not all the asking.
    """
    days: dict[bool, list[int]] = {True: [], False: []}
    for r in APPLICATIONS.values():
        took = days_to_decide(r)
        if "asked_for_more" in r and took is not None:
            days[r["asked_for_more"]].append(took)
    return round(median(days[True])), round(median(days[False])), len(days[True]) + len(days[False])


def _lots_at(address: str) -> list[str]:
    """The lots under an address, from the state's maps. Empty where they could not say."""
    try:
        at = addresses.resolve_address(address)
        return [] if "error" in at else parcels.lots_at(at["longitude"], at["latitude"])
    except (addresses.LookupUnavailable, OSError):
        return []


def _find(address: str, lot_text: str) -> tuple[dict[str, str], list[str], Place | None]:
    """The applications at a site, each with how it was found, and the lots and place asked about."""
    where = None if lot_text else place(address)
    found = {da: "address" for da, places in _PLACES.items() if where and any(p.covers(where) for p in places)}
    lots = [_lot_id(p) for p in parcels.parse_lot_dp(lot_text)] if lot_text else _lots_at(address)
    for lot in lots:
        for da in LOTS.get(lot, []):
            found.setdefault(da, "lot")
    # One step further: what else was lodged on the lots those applications are on.
    for da in list(found):
        its_lots = _LOTS_OF.get(da, [])
        if len(its_lots) > _LOTS_OF_ONE_SITE or _NOT_ONE_SITE.search(APPLICATIONS[da]["what"]):
            continue
        for lot in its_lots:
            for other in LOTS[lot]:
                found.setdefault(other, f"on the same lot as {number(da)}")
    return found, lots, where


def look_up(address: str = "", lot_dp: str = "") -> Site:
    """The applications at a site. Asks the state's maps, so look once and pass it on."""
    address = (address or "").strip()
    lot_text = parcels.lot_given(lot_dp, address)
    if lot_text and not parcels.parse_lot_dp(lot_text):
        return Site(lot_text, error={
            "error": f"Could not read a lot and plan number from {lot_text!r}.",
            "note": f"Write it as 'Lot 1 DP 11350'. {parcels.WHERE_IT_IS}"})
    if not lot_text and not place(address):
        return Site(address, error={
            "error": f"Could not read a street address from {address!r}." if address
            else "Send address or lot_dp.",
            "note": "It needs a street number and a street name with its type, such as '133 Keen "
                    "Street, Lismore', or the lot and plan number."})
    found, lots, where = _find(address, lot_text)
    return Site(lot_text or address, found, tuple(lots), where)


def history(address: str = "", lot_dp: str = "") -> dict:
    """What Council has decided at a site. Never raises for a site it cannot place."""
    return describe(look_up(address, lot_dp))


def describe(looked_up: Site) -> dict:
    """The answer the `site_history` tool gives."""
    if looked_up.error:
        return looked_up.error
    found, where = looked_up.found, looked_up.where
    records = sorted((APPLICATIONS[da] for da in found), key=_newest, reverse=True)
    site: dict = {"asked_about": looked_up.asked}
    if looked_up.lots:
        site["lots"] = [_lot_name(lot) for lot in looked_up.lots]
    answer: dict = {"site": site, "read_on": long_date(READ_ON)}
    if not records:
        return answer | _nothing(where)

    answer["found"] = len(records)
    answer["in_short"] = _in_short(records)
    answer["read_first"] = _read_first(records)
    answer["applications"] = [shown(r, found[r["da"]]) for r in records[:SHOWN]]
    if len(records) > SHOWN:
        answer["older_ones"] = [f"{number(r['da'])}: {r['outcome']}" for r in records[SHOWN:]]
    lead = _use_to_claim(records)
    if lead:
        answer["evidence_of_the_existing_use"] = lead
    return answer | {"limits": limits()}


def in_brief(site: Site | None, most: int = 3) -> tuple[str, list[str]]:
    """The day the records were read, and a line each for the decisions that matter most here.

    Refusals first: somebody at the counter will remember them.
    """
    found = (describe(site) if site else {}).get("applications") or []
    decided = sorted((a for a in found if a["decided"]), key=lambda a: a["outcome"] != "refused")
    lines = [f"{a['da']}, {a['outcome']} {long_date(a['decided'])}: {_shorter(a['what'])}" for a in decided[:most]]
    if lines and len(found) > most:
        lines.append(f"and {len(found) - most} more (site_history lists them)")
    return long_date(READ_ON), lines


def _shorter(text: str, length: int = 150) -> str:
    return text if len(text) <= length else text[:length].rsplit(" ", 1)[0].rstrip(" ,-") + "..."


def _newest(record: dict) -> tuple:
    return (record["lodged"] or "", [int(n) for n in record["da"].split("/")])


def _in_short(records: list[dict]) -> str:
    counts: dict[str, int] = {}
    for r in records:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    total = "1 application" if len(records) == 1 else f"{len(records)} applications"
    return f"{total} since {SINCE[:4]}: " + "; ".join(f"{n} {what}" for what, n in counts.items()) + "."


def shown(record: dict, how: str) -> dict:
    shown = {"da": number(record["da"]), "outcome": record["outcome"], "lodged": record["lodged"],
             "decided": record["decided"], "address": record["address"], "what": record["what"]}
    consent, _, stage = record["da"].rpartition("/")
    if stage != "1":
        shown["changes"] = f"DA {consent}"
    if record.get("council_says"):
        shown["council_says"] = record["council_says"]
    if how != "address":
        shown["found_by"] = how
    if record.get("notice"):
        shown["the_notice_of_determination"] = _notice(record)
    if record["da"] in WHY_REFUSED:
        shown["refused_because"] = WHY_REFUSED[record["da"]]
    if "asked_for_more" in record:
        shown["while_it_decided"] = _while_it_decided(record)
    return shown


_NOTICE_SAYS = {"section_7_11": "section_7_11_charged", "section_64": "section_64_charged", "hours": "hours",
                "flood_evacuation_plan": "flood_evacuation_plan_required"}


def _notice(record: dict) -> dict:
    facts = record["notice"] | ({"hours": HOURS[record["da"]]} if record["da"] in HOURS else {})
    said = {_NOTICE_SAYS[k]: (f"${v:,.2f}" if v else "nil") if k.startswith("section") else v
            for k, v in facts.items() if k != "conditions"}
    if record["da"] in PEOPLE:
        said["most_people"] = PEOPLE[record["da"]]
    if "conditions" in facts:
        said["conditions"] = [TOPICS[key]["name"] for key in facts["conditions"]]
    return said


def _while_it_decided(record: dict) -> str:
    # Read off a list of dated steps, so what is missing is not on the record, not known not to be.
    steps = [("a request for more information", record["asked_for_more"]),
             ("a letter to the neighbours", record["neighbours_told"])]
    yes, no = ([step for step, there in steps if there is wanted] for wanted in (True, False))
    if not yes:
        return f"Council's record does not show {' or '.join(no)}."
    return f"Council's record shows {' and '.join(yes)}." + (f" It does not show {no[0]}." if no else "")


def _read_first(records: list[dict]) -> list[str]:
    """The ones that say most about a new business there, and what to do about each."""
    points = []
    refused = [r for r in records if r["outcome"] == "refused"]
    if refused:
        points.append(f"Council refused {_and(refused)} here. Get the reasons before lodging something "
                      "like it: they are in the notice or the assessment report. Ask Council if the "
                      "tracker does not show them.")
    gone = [r for r in records if r["outcome"] in ("withdrawn", "rejected without being assessed")]
    if gone:
        points.append(f"{_and(gone)} did not reach a decision. Ask the Duty Planner what the problem was.")
    hours = [r for r in records if r["outcome"].startswith("approved")
             and (_HOURS.search(r["what"]) or "hours" in r.get("notice", {}))]
    if hours:
        points.append(f"{_and(hours)} dealt with hours or patrons. Read those conditions before you settle "
                      "yours, because they show what Council thought the neighbours could live with.")
    waiting = [r for r in records if r["outcome"] == "not decided when read"]
    if waiting:
        points.append(f"{_and(waiting)} had not been decided on {long_date(READ_ON)}. Look it up.")
    if any(r["outcome"].startswith("approved") for r in records):
        points.append("A consent runs with the land, so its conditions can bind the next business. They "
                      f"are in the Notice of Determination on Council's DA Tracker: {CONTACT_INFO['da_tracker']}")
    return points


def _and(records: list[dict]) -> str:
    names = [number(r["da"]) for r in records]
    if len(names) > 4:
        return f"{', '.join(names[:3])} and {len(names) - 3} more"
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _use_to_claim(records: list[dict]) -> dict | None:
    """The newest approval that names a use in place by the plan's date for the allowance."""
    for r in records:
        if (r["outcome"].startswith("approved") and (r["decided"] or "9999") < _ALLOWANCE_DATE
                and _NEW_USE.search(r["what"]) and not _CHANGES_A_CONSENT.search(r["what"])):
            return {
                "da": number(r["da"]), "approved": r["decided"], "address": r["address"], "what": r["what"],
                "why_it_matters": (
                    "A change of use pays the Section 7.11 contribution only on the increase over the "
                    "lawful use at 1 January 2024, and you have to show what that use was. This is the "
                    "latest consent before then that names a use. Lodge a copy of it with your DA."),
                "check": "That it is for your tenancy, that the use started, and that nothing replaced it.",
            }
    return None


def _nothing(where: Place | None) -> dict:
    """Nothing found, which on a street that was read is an answer, and elsewhere is not."""
    if where and _covered(where):
        return {"found": 0, "in_short": f"No business application since {SINCE[:4]} was found at this address.",
                "limits": limits()}
    return {
        "found": None,
        "in_short": "This site is not in the snapshot, so nothing is known either way.",
        "why": ("It holds the streets of the CBD, the commercial strips and the industrial estates." if where else
                "Nothing is recorded under that lot number. Lots are renumbered when land is divided or "
                "joined, so send the street address as well."),
        "do_this": f"Search for the site on Council's DA Tracker: {CONTACT_INFO['da_tracker']}",
    }


def limits() -> list[str]:
    return [
        f"This is what Council's DA Tracker showed on {long_date(READ_ON)}. Anything lodged or decided "
        "since is not here.",
        f"It starts at {SINCE[:4]} and leaves out homes. An older consent can still be the one that counts: "
        "ask Council for the property's history.",
        "Several businesses can share an address or a lot, so check that a consent was for your tenancy.",
        "What Council decided before does not decide yours. Each application is assessed on its own merits.",
    ]
