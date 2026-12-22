"""Finding a site by its lot and plan number instead of its street address.

ROADMAP.md T7. Council and the state's address service can give one property two
street numbers (5 of the 21 real applications checked did not resolve by address),
and a rates notice, a lease and a Section 10.7 certificate all carry the lot and plan.

NSW Spatial Services' cadastre answers it: plan numbers are unique across the state, so
a lot and plan is one parcel or none. As in `addresses`, nothing here raises, a parcel
that is not in Lismore is refused, and `LISMORE_ADDRESS_LOOKUP=off` turns it off.

A strata plan is drawn as one outline for the building, with no lots, so a unit is
answered for its building and says so.
"""

import re
from dataclasses import dataclass, replace

from lismore_da_mcp import addresses

CADASTRE_LOT_URL = (
    "https://maps.six.nsw.gov.au/arcgis/rest/services/public/NSW_Cadastre/MapServer/9/query"
)

# Where to find the number, said wherever it is asked for.
WHERE_IT_IS = "It is on the rates notice, the lease or the Section 10.7 certificate."

_PLAN = re.compile(r"\b(DEPOSITED PLAN|STRATA PLAN|DP|SP)\s*[:.]?\s*0*(\d{1,8})\b")
_SECTION = re.compile(r"\bSEC(?:TION)?\s*[:.]?\s*(\d{1,3}[A-Z]?|[A-Z])\b")
_SLASHES = re.compile(r"(\w{0,6})\s*/\s*(?:(\w{0,3})\s*/)?")
_LOT = re.compile(r"\d{1,5}[A-Z]?|(?!PT)[A-Z]{1,2}\d{0,3}")
# "Lots 1-4": more than this is a subdivision, not a tenancy.
_LONGEST_RANGE = 20


@dataclass(frozen=True)
class Parcel:
    """One lot. `lot` is empty only for a strata plan named without a unit."""

    plan: str
    lot: str = ""
    section: str = ""

    @property
    def is_strata(self) -> bool:
        return self.plan.startswith("SP")

    @property
    def label(self) -> str:
        parts = [f"Lot {self.lot}" if self.lot else "", f"Section {self.section}" if self.section else "",
                 f"{self.plan[:2]} {self.plan[2:]}"]
        return " ".join(p for p in parts if p)


def parse_lot_dp(text: str) -> list[Parcel]:
    """The parcels named in "Lot 5 Section 3 DP 758615", "1/11350", "Lots 1 and 2 DP 11350".

    Empty when any part of it was not understood. A wrong lot is a real parcel somewhere
    else, so nothing is guessed from the part that was.
    """
    cleaned = " ".join((text or "").upper().replace(",", " , ").split())
    bare = re.fullmatch(r"(\w{1,6}/(?:\w{0,3}/)?)\s*(\d{3,8})", cleaned)
    if bare:
        cleaned = f"{bare.group(1)} DP {bare.group(2)}"
    plans = list(_PLAN.finditer(cleaned))
    if len(plans) != 1:
        return []
    kind = "SP" if plans[0].group(1)[0] == "S" else "DP"
    plan = f"{kind}{plans[0].group(2)}"
    rest = f"{cleaned[:plans[0].start()]} {cleaned[plans[0].end():]}".strip(" ,.")

    slashes = _SLASHES.fullmatch(rest)
    if slashes:
        lots, section = [slashes.group(1)], slashes.group(2) or ""
    else:
        found = _SECTION.search(rest)
        section = found.group(1) if found else ""
        lots = _lots(_SECTION.sub(" ", rest))
    if kind == "SP" and lots in ([], [""]):
        return [Parcel(plan)]
    if not lots or not all(_LOT.fullmatch(lot) for lot in lots):
        return []
    return [Parcel(plan, lot.lstrip("0") or lot, section) for lot in dict.fromkeys(lots)]


def lot_given(lot_dp: str | None, address: str | None) -> str:
    """The lot to find the site by: the one given, or one typed where an address goes."""
    lot, address = (lot_dp or "").strip(), (address or "").strip()
    return lot or (address if parse_lot_dp(address) else "")


def _lots(text: str) -> list[str]:
    """The lot numbers in what is left once the plan and section are out."""
    words = re.sub(r"\b(LOTS?|IN|OF|AND)\b|[,&.:]", " ", text)
    words = re.sub(r"\s*[-–]\s*", "-", words)
    lots: list[str] = []
    for word in words.split():
        ends = re.fullmatch(r"(\d+)-(\d+)", word)
        if ends and 0 < int(ends.group(2)) - int(ends.group(1)) < _LONGEST_RANGE:
            lots += [str(n) for n in range(int(ends.group(1)), int(ends.group(2)) + 1)]
        else:
            lots.append(word)
    return lots


def _features(**params) -> list[dict]:
    payload = addresses._get_json(CADASTRE_LOT_URL, {
        "outFields": "lotidstring,sectionnumber,planlabel",
        "outSR": "4326",
        "f": "json",
        **params,
    })
    if "error" in payload:
        raise addresses.LookupUnavailable(str(payload["error"].get("message", "cadastre error")))
    return payload.get("features") or []


def _refusal(text: str, error: str, note: str) -> dict:
    return {"error": error, "lot_dp": text, "note": note, "fallback": addresses.FALLBACK}


def resolve_lot(text: str) -> dict:
    """A lot and plan as one point, in the shape `addresses.resolve_address` returns."""
    if not addresses.lookup_enabled():
        return {"error": "Address lookup is switched off on this server.", "fallback": addresses.FALLBACK}
    parcels = parse_lot_dp(text)
    if not parcels:
        return _refusal(text, f"Could not read a lot and plan number from {text!r}.",
                        f"Write it as 'Lot 1 DP 11350' or 'Lot 5 Section 3 DP 758615'. {WHERE_IT_IS}")
    parcel = parcels[0]

    # The lot and the plan are both plain letters and digits by now, and both indexed
    # there: a query on the plan's label instead takes most of a minute.
    where = f"plannumber={parcel.plan[2:]}"
    if not parcel.is_strata:
        where += f" AND lotnumber='{parcel.lot}'"
    try:
        features = _features(where=where, returnGeometry="true")
    except addresses.LookupUnavailable as exc:
        return addresses._unavailable("land parcel service", exc)

    # A deposited plan and a strata plan can share a number.
    features = [f for f in features if f["attributes"].get("planlabel") == parcel.plan]
    sections = sorted({f["attributes"].get("sectionnumber") or "" for f in features})
    features = [f for f in features if (f["attributes"].get("sectionnumber") or "") == parcel.section]
    if not features and any(sections):
        return _refusal(text, f"{parcel.label} needs its section number.",
                        f"That plan has a Lot {parcel.lot} in sections {', '.join(s for s in sections if s)}. "
                        f"Send it as 'Lot {parcel.lot} Section {next(s for s in sections if s)} DP "
                        f"{parcel.plan[2:]}'.")
    rings = [ring for f in features for ring in (f.get("geometry") or {}).get("rings") or []]
    if not rings:
        return _refusal(text, f"No current NSW lot matched {parcel.label}.",
                        "Check the number. A lot that has since been subdivided or consolidated has a "
                        f"new one. {WHERE_IT_IS}")

    longitude, latitude = _inside(max(rings, key=lambda ring: abs(_area(ring))))
    confirm = "Check the lot and plan number against the rates notice: every number belongs to some lot."
    if parcel.is_strata and parcel.lot:
        confirm += " The state map shows the strata building and not the unit, so this is the building's answer."
    if len(parcels) > 1:
        others = ", ".join(replace(p, plan=parcel.plan).label for p in parcels[1:])
        confirm += f" Only {parcel.label} was read. Ask again for {others}."
    return {
        "match": {"addressString": parcel.label},
        "longitude": longitude,
        "latitude": latitude,
        "read_at": "a point inside the lot",
        "confirm": confirm,
    }


def lookup_zone(text: str) -> dict:
    """The zone of a lot. Same answer as `addresses.lookup_zone`, which refuses another council's."""
    return addresses.lookup_zone(text, resolve_lot(text))


def lookup_constraints(text: str) -> dict:
    """The constraints on a lot.

    The cadastre does not say which council a lot is in and one of the constraint layers
    does not either, so the zoning map is asked first.
    """
    resolved = resolve_lot(text)
    if "error" in resolved:
        return resolved
    try:
        zoned = addresses.zones_at(resolved["longitude"], resolved["latitude"])
    except addresses.LookupUnavailable as exc:
        return addresses._unavailable("zoning map service", exc)
    councils = {str(f.get("LGA_NAME") or "").title() for f in zoned} - {""}
    if not councils:
        return _refusal(text, f"The council area of {resolved['match']['addressString']} could not be "
                              "established.", "No zoning is mapped there, and these answers are only for Lismore.")
    lismore = addresses.LGA_NAME.title()
    resolved["match"]["council"] = lismore if lismore in councils else sorted(councils)[0]
    return addresses.lookup_constraints(text, resolved)


def lots_at(longitude: float, latitude: float) -> list[str]:
    """The cadastre's own ids ("1//DP11350") for the parcels at a point."""
    found = _features(geometry=f"{longitude},{latitude}", geometryType="esriGeometryPoint", inSR="4326",
                      spatialRel="esriSpatialRelIntersects", returnGeometry="false")
    return sorted({f["attributes"]["lotidstring"] for f in found if f["attributes"].get("lotidstring")})


# --- a point inside an outline ---------------------------------------------


def _area(ring: list) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:], strict=False)) / 2


def _crossings(ring: list, y: float) -> list[float]:
    """Where a horizontal line at `y` cuts the outline, left to right."""
    return sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                  for a, b in zip(ring, ring[1:], strict=False) if (a[1] > y) != (b[1] > y))


def _inside(ring: list) -> tuple[float, float]:
    """A point inside the outline, as near its middle as is certain.

    Not the centroid: on an L-shaped or battle-axe lot that can be the neighbour's.
    """
    low, high = min(p[1] for p in ring), max(p[1] for p in ring)
    widest = (0.0, ring[0][0], ring[0][1])
    for step in (4, 3, 5, 2, 6, 1, 7):
        y = low + (high - low) * step / 8
        cuts = _crossings(ring, y)
        for left, right in zip(cuts[::2], cuts[1::2], strict=False):
            # Middle heights come first, so a tie stays near the middle.
            if right - left > widest[0] * 1.0001:
                widest = (right - left, (left + right) / 2, y)
    return widest[1], widest[2]
