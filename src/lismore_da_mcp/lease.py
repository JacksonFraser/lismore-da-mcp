"""What a business should settle before it signs a lease. ROADMAP.md U3.

The lease is where the money is committed, and it comes before the DA. This says what is
already known that bears on it, in the order that could change the decision: whether the
use is allowed there, whether a DA is needed, what was refused, what happened to others
like it, what the wait costs in rent, and what else is payable.

It never predicts a decision, and only says to hold off where the table prohibits the use.
What Council will decide, and what the lease says, are for Council and a solicitor.
"""

from lismore_da_mcp import earlier_consent, precedents
from lismore_da_mcp.activities import kinds
from lismore_da_mcp.brief import charges_known, charges_unknown, table_reading
from lismore_da_mcp.data.notices import WHY_REFUSED
from lismore_da_mcp.landuse import ancestors, canonical_use, lep_term_for
from lismore_da_mcp.readiness import Proposal, checklist_key
from lismore_da_mcp.site_history import long_date, number
from lismore_da_mcp.timing import NOT_IN_THE_WAIT, changes_of_use, rent_while_waiting

_NOT_A_TENANCY = ("dwelling", "subdivision", "demolition", "signage")


def is_for_a_tenant(p: Proposal, weekly_rent: float | None = None) -> bool:
    """Whether somebody might be about to lease premises for this."""
    if weekly_rent:
        return True
    mapped = lep_term_for(p.proposed_use)
    term = mapped["term"] if mapped else p.proposed_use
    if ("residential accommodation" in {canonical_use(t) for t in (term, *ancestors(term))}
            or checklist_key(p.development_type) in _NOT_A_TENANCY):
        return False
    return p.is_change_of_use or bool(kinds(p.proposed_use))


def before_you_sign(p: Proposal, weekly_rent: float | None = None) -> list[tuple[str, str]]:
    """A name and a sentence or two for each thing to settle, the one that matters most first."""
    points = [("Is the use allowed there", _allowed(p)), ("Do you need a DA", _needs_a_da(p))]
    points += [("Refused here before",
                f"{number(r['da'])}, on {long_date(r['decided'])}: {_shorter(r['what'])}. {_why(r)} Ask the Duty "
                "Planner what would be different for you.")
               for r in earlier_consent.refusals(p.proposed_use, p.site)[:2]]
    # Without how long they took. Many are years old and quicker than Council is now, and a
    # shorter wait beside the real one is the one people would budget for.
    points += [(f"Others like it ({g.name})", f"{precedents.in_a_line(g, waits=False)} Each is decided on its own site, so read one "
                                             "near yours rather than counting on the number.")
               for g in precedents.groups(p.proposed_use) if precedents.in_a_line(g)]
    points.append(("Rent while you wait", _rent(weekly_rent)))
    known = dict(charges_known(p, {}))
    points += [("Council's contribution", known["Section 7.11 contribution"] + _credit(p)),
               ("Water and sewer", dict(charges_unknown({}))["Water and sewer charge"]),
               ("Lodging", known["DA lodgement"]),
               ("The building", _building(p)),
               ("What to ask the landlord for",
                "A copy of the consent and the Occupation Certificate the premises have now. Rent that starts "
                "when you have consent, or a way out if it is refused. Who pays the charges above. A solicitor "
                "should word it.")]
    return points


def _why(refused: dict) -> str:
    if refused["da"] in WHY_REFUSED:
        return f"Council's reasons: {WHY_REFUSED[refused['da']]}"
    if "asked_for_more" in refused:
        # Its page was read, and there was no notice on it.
        return "Its reasons were not on the DA Tracker when it was read, so ask Council for them."
    return "Read why in the decision on Council's DA Tracker."


def _allowed(p: Proposal) -> str:
    if not p.zone_code:
        return "Not checked, because the zone is not known. Settle this first: nothing below matters if it is not."
    reading = table_reading(p)
    if reading and reading["permissible"] is True:
        return f"Yes, the LEP 2012 land use table permits it in {p.zone_code}. Council still decides the application."
    if reading and reading["permissible"] is False:
        return (f"The LEP 2012 land use table prohibits it in {p.zone_code}. Do not commit to these premises until "
                "Council has told you, in writing, of another way it can be approved.")
    return (f"Not settled. The LEP 2012 table does not name it for {p.zone_code}, so ask Council which defined use "
            "it is and whether that is allowed.")


def _needs_a_da(p: Proposal) -> str:
    consent = earlier_consent.find(p.proposed_use, p.site)
    if consent:
        return (f"Council approved a {consent.use} here in {number(consent.da)}, on {long_date(consent.approved)}. "
                "If that consent covers these premises and is still in force, you may not need another for the use. "
                "Ask Council before you sign (it is the first question in this brief), and do not take the landlord's word for it.")
    return ("Often yes for a new use. Some changes between similar uses are exempt or complying development, which "
            "needs no DA and so has no wait like the one below. Ask the Duty Planner before you sign.")


def _rent(weekly_rent: float | None) -> str:
    if weekly_rent:
        return f"{rent_while_waiting(weekly_rent)['in_short']} {NOT_IN_THE_WAIT}"
    seen = changes_of_use()
    middle, slow = seen["median_days"], seen["three_quarters_decided_within_days"]
    return (f"Of {seen['DAs']} real changes of use since July 2024, the middle one took {middle} days (about "
            f"{round(middle / 7)} weeks' rent) and about one in four took more than {slow} (about {round(slow / 7)} "
            f"weeks' rent). {NOT_IN_THE_WAIT}")


def _credit(p: Proposal) -> str:
    # With a use to compare, the figure already has this taken off.
    return "" if p.existing_use else (" A lawful use already there is taken off this, and can make it nothing, so say "
                                      "what the premises were last used for.")


def _building(p: Proposal) -> str:
    said = ["Ask Council for the Flood Planning Level and compare it with the floor. " + (
        "The site is flood affected." if p.flood else "The State map has no flood data for Lismore.")]
    if p.heritage:
        said.append("It is mapped as heritage, so changes to the shopfront, signs or colours can need consent.")
    if p.bushfire:
        said.append("It is mapped as bushfire prone, which can add an assessment.")
    return " ".join(said)


def _shorter(text: str, length: int = 110) -> str:
    return text if len(text) <= length else text[:length].rsplit(" ", 1)[0].rstrip(" ,-") + "..."
