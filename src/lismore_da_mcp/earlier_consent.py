"""Whether Council has already approved this kind of business at the site.

If it has, the first question for the Duty Planner is whether that consent can be used,
because a yes can remove the whole application. Being wrong is expensive the other way: a
business told it may not need a DA might sign a lease on it. So this only ever leads to a
question, and it looks for reasons to stay quiet:

* only an approval of the use itself. "Seating for the existing cafe" shows that there was
  a café and approves none;
* only what the description changed the use *to*;
* every kind of business proposed has to be in it, so a consent for a café is not raised
  with somebody opening a café and bar;
* not one that was refused, withdrawn, surrendered, or only ever for a limited time;
* not one for another unit, or on the lot next door;
* not one that a later approval changed to something else.

It reads descriptions, so it misses some. A miss leaves the brief as it was.
"""

import re
from dataclasses import dataclass, field

from lismore_da_mcp.activities import kinds
from lismore_da_mcp.data.notices import HOURS
from lismore_da_mcp.data.site_history import APPLICATIONS
from lismore_da_mcp.site_history import CHANGE_OF_USE, Site, long_date, number

_USE_AS = re.compile(r"\buse\s+(?:of\s+)?(?:the\s+|part\s+|shops?\s+|an?\s+|unit\s+)[^.;]*?(?<!well )\bas\b", re.I)
# What follows describes the fitout, the building or the neighbour, and not the use.
_THE_REST = re.compile(r"\b(?:with|and associated|associated|ancillary|adjacent|existing|approved|incorporating|"
                       r"inclusive|including|comprising|for the (?:purposes? of )?(?:a )?(?:storage|seating)|in association|from)\b|[.;:]",
                       re.I)
# Room given over to what is already there, which is not a business of its own.
_ONLY_ROOM = re.compile(r"^(?:an? )?(?:seating|storage\b(?! premises)|car ?park)", re.I)
# "The use of part of the building as a cafe", at the end of a long list, is a hardware
# store with a cafe in it.
_NEAR_THE_START = 200
_FOR_A_TIME = re.compile(r"\btemporary\b|\btrial\b|limited time|\btime period\b|period (?:only|of)\b|year (?:consent|approval)", re.I)
_CHANGES_A_CONSENT = re.compile(r"\bs(ec|ection)?\.? ?(4\.5[56]|96)|modif", re.I)

# "Shops 10, 11 and 12", "Unit 3", "Shops 7 – 9", and not the 21 of "Unit 3, 21 Conway Street".
_UNIT = re.compile(r"\b(?:shops?|units?|suites?|tenanc(?:y|ies)(?: no\.?)?)\s+"
                   r"(\d+(?:\s*,\s*\d+)*\s*(?:and|&)\s*\d+|\d+\s*[-–]\s*\d+|\d+)", re.I)
# "4 & 5/121 Keen Street", "15-17/98 Woodlark Street".
_UNIT_SLASH = re.compile(r"(?<![/\d])(\d+(?:\s*[-–&,]\s*\d+)*)\s*/\s*\d+[A-Z]?(?:\s*-\s*\d+)?\s+[A-Z]", re.I)
_SLASHES = re.compile(r"\b(\d+)/\d+\b")


@dataclass(frozen=True)
class Consent:
    """An approval of the same kind of business at the same site."""

    da: str
    use: str
    approved: str
    units: frozenset[int] = frozenset()
    hours: str = ""
    # Changes Council has approved to it, and other approvals of the same kind here.
    changed_by: list[str] = field(default_factory=list)
    others: list[str] = field(default_factory=list)
    # A later approval of something else here, where it may or may not be the same space.
    later: str = ""


def approved_uses(what: str) -> list[str]:
    """The uses a description says were approved: what it was changed *to*, in its words."""
    found = []
    pieces = CHANGE_OF_USE.split(what)
    for piece in pieces[1:]:
        before, to, after = re.sub(r"\bfrom\b.*?(?=\bto\b)", "", piece, count=1, flags=re.I).partition(" to ")
        if to and len(before) < 160:
            found.append(_THE_REST.split(after, maxsplit=1)[0])
    if not found:
        found = [_THE_REST.split(what[hit.end():], maxsplit=1)[0] for hit in _USE_AS.finditer(what)
                 if hit.start() < _NEAR_THE_START]
    # "(small bar area for tasting purposes only)" is a bottle shop's counter.
    found = [re.sub(r"\([^)]*\bonly\b[^)]*\)?", " ", f).strip(" ,-") for f in found]
    return [f for f in found if f and not _ONLY_ROOM.search(f)]


def uses_left(what: str) -> str:
    """What the description says the use was changed *from*."""
    return " / ".join(m.group(1) for m in re.finditer(r"\bfrom\b(.*?)\bto\b", what, re.I))


def units_named(text: str) -> frozenset[int]:
    """The unit or shop numbers in an address or a description, with "7 – 9" as all three."""
    spans = [m.group(1) for pattern in (_UNIT, _UNIT_SLASH) for m in pattern.finditer(text)]
    spans += _SLASHES.findall(re.sub(r"\bDA\s?\d+/\d+", " ", text))
    found: set[int] = set()
    for span in spans:
        for low, high in re.findall(r"(\d+)\s*[-–]\s*(\d+)", span):
            if 0 < int(high) - int(low) < 30:
                found |= set(range(int(low), int(high) + 1))
        found |= {int(n) for n in re.findall(r"\d+", span)}
    return frozenset(found)


# "Cafe or restaurant" would misreport a consent for a cafe. The other kinds name one thing.
_SAID_IN_ITS_OWN_WORD = {"cafe or restaurant", "bar", "hairdresser or barber", "shop"}


def _names(what: str, proposed: dict[str, str], typed: str) -> str:
    """The word the approval uses for the business proposed, or "" where it is another kind."""
    for use in approved_uses(what):
        approved = kinds(use)
        if proposed and set(proposed) <= set(approved):
            kind = next(iter(proposed))
            return approved[kind] if kind in _SAID_IN_ITS_OWN_WORD else kind
        # A business this has no kind for ("florist") only matches its own name.
        if not proposed and len(typed) > 4 and re.search(rf"\b{re.escape(typed)}s?\b", use, re.I):
            return typed
    return ""


def _units_of(record: dict) -> frozenset[int]:
    return units_named(record["address"]) | units_named(record["what"])


def _only_for_a_time(r: dict) -> bool:
    """Whether the consent was to end, by its description or by a condition on it."""
    return bool(_FOR_A_TIME.search(r["what"])) or "time_limit" in r.get("notice", {}).get("conditions", [])


def find(proposed_use: str, site: Site | None) -> Consent | None:
    """The newest consent worth asking about, or None."""
    if not site:
        return None
    typed = " ".join(proposed_use.lower().split())
    proposed = kinds(typed)
    asked_units = units_named(site.asked)
    here = [APPLICATIONS[da] for da, how in site.found.items() if how in ("address", "lot")]
    here.sort(key=lambda r: r["decided"] or "", reverse=True)
    given_up = {_consent(r["da"]) for r in here if r["outcome"] == "consent surrendered"}

    same: list[tuple[dict, str, frozenset[int]]] = []
    later = ""
    gone: list[frozenset[int]] = []
    for r in here:
        if not r["outcome"].startswith("approved") or _CHANGES_A_CONSENT.search(r["what"]):
            continue
        units = _units_of(r)
        if asked_units and units and not asked_units & units:
            continue
        # Newest first, so this has already seen anything that replaced it.
        if any(not later or not units or later & units for later in gone):
            continue
        if proposed and set(proposed) & set(kinds(uses_left(r["what"]))):
            gone.append(units)
        word = _names(r["what"], proposed, typed)
        if not word and not same and approved_uses(r["what"]):
            # A new use for the same units replaces the old one. With no units to go by, it
            # may be next door, so it is mentioned and not decided.
            if units:
                gone.append(units)
            else:
                later = later or r["da"]
        if word and _consent(r["da"]) not in given_up and not _only_for_a_time(r):
            same.append((r, word, units))
    if not same:
        return None

    newest, word, units = same[0]
    return Consent(
        da=newest["da"], use=word, approved=newest["decided"],
        # "Storage in units 7 and 8 and a depot in 11 and 12" does not say which are asked about.
        units=units if len(kinds(" / ".join(approved_uses(newest["what"])))) < 2 else frozenset(),
        hours=HOURS.get(newest["da"]) or newest.get("notice", {}).get("hours", ""),
        changed_by=[r["da"] for r in here if _consent(r["da"]) == _consent(newest["da"]) and r["da"] != newest["da"]
                    and r["outcome"].startswith("approved")],
        later=later,
        others=[r["da"] for r, _, _ in same[1:]],
    )


def refusals(proposed_use: str, site: Site | None) -> list[dict]:
    """Refusals here of any part of what is proposed, newest first.

    Wider than `find`, because it costs less to be wrong: "a small bar was refused here" is
    worth reading before opening a cafe and small bar, on the lot next door too. Not one that
    Council approved later.
    """
    if not site:
        return []
    proposed, asked_units = kinds(proposed_use), units_named(site.asked)
    approved = find(proposed_use, site)
    found = []
    for da in site.found:
        r = APPLICATIONS[da]
        units = _units_of(r)
        if (r["outcome"] == "refused"
                and set(proposed) & {kind for use in approved_uses(r["what"]) for kind in kinds(use)}
                and not (asked_units and units and not asked_units & units)
                and not (approved and approved.approved > r["decided"])):
            found.append(r)
    return sorted(found, key=lambda r: r["decided"], reverse=True)


def _consent(da: str) -> str:
    return da.rsplit("/", 1)[0]


def ask(consent: Consent) -> dict:
    """The question about this consent, in the fields a Duty Planner question has."""
    unit = ""
    if consent.units:
        many = sorted(consent.units)
        listed = str(many[0]) if len(many) == 1 else f"{', '.join(map(str, many[:-1]))} and {many[-1]}"
        unit = f" in unit{'s' if len(many) > 1 else ''} {listed}"
    da = number(consent.da)
    what = f"{da} ({consent.use}{unit}, approved {long_date(consent.approved)})"
    # Only real hours can be asked about. "Limited by a condition" says to go and read it.
    hours = f" Its hours are {consent.hours}. Can they be changed?" if re.search(r"\d", consent.hours) else ""
    later = f" {number(consent.later)} approved something else here later. Which one applies?" if consent.later else ""
    why = ("A consent stays with the premises, so if this one covers you there may be no change of use to "
           "apply for. It only allows what it approved: that space, that use and its conditions. It can also "
           "have lapsed, if it was never acted on, and the fitout can still need its own approval.")
    if consent.hours and not hours:
        why += " It limits the hours, so read that condition."
    if consent.changed_by:
        why += f" It has been changed since, by {_and(consent.changed_by)}."
    if consent.others:
        why += f" Council also approved the same kind of business here in {_and(consent.others)}."
    asked = f"Does {what} cover my tenancy, is it still in force, and can I trade under it?{hours}{later}"
    return {
        "question": f"Does {what} cover this tenancy, is it still in force, and can the business trade under "
                    f"it?{hours}{later}",
        "why_it_matters": why,
        "ask_it_as": asked,
        "on_paper": asked,
    }


def _and(das: list[str]) -> str:
    names = [number(da) for da in das]
    if len(names) > 3:
        names = [*names[:3], f"{len(names) - 3} more"]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
