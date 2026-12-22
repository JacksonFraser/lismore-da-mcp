#!/usr/bin/env python3
"""Build the snapshot behind the `site_history` tool. ROADMAP.md U1.

    harvest   Read Council's DA Tracker street by street, then ask it what was lodged on
              each lot. Writes two files into tracker-cache/. Needs the scraping extra.
    build     Turn those files into src/lismore_da_mcp/data/site_history.json. Offline.
    notices   Read the page and the Notice of Determination of each decided change of use
              and refusal that has not been read, and add what they say to that file.

    python scripts/build_site_history.py harvest
    python scripts/build_site_history.py build --read-on 2026-12-22
    python scripts/build_site_history.py notices

The public server never reads the tracker. It answers from the committed file and says
the day it was read, so refresh it and move the date together, and the entry in
check_dated_facts.py with them.

What goes in the file is public record only: DA number, dates, Council's decision,
address, description and lot, and of a notice, which kinds of condition it had, the hours
it allowed and what it charged. Never its wording, an applicant, an officer or a contact detail, and
no application that is only about somebody's home. `is_business` decides that, and
`tests/test_site_history.py` holds the committed file to it.
"""

import argparse
import asyncio
import json
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from validate_against_tracker import BUSINESS_STREETS, CACHE, CASES_FILE  # noqa: E402

from lismore_da_mcp.data.conditions import ONLY_WHILE_BUILDING, TOPICS  # noqa: E402

OUT = ROOT / "src" / "lismore_da_mcp" / "data" / "site_history.json"
ROWS, LOTS = CACHE / "site_history_rows.json", CACHE / "site_history_lots.json"

# The streets validate_against_tracker.py reads, and the industrial ones it does not.
STREETS = [*BUSINESS_STREETS, "Holland", "Centenary", "Industry", "Gordon Blair", "Caniaba",
           "Newbridge", "Winterton", "River", "Rous", "Phyllis", "Cecil", "Sibley"]
SINCE = date(2011, 1, 1)

# ---------------------------------------------------------------------------
# Which applications are about a business
# ---------------------------------------------------------------------------

TRADE = re.compile(
    r"\bshops?\b|caf[eé]|resta?ur?ant|\bfood\b|kiosk|\bbar\b|\bpub\b|tavern|hotel|motel|\bclub\b|"
    r"business|commercial|\bretail|bulky goods|warehouse|industr|factory|\bgym|recreation(al)? facility|"
    r"child ?care|medical|health|dental|surgery|consulting|veterinary|workshop|brew(ery|ing|pub)|distill|"
    r"take ?away|salon|barber|hair|tattoo|clinic|pharmacy|\bmarkets?\b|festival|school|educat|hospital|"
    r"church|worship|funeral|depot|quarry|extractive|brothel|sex services|trading|hours of operation|"
    r"operating hours|24 hour|patrons?|\bseats?\b|alfresco|outdoor dining|nursery|service station|fuel|"
    r"sports?\b|racing|\bevents?\b|\bhall\b|entertainment|function (centre|room)|"
    r"storage (premises|facilit|units|sheds)|self.storage|tourist|accommodation|backpacker|showroom|"
    r"vehicle (repair|sales)|mechanic|car ?wash|distribution centre|bulk store|telecommunication|"
    r"community (facility|centre)|office|pylon|signage|advertis|plant\b|concrete|recycl|transport|"
    r"cinema|theatre|gallery|studio|radio|supermarket|bakery|butcher|bank\b|tenanc", re.I)
HOME = re.compile(
    r"dwelling|granny|carport|\bpool\b|garage|\bdeck\b|pergola|dual occ|town ?house|manufactured home|"
    r"verandah|patio|ensuite|residence|secondary|\bhouse\b", re.I)
CHANGE_OF_USE = re.compile(r"chang\w* (of|the|in) use|use of|\bto (a|an) |convert", re.I)
# Words a home application can carry too: a home office, a studio, an indoor plant room.
WEAK = {"office", "accommodation", "studio", "business", "tourist", "health", "plant", "workshop",
        "sport", "sports", "food", "event", "events", "fuel"}
# Council's own note on a record it opened by accident.
MISTAKE = re.compile(r"created in error", re.I)
NEITHER = re.compile(r"subdivision|boundary|\btrees?\b|\bfence|retaining|\bshed\b", re.I)


def kind(description: str) -> str:
    """'trade', 'home', or 'unclear' where the words settle neither."""
    trade = {m.group(0).lower() for m in TRADE.finditer(description)}
    home = HOME.search(description)
    if trade and (not home or CHANGE_OF_USE.search(description) or trade - WEAK):
        return "trade"
    return "home" if home or NEITHER.search(description) else "unclear"


def consent(da: str) -> str:
    """The application a modification belongs to: 2019/17 for 2019/17/2."""
    return da.rsplit("/", 1)[0]


def building(address: str) -> str:
    """The street address without the unit, floor or centre Council put in front of it."""
    hit = re.search(r"\d+[A-Z]?(-\d+[A-Z]?)? (?!Floor)[A-Z]\D*NSW \d{4}$", address)
    return hit.group(0) if hit else address


def businesses(rows: list[dict]) -> list[dict]:
    """The rows about a business, and the unclear ones at an address that has one.

    "Alterations and additions" at a shop is part of its history. The same words at an
    address with nothing else are somebody's house.
    """
    rows = [r for r in rows if not MISTAKE.search(r["description"])]
    trade = [r for r in rows if kind(r["description"]) == "trade"]
    sites = {building(r["address"]) for r in trade}
    consents = {consent(r["da"]) for r in trade}
    return trade + [r for r in rows if kind(r["description"]) == "unclear"
                    and (building(r["address"]) in sites or consent(r["da"]) in consents)]


# ---------------------------------------------------------------------------
# One row into one record
# ---------------------------------------------------------------------------

# On an application whose own page has been read: whether Council asked for more information,
# and whether it told the neighbours. Without them, nobody has looked.
WHILE_IT_DECIDED = ("asked_for_more", "neighbours_told")

# In order: "Deferred Commencement Consent" and "Surrender of Development Consent" both
# hold the word that the plain approvals are found by.
OUTCOMES = [
    ("surrender", "consent surrendered"),
    ("withdrawn", "withdrawn"),
    ("refus", "refused"),
    ("reject", "rejected without being assessed"),
    ("return", "rejected without being assessed"),
    ("deferred", "approved, with conditions to meet before it starts"),
    ("consent orders", "approved by the court"),
    ("upheld", "approved by the court"),
    ("consent", "approved"),
    ("approved", "approved"),
]


def outcome(determination: str | None) -> str:
    said = (determination or "").lower()
    if not said:
        return "not decided when read"
    return next((plain for word, plain in OUTCOMES if word in said), "unclear")


# "DA24/198 - ", and "DA24/318-2 - " or "DA15/63-03 - " on a modification.
_DA_NUMBER = re.compile(r"\bDA\s?\d+/\d+(\s?-\s?0?\d(?=\s+-))?(-0\d\b)?\s*[-:]?\s*", re.I)


def without_number(description: str) -> str:
    """The description without the DA number many of them open with."""
    text = " ".join(description.split())
    return re.sub(rf"^((WITHDRAWN|RETURNED)\s*-?\s*)?({_DA_NUMBER.pattern})?", "", text, flags=re.I)


def once(description: str) -> str:
    """The tracker runs a short title into the full description, often the same words.

    "Pub fitout Pub fitout and signage" is said once. A title that says something
    different stays, because it can be the only place the use is named.
    """
    text = without_number(description)
    for cut in range(min(80, len(text) - 1), 7, -1):
        if text[cut] == " " and text[cut + 1:].lower().startswith(text[:cut].rstrip(" -").lower()):
            return text[cut + 1:]
    return text


# A tenancy's number is not the street's: "Shop 10, 104A Molesworth", "7-9/98 Woodlark".
_UNIT = re.compile(r"\b(shops?|units?|suites?|tenanc(y|ies)|level|building|lots?)\s+\w+(\s*(,|&|and)\s*\w+(?=,?\s+\d))?,?|"
                   r"(?<!/)\b(\d+\s*&\s*)?[\w-]+\s*/\s*(?=\d)", re.I)
_NUMBERS = r"(?<![A-Z\d.-])(\d{1,4}[A-Z]?(?:\s*(?:[-,&/]|\band\b|\s)\s*\d+[A-Z]?)*)"


def other_addresses(description: str, address: str) -> list[str]:
    """Street numbers the description names that Council's address does not.

    Council files "133 135 Keen Street" under 133, and the state's address service only
    knows 135.
    """
    street = re.compile(_NUMBERS + r"\s+(" + "|".join(sorted(STREETS, key=len, reverse=True)) +
                        r")\s+(Street|St|Road|Rd|Avenue|Ave|Drive|Dr|Lane|Ln|Highway|Hwy)\b(?! South)", re.I)
    kinds = {"st": "Street", "rd": "Road", "ave": "Avenue", "dr": "Drive", "ln": "Lane", "hwy": "Highway"}
    found = []
    for hit in street.finditer(_UNIT.sub(" ", _DA_NUMBER.sub(" ", description))):
        numbers = re.sub(r"\s*-\s*", "-", hit.group(1).upper())
        road = f"{hit.group(2).title()} {kinds.get(hit.group(3).lower(), hit.group(3).title())}"
        for number in re.findall(r"\d+[A-Z]?(?:-\d+[A-Z]?)?", numbers):
            place = f"{number} {road}"
            if place.lower() not in address.lower() and place not in found:
                found.append(place)
    return found


def tidy(address: str) -> str:
    """'Unit 3 21 Conway Street LISMORE NSW 2480' as 'Unit 3, 21 Conway Street, Lismore'."""
    street = building(address)
    hit = re.fullmatch(r"(.+?)\s+([A-Z][A-Z' ]+)\s+NSW\s+\d{4}", street)
    if not hit:
        raise ValueError(f"an address in a new form: {address!r}")
    unit = address.removesuffix(street).strip()
    return ", ".join(p for p in (unit, hit.group(1), hit.group(2).title()) if p)


def iso(value: str | None) -> str | None:
    return datetime.strptime(value, "%d/%m/%Y").date().isoformat() if value else None


def notice_facts(case: dict) -> dict:
    """What tests/fixtures/tracker_cases.json has read off the notice, in a few words."""
    council = case.get("council") or {}
    if not council.get("notice"):
        return {}
    facts = {}
    if council.get("s711_total") is not None:
        facts["section_7_11"] = council["s711_total"]
    payable = council.get("s64_payable", council.get("s64_total"))
    if payable is not None:
        facts["section_64"] = payable
    if council.get("flood_evacuation_plan"):
        facts["flood_evacuation_plan"] = True
    if council.get("hours_conditioned"):
        facts["hours"] = "limited by a condition"
    return facts


# ---------------------------------------------------------------------------
# One notice into the kinds of condition it had
# ---------------------------------------------------------------------------

# What is printed after the last condition: advice, appeal rights and a signature.
_AFTER_THE_CONDITIONS = re.compile(
    r"(Reasons? for (the )?(Conditions|Imposing|Decision)|Information (to|for) applicant|Advisory notes?|"
    r"Right of appeal|Signed on behalf|Before you Dig|General advisory|Dictionary|Notes? to applicant)", re.I)
_PAGE_FURNITURE = re.compile(r"^DA\d+\.|Page \d+ of \d+|^-\s*\d+\s*-$")
_NUMBERED = re.compile(r"(\d{1,3})([.)]?)(?:\s+(.*))?")


# A covering letter can have a numbered list of its own, ahead of the conditions.
_THE_REAL_FIRST = re.compile(
    r"1[.)]?\s+(In granting|The (proposed |approved )?(development|use|proposal|building|operation))", re.I)


def _starts(lines: list[str], i: int, reached: int) -> tuple[int, str] | None:
    """How many numbers on from the last condition this line is, and its words. None where it is not one."""
    hit = _NUMBERED.fullmatch(lines[i])
    if not hit:
        return None
    ahead, rest = int(hit.group(1)) - reached, hit.group(3) or ""
    if not rest:
        # Alone on its line it is a page number, if the condition itself is just below.
        is_page = any(re.match(rf"{hit.group(1)}[.)]?\s+[A-Z]", line) for line in lines[i + 1:i + 9])
        return (ahead, rest) if ahead == 1 and not is_page else None
    if ahead == 1:
        return (ahead, rest) if hit.group(2) or rest[0].isupper() else None
    return (ahead, rest) if reached and 1 < ahead < 5 and rest[0].isupper() and len(rest) > 11 else None


def conditions_in(text: str) -> list[tuple[str, str]]:
    """Each numbered condition of a notice, as its heading and what it says.

    Counts up from one, so a list inside a condition, a clause number or a year is not
    taken for the next. A few missing are stepped over: a number is sometimes run onto the
    end of a heading, and everything after it would go with it. The last one is cut short,
    because the advice after it is not a condition and mentions everything.
    """
    lines = [" ".join(line.split()) for line in text.splitlines()]
    lines = [line for line in lines if line and not _PAGE_FURNITURE.search(line)]
    found: list[list[str]] = []
    inside, reached = False, 0
    for i, line in enumerate(lines):
        if 0 < reached < 5 and _THE_REAL_FIRST.match(line):
            found, inside, reached = [], False, 0
        start = _starts(lines, i, reached)
        if start:
            before = lines[i - 1] if i else ""
            is_heading = len(before) < 70 and not before.startswith("Reason")
            if inside and is_heading and found[-1][1].endswith(" " + before):
                found[-1][1] = found[-1][1].removesuffix(before)
            found.append([before if is_heading else "", start[1]])
            inside, reached = True, reached + start[0]
        elif inside and _AFTER_THE_CONDITIONS.match(line):
            inside = False
        elif inside:
            found[-1][1] += " " + line
    if found:
        last = found[-1][1]
        reason = re.search(r"Reasons?\s*:", last, re.I)
        found[-1][1] = last[:reason.start() + 350] if reason else last[:900]
    return [(heading, said) for heading, said in found]


def topics_of(text: str) -> list[str]:
    """The kinds of condition in a notice, by their keys in `data/conditions.py`.

    The first condition is always the list of approved plans, which names people and firms,
    so it is never looked at.
    """
    held = set()
    for heading, said in conditions_in(text)[1:]:
        squashed = re.sub(r"\s+", "", unicodedata.normalize("NFKC", f"{heading} {said}")).lower()
        building_only = re.search(ONLY_WHILE_BUILDING, squashed)
        held |= {key for key, topic in TOPICS.items()
                 if re.search(topic["says"], squashed) and not (building_only and key in ("hours", "noise"))}
    return [key for key in TOPICS if key in held]


def record(row: dict, cases: dict) -> dict:
    decided = outcome(row["determination"])
    out = {
        "da": row["da"],
        "lodged": iso(row["lodged"]),
        "decided": iso(row["determined"]),
        "outcome": decided,
        "address": tidy(row["address"]),
        "what": once(row["description"]),
    }
    if decided == "unclear":
        out["council_says"] = row["determination"]
    also = other_addresses(row["description"], row["address"])
    if also:
        out["also_at"] = also
    notice = notice_facts(cases.get(row["da"], {}))
    if notice:
        out["notice"] = notice
    return out


def by_lot(kept: list[dict], lots: dict) -> dict[str, list[str]]:
    """The applications on each lot, from both things that say so.

    The tracker files an application under the lots of its day, and the maps only know
    today's: a site joined into one lot last year has no applications under its new number.
    So an application also goes under the lot its address is on now.
    """
    held = {r["da"] for r in kept}
    found = {lot: {da for da in das if da in held} for lot, das in lots["tracker"].items()}
    for r in kept:
        for lot in lots["addresses"].get(re.sub(r" NSW \d{4}$", "", building(r["address"])), []):
            found.setdefault(lot, set()).add(r["da"])
    return {lot: sorted(das, key=_in_order) for lot, das in sorted(found.items()) if das}


def _in_order(da: str) -> list[int]:
    return [int(n) for n in da.split("/")]


def add_what_was_read(applications: list[dict], read: dict[str, dict]) -> None:
    """Put what each page and notice said on its application. What is already known of one stays."""
    for a in applications:
        found = read.get(a["da"])
        if not found:
            continue
        a |= {key: found[key] for key in WHILE_IT_DECIDED if key in found}
        if found.get("notice"):
            a["notice"] = a.get("notice", {}) | found["notice"]


def already_read(applications: list[dict]) -> dict[str, dict]:
    """What an earlier reading put on them. A notice does not change, so it is read once."""
    return {a["da"]: {key: a[key] for key in (*WHILE_IT_DECIDED, "notice") if key in a} for a in applications}


def snapshot(rows: list[dict], lots: dict, read_on: date, cases: dict, before: dict | None = None) -> dict:
    kept = sorted(businesses(rows), key=lambda r: _in_order(r["da"]))
    applications = [record(r, cases) for r in kept]
    add_what_was_read(applications, already_read((before or {}).get("applications", [])))
    return {
        "read_on": read_on.isoformat(),
        "since": SINCE.isoformat(),
        "streets": sorted(STREETS),
        "applications": applications,
        "lots": by_lot(kept, lots),
    }


def write(data: dict) -> None:
    """One application to a line, so a refresh reads as a diff of applications."""
    def block(items) -> str:
        return ",\n".join(f"  {item}" for item in items)

    head = {k: data[k] for k in ("read_on", "since", "streets")}
    text = json.dumps(head, ensure_ascii=False)[:-1]
    text += ',\n "applications": [\n' + block(json.dumps(a, ensure_ascii=False) for a in data["applications"]) + "\n ]"
    text += ',\n "lots": {\n' + block(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in data["lots"].items()) + "\n }\n}\n"
    OUT.write_text(text)


# ---------------------------------------------------------------------------
# Reading the tracker
# ---------------------------------------------------------------------------

async def harvest() -> None:
    from validate_against_tracker import _browser, _search, parse_listing  # noqa: PLC0415

    from lismore_da_mcp import addresses, parcels  # noqa: PLC0415

    pw, browser, ctx = await _browser()
    page = await ctx.new_page()
    rows: dict[str, dict] = {}
    lots: dict[str, dict[str, list[str]]] = {"tracker": {}, "addresses": {}}
    try:
        for street in STREETS:
            found = parse_listing(await _search(page, streetName=street))
            print(f"  {street}: {len(found)}", file=sys.stderr)
            rows |= {r["da"]: r for r in found
                     if r["lodged"] and date.fromisoformat(iso(r["lodged"]) or "") >= SINCE}
        ROWS.write_text(json.dumps(list(rows.values()), indent=1))

        for address in sorted({building(r["address"]) for r in businesses(list(rows.values()))}):
            at = addresses.resolve_address(tidy(address))
            if "error" in at:
                continue
            here = parcels.lots_at(at["longitude"], at["latitude"])
            lots["addresses"][re.sub(r" NSW \d{4}$", "", address)] = here
            for lot in here:
                number, section, plan = lot.split("/")
                # The tracker does not take a section, so a lot in one cannot be asked for.
                if section or lot in lots["tracker"]:
                    continue
                where = {"strataPlan": plan[2:]} if plan.startswith("SP") else \
                    {"planNumber": plan[2:], "lotNumber": number}
                lots["tracker"][lot] = [r["da"] for r in parse_listing(await _search(page, **where))]
        LOTS.write_text(json.dumps(lots, indent=1))
    finally:
        await browser.close()
        await pw.stop()


def worth_reading(applications: list[dict]) -> list[dict]:
    """The decided ones about a new use, and every refusal, that nobody has read yet."""
    from lismore_da_mcp import precedents, site_history  # noqa: PLC0415

    of_a_kind = {r["da"] for g in precedents.every_group() for r in g.records}
    return [a for a in applications
            if a["da"].endswith("/1") and a["decided"] and "asked_for_more" not in a
            and (a["outcome"] == "refused" or (a["outcome"].startswith("approved") and (
                a["da"] in of_a_kind or site_history.CHANGE_OF_USE.search(a["what"]))))]


def what_a_page_says(detail: str, notices: list[str], outcome: str) -> dict:
    """Facts only, from an application's page and the text of its notice."""
    found: dict = {"asked_for_more": "Additional Information Request" in detail,
                   "neighbours_told": "Adjoining Owner Notification" in detail}
    held = topics_of("\n".join(notices)) if outcome.startswith("approved") else []
    if held:
        found["notice"] = {"conditions": held} | ({"hours": "limited by a condition"} if "hours" in held else {})
    return found


async def notices() -> None:
    """Add what the notices say. The hours are left for a person to copy out of the notice."""
    import fitz  # noqa: PLC0415
    from validate_against_tracker import fetch  # noqa: PLC0415

    data = json.loads(OUT.read_text())
    wanted = {a["da"]: a for a in worth_reading(data["applications"])}
    read = {}
    for da, got in (await fetch(list(wanted))).items():
        texts = []
        for doc in got["documents"]:
            if re.search(r"determination|consent notice|refus", doc["name"], re.I) and "Cover Letter" not in doc["name"]:
                with fitz.open(CACHE / da.replace("/", "-") / doc["file"]) as pdf:
                    texts.append("\n".join(page.get_text() for page in pdf))
        read[da] = what_a_page_says(got["detail"], texts, wanted[da]["outcome"])
    add_what_was_read(data["applications"], read)
    write(data)
    print(f"{len(read)} of {len(wanted)} read")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("mode", choices=["harvest", "build", "notices"])
    parser.add_argument("--rows", type=Path, default=ROWS)
    parser.add_argument("--lots", type=Path, default=LOTS)
    parser.add_argument("--read-on", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    if args.mode == "harvest":
        CACHE.mkdir(exist_ok=True)
        asyncio.run(harvest())
        return 0
    if args.mode == "notices":
        asyncio.run(notices())
        return 0
    data = snapshot(json.loads(args.rows.read_text()), json.loads(args.lots.read_text()), args.read_on,
                    json.loads(CASES_FILE.read_text())["cases"],
                    json.loads(OUT.read_text()) if OUT.exists() else None)
    write(data)
    print(f"{len(data['applications'])} applications, {len(data['lots'])} lots, "
          f"{OUT.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
