"""What Council did with other applications for the same kind of business. ROADMAP.md U2.

The nearest thing to a precedent is a real decision that can be looked up, so the answer is
those decisions, by DA number, with a count and the time they took. What it must not become
is a forecast:

* most applications that reach a decision are approved, whatever they are for, so a run of
  approvals is never given as a chance;
* fewer than three is said to be too few, and nothing is summed up from them;
* what was refused or did not reach a decision is listed first, and matched more loosely:
  leaving one out costs more than showing one that turns out to be different.

An application is found by the tracker's one-line description of it. What Council asked of
it comes from its page and its Notice of Determination, for the ones that have been read, and
is always given with how many that was: "on 9 of 11", never "Council requires".
"""

import re
from dataclasses import dataclass

from lismore_da_mcp.activities import also_called, kinds
from lismore_da_mcp.data.activities import NEAR_KINDS
from lismore_da_mcp.data.conditions import TOPICS
from lismore_da_mcp.data.contacts import CONTACT_INFO
from lismore_da_mcp.data.notices import HOURS, WHY_REFUSED
from lismore_da_mcp.data.site_history import APPLICATIONS, READ_ON, SINCE
from lismore_da_mcp.earlier_consent import approved_uses
from lismore_da_mcp.site_history import days_to_decide, long_date, middle_wait_by_request, number, shown
from lismore_da_mcp.timing import changes_of_use, spread

ENOUGH = 3
# Three in four of five is a guess. Fewer than this get their shortest and longest instead.
ENOUGH_FOR_A_SPREAD = 8
EXAMPLES = 5

# Where the name the records are sorted by is not what is in the list.
_SAY = {"self storage": "storage premises", "gym": "gym or indoor recreation facility"}

# Work on a business that is already there is not somebody trying to open one.
_ALREADY_THERE = re.compile(r"\balterations?\b|\badditions?\b|\bexisting (?:cafe|restaurant|gym|shop|office)", re.I)


@dataclass(frozen=True)
class Group:
    """Every new application for one kind of business, newest first."""

    kind: str
    records: list[dict]

    @property
    def name(self) -> str:
        return _SAY.get(self.kind, self.kind)

    @property
    def approved(self) -> list[dict]:
        # One given up later was approved first.
        return [r for r in self.records if r["outcome"].startswith(("approved", "consent surrendered"))]

    @property
    def refused(self) -> list[dict]:
        return [r for r in self.records if r["outcome"] == "refused"]

    @property
    def undecided(self) -> list[dict]:
        return [r for r in self.records if r not in self.approved and r not in self.refused]

    @property
    def days(self) -> list[int]:
        return [d for d in map(days_to_decide, self.records) if d is not None]

    @property
    def notices(self) -> list[dict]:
        """The approvals whose conditions have been read."""
        return [r for r in self.approved if r.get("notice", {}).get("conditions")]

    def conditions(self) -> list[tuple[str, int]]:
        """Each kind of condition and how many of the notices had it, the most common first."""
        counts = {key: sum(key in r["notice"]["conditions"] for r in self.notices) for key in TOPICS}
        return sorted(((key, n) for key, n in counts.items() if n), key=lambda found: -found[1])


def _kinds_of(record: dict) -> set[str]:
    what = record["what"]
    found = {kind for use in approved_uses(what) for kind in {*kinds(use), *also_called(use)}}
    if not found and not record["outcome"].startswith("approved") and not _ALREADY_THERE.search(what):
        found = {*kinds(what), *also_called(what)}
    return found


_OF_KIND: dict[str, list[dict]] = {}
for _record in APPLICATIONS.values():
    if _record["da"].endswith("/1"):
        for _kind in _kinds_of(_record):
            _OF_KIND.setdefault(_kind, []).append(_record)


def group(kind: str) -> Group:
    return Group(kind, sorted(_OF_KIND.get(kind, []), key=lambda r: r["lodged"] or "", reverse=True))


def every_group() -> list[Group]:
    return [group(kind) for kind in sorted(_OF_KIND)]


def groups(proposed_use: str) -> list[Group]:
    """One for each kind of business named: "cafe and small bar" is a cafe and a bar."""
    return [group(kind) for kind in kinds(proposed_use)]


def near(kind: str) -> list[Group]:
    """The kinds like this one that have enough to learn from."""
    alike = next((set_ for set_ in NEAR_KINDS if kind in set_), ())
    return [g for other in alike if other != kind for g in [group(other)] if len(g.records) >= ENOUGH]


def in_a_line(found: Group, waits: bool = True) -> str:
    """The count and the wait, in a sentence each. Empty where there are too few to sum up."""
    if len(found.records) < ENOUGH:
        return ""
    line = f"{len(found.records)} applications to open one since {SINCE[:4]}, on the streets read: {_outcomes(found)}."
    if waits and len(found.days) >= ENOUGH_FOR_A_SPREAD:
        took = spread(found.days)
        line += (f" The middle one took {took['median_days']} days, and three in four were decided within "
                 f"{took['three_quarters_decided_within_days']}.")
    elif waits and len(found.days) >= ENOUGH:
        line += f" They took from {min(found.days)} to {max(found.days)} days."
    return line


def _outcomes(found: Group) -> str:
    counts = {"approved": len(found.approved)}
    for r in [*found.refused, *found.undecided]:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    return ", ".join(f"{n} {what}" for what, n in counts.items() if n)


def find(proposed_use: str, street: str = "") -> dict:
    """The answer the `find_precedents` tool gives."""
    asked = " ".join(proposed_use.split())
    found = groups(asked)
    answer: dict = {"asked_about": asked, "read_on": long_date(READ_ON)}
    if not found:
        return answer | {
            "found": None,
            "in_short": f"'{asked}' is not a kind of business these records are sorted by, so nothing was looked for.",
            "kinds_to_ask_about": sorted(k for k, held in _OF_KIND.items() if len(held) >= ENOUGH),
            "do_this": "Ask again with the nearest of those, and tell the applicant that is what you did.",
        }
    answer["found"] = len({r["da"] for g in found for r in g.records})
    answer["what_happened"] = [_told(g, street) for g in found]
    if len(found) > 1:
        answer["read_together"] = ("Each kind is counted on its own. A business that is both is judged on both, "
                                   "and the harder one to approve decides it.")
    answer["how_to_use_it"] = _how_to_use_it()
    return answer


def expect(found: Group) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    """The conditions on most of the notices read, and the ones on at least a quarter of them.

    Both empty where fewer than three have been read.
    """
    read = len(found.notices)
    if read < ENOUGH:
        return [], []
    counted = found.conditions()
    return ([(key, n) for key, n in counted if n * 2 > read],
            [(key, n) for key, n in counted if n * 4 >= read >= n * 2])


# Said of every approval that involves building, so they tell nobody about their own business.
_ON_ANY = ("construction_certificate", "occupation_certificate")


def conditions_in_a_line(found: Group, leave_out: tuple[str, ...] = (), most: int = 6) -> str:
    """The kinds of condition on most of the notices read, with the count. Empty where too few were."""
    usual = [(key, n) for key, n in expect(found)[0] if key not in (*_ON_ANY, *leave_out)][:most]
    if not usual:
        return ""
    said = ", ".join(f"{TOPICS[key]['name'][0].lower()}{TOPICS[key]['name'][1:]} ({n})" for key, n in usual)
    return f"{said}, out of {len(found.notices)} notices read"


def _what_council_asked(found: Group) -> dict:
    """What came with the approvals: the conditions, the hours, and what happened on the way."""
    read = found.notices
    if len(read) < ENOUGH:
        return {"notices_read": f"{len(read)} of {len(found.approved)} approvals. That is too few to say what "
                                "to expect, so the conditions on each are with it above."}
    most, some = expect(found)
    years = sorted(r["decided"][:4] for r in read if r["decided"])
    asked: dict = {
        "notices_read": f"{len(read)} of {len(found.approved)} approvals, decided from {years[0]} to {years[-1]}.",
        "on_most_of_them": [{"condition": TOPICS[key]["name"], "on": f"{n} of {len(read)}", "do": TOPICS[key]["do"]}
                            for key, n in most],
    }
    if some:
        asked["on_some"] = [f"{TOPICS[key]['name']} ({n} of {len(read)})" for key, n in some]
    hours = [f"{number(r['da'])}, {r['address']}: {HOURS[r['da']]}" for r in read if r["da"] in HOURS]
    if hours:
        asked["hours_approved"] = hours[:EXAMPLES]
    asked["read_it_as"] = ("What Council has done, not a rule. The building and the site decide a good deal of it. "
                           "Flood, noise and sign conditions are more common on newer notices than on old ones.")
    return asked


def _on_the_way(found: Group) -> str:
    """How often Council asked for more, or told the neighbours, on the ones whose page was read."""
    read = [r for r in found.records if "asked_for_more" in r]
    if len(read) < ENOUGH:
        return ""
    asked, told = (sum(r[key] for r in read) for key in ("asked_for_more", "neighbours_told"))
    return (f"Council asked for more information on {asked or 'none'} of the {len(read)} looked at, and told the "
            f"neighbours about {told or 'none'}.")


def _told(found: Group, street: str) -> dict:
    told: dict = {"kind": found.name}
    stopped = [*found.refused, *found.undecided]
    if len(found.records) < ENOUGH:
        n = len(found.records)
        told["in_short"] = (f"{'None' if not n else 'Only ' + str(n)} found, which is too few to say what Council "
                            "usually does.")
        told["applications"] = [_example(r, each_condition=True) for r in found.records]
        alike = near(found.kind)
        if alike:
            told["not_the_same_but_close"] = [
                {"kind": g.name, "in_short": in_a_line(g),
                 "read_these": [_example(r) for r in [*g.refused, *g.undecided, *g.approved][:EXAMPLES - 2]]}
                for g in alike]
        return told
    told["in_short"] = in_a_line(found)
    if stopped:
        told["look_at_first"] = [_example(r) for r in stopped]
        told["why_first"] = _why_first(stopped)
    if len(found.days) >= ENOUGH_FOR_A_SPREAD:
        told["how_long_they_took"] = spread(found.days)
    approved = sorted(found.approved, key=lambda r: not _on(street, r)) if street else found.approved
    told["latest_approved"] = [_example(r, each_condition=len(found.notices) < ENOUGH) for r in approved[:EXAMPLES]]
    if len(approved) > EXAMPLES:
        told["the_rest"] = [number(r["da"]) for r in approved[EXAMPLES:]]
    told["what_council_asked_of_them"] = _what_council_asked(found)
    on_the_way = _on_the_way(found)
    if on_the_way:
        told["while_it_decided"] = on_the_way
    return told


def _why_first(stopped: list[dict]) -> str:
    known = any(r["da"] in WHY_REFUSED for r in stopped)
    return ("These did not end in an approval. " + (
        "Where Council's reasons are given, deal with each of them in your own application. " if known else "")
        + ("For the rest, ask" if known else "Council's reasons are not in this record, so ask") + " the Duty Planner "
        "what the problem was.")


def _on(street: str, record: dict) -> bool:
    return bool(re.search(rf"\b{re.escape(street.strip())}\b", record["address"], re.I))


def _example(record: dict, each_condition: bool = False) -> dict:
    example = shown(record, "address")
    if not each_condition:
        # Thirty lists of conditions say less than the count of them does.
        notice = example.get("the_notice_of_determination", {})
        notice.pop("conditions", None)
        if not notice:
            example.pop("the_notice_of_determination", None)
    took = days_to_decide(record)
    if took is not None:
        example["days_to_decide"] = took
    after = _approved_after(record)
    if after:
        example["later_approved_here"] = number(after["da"])
    return example


def _approved_after(record: dict) -> dict | None:
    """The approval that followed one that did not end in one, for the same kind at the same address."""
    if record["outcome"].startswith("approved"):
        return None
    return next((r for kind in _kinds_of(record) for r in _OF_KIND.get(kind, [])
                 if r["address"] == record["address"] and r["outcome"].startswith("approved")
                 and (r["decided"] or "") > (record["decided"] or "")), None)


def _how_to_use_it() -> list[str]:
    outcomes = [r["outcome"] for r in APPLICATIONS.values()]
    approved = sum(o.startswith("approved") for o in outcomes)
    recent = changes_of_use()
    asked, not_asked, looked_at = middle_wait_by_request()
    return [
        f"Do not give this as a chance of approval. Council approved {approved} of all {len(outcomes)} business "
        f"applications here and refused {outcomes.count('refused')}, so most kinds look the same, and each is "
        "decided on its own site and merits.",
        "Read two or three like it, the most recent and nearest first. The Notice of Determination has the hours, "
        f"the charges and every condition: {CONTACT_INFO['da_tracker']}",
        f"Many of these are years old. For planning a wait, all {recent['DAs']} changes of use since July 2024 are a "
        f"better guide: the middle one took {recent['median_days']} days and three in four were decided within "
        f"{recent['three_quarters_decided_within_days']}.",
        f"Lodge everything the first time. Across all kinds, the middle application Council asked for more on took "
        f"{asked} days, and the middle one it did not took {not_asked} ({looked_at} decisions). Harder ones are asked "
        "about more, so not all of that is the asking.",
        "It covers new uses on the CBD streets, the commercial strips and the industrial estates since "
        f"{SINCE[:4]}, as the tracker showed them on {long_date(READ_ON)}. It is sorted by Council's one-line "
        "descriptions, so it misses some.",
    ]
