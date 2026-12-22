"""Is this proposal ready to lodge, and what should be asked of Council first.

PLAN.md Phase 3. Almost nothing here is new knowledge — the checklist, the
constraints, the referrals, the parking rate and the statutory content
requirements all already exist in this repository. What did not exist was
anything that ran them against *one proposal at once* and said what was
missing. An applicant had to know to call seven tools and to notice that the
answer to the third one changed what the fifth one required.

Three rules shape it, and they are not the same rules the rest of the server
follows.

**Over-list, like `approvals.py` and unlike everything else.** A requirement
wrongly listed costs a business a sentence of reading; one wrongly omitted
costs it the application. So an unresolved trigger produces the requirement
*plus* the question, never silence.

**A document the applicant says they have is never reported as verified.**
Nothing here can open a file. `document_gap` echoes the applicant's own words
back and matches them conservatively: an unmatched requirement is reported
missing, and words that matched nothing are reported too rather than being
quietly dropped — the failure to prevent is a tool that tells someone their
lodgement is complete when it is not.

**A "ready" verdict is never given.** The most this returns is that nothing it
can check is outstanding, which is a much smaller claim. Council runs the
completeness check, and the grounds it can reject on include ones no tool can
test — whether the description of development is clear, whether the plans are
legible at the scale printed.
"""

import re
from dataclasses import dataclass, field

from lismore_da_mcp import earlier_consent, precedents
from lismore_da_mcp.activities import does
from lismore_da_mcp.approvals import conditions_to_expect
from lismore_da_mcp.approvals import relevant as relevant_approvals
from lismore_da_mcp.data.approvals import APPROVALS
from lismore_da_mcp.data.checklists import DA_CHECKLISTS, UNIVERSAL_DOCUMENTS
from lismore_da_mcp.data.flood import LEP_FLOOD_CLAUSES
from lismore_da_mcp.data.readiness import (
    DOCUMENTS_MUST_AGREE,
    DUTY_PLANNER_QUESTIONS,
    REJECTION_GROUNDS,
    STATUTORY_CONTENT,
    VENUE_CHECKS,
)
from lismore_da_mcp.data.referrals import CHARACTERISTIC_TRIGGERS, REFERRAL_REQUIREMENTS, is_external
from lismore_da_mcp.data.zones import ZONES
from lismore_da_mcp.flood import is_sensitive_or_hazardous
from lismore_da_mcp.landuse import (
    NOT_A_LAND_USE,
    canonical_use,
    classify_land_use,
    is_change_of_use,
    same_defined_use,
)
from lismore_da_mcp.site_history import Site
from lismore_da_mcp.vocabulary import CHECKLIST_SYNONYMS, DOCUMENT_SYNONYMS, resolve


@dataclass
class Proposal:
    """One proposal, as the applicant described it plus what was looked up.

    Constraints are tri-state throughout — True, False, or None for "not
    established" — for the same reason the SEE generator makes them so: "we did
    not find it" and "it is not there" lead to different advice, and in this
    LGA the difference is load-bearing for flood.
    """

    proposed_use: str = ""
    development_type: str = ""
    property_address: str = ""
    zone_code: str = ""
    existing_use: str = ""
    floor_area_sqm: float | None = None
    num_employees: int | None = None
    seats: int | None = None
    contravenes_development_standard: bool | None = None
    documents_prepared: list[str] = field(default_factory=list)
    development_characteristics: list[str] = field(default_factory=list)
    in_cbd: bool | None = None
    catchment: str = ""

    flood: bool | None = None
    heritage: bool | None = None
    bushfire: bool | None = None
    constraints_note: str = ""

    # What Council has decided there before, or None where nobody looked.
    site: Site | None = None

    @property
    def is_change_of_use(self) -> bool:
        return is_change_of_use(self.development_type, self.proposed_use, self.existing_use)

    @property
    def takes_over_existing_premises(self) -> bool:
        """A change of use, or the same use continuing in premises that already have one."""
        return self.is_change_of_use or bool(self.existing_use.strip())

    @property
    def is_food(self) -> bool:
        return does("food", self.proposed_use, self.development_type)

    @property
    def is_venue(self) -> bool:
        """Drinking, music or functions — judged on noise and patrons (ROADMAP.md T9)."""
        return does("venue", self.proposed_use, self.development_type)


_PROCESS_WORDS = {canonical_use(term) for term in NOT_A_LAND_USE}

# Tokens carrying no distinguishing force in a document name. "plan" is
# deliberately absent: it is what separates a site plan from a site survey.
_NOISE = {"a", "an", "the", "of", "for", "and", "or", "to", "with", "in", "on",
          "any", "this", "from", "if", "your", "my", "we", "have", "got"}


def site_constraints(address, asserted_flood=None, asserted_heritage=None, lot_dp=""):
    """What is known about the site's constraints, and how it was learned.

    A caller's explicit True/False wins. Otherwise the address is looked up, so
    an answer is not silent about the site it is about. Returns tri-state
    values — True, False, or None for "not established" — because "we did not
    find it" and "it is not there" are different things to put in front of an
    applicant, and different things to write in a document going to Council.

    Written for the SEE generator (PLAN.md 1.2) and moved here when the
    readiness check needed the same tri-state rule. One implementation, because
    the rule it encodes — that the flood layer can confirm but never clear —
    is the kind that a second copy quietly loses.
    """
    flood, heritage, bushfire = asserted_flood, asserted_heritage, None
    note = "Constraints as supplied by the applicant."

    if flood is not None and heritage is not None:
        return flood, heritage, bushfire, note

    if not lot_dp and (not address or address.startswith("[")):
        return flood, heritage, bushfire, "No address supplied, so constraints were not checked."

    try:
        from lismore_da_mcp import addresses, parcels

        result = (parcels.lookup_constraints(lot_dp) if lot_dp
                  else addresses.lookup_constraints(address))
    except Exception:                                          # noqa: BLE001
        return flood, heritage, bushfire, "The constraint lookup was unavailable."

    if "error" in result:
        return flood, heritage, bushfire, (
            f"Constraints could not be looked up for this {'lot' if lot_dp else 'address'} "
            f"({result['error']}). They must be confirmed with Council."
            + (f" {result['or_use_the_lot_number']}" if "or_use_the_lot_number" in result else "")
        )

    found = result.get("constraints", {})
    if heritage is None:
        answer = found.get("heritage", {}).get("answer")
        heritage = True if answer == "affected" else (False if answer == "not_within_a_mapped_area" else None)
    answer = found.get("bushfire", {}).get("answer")
    bushfire = True if answer == "affected" else (False if answer == "not_within_a_mapped_area" else None)
    if flood is None:
        # Deliberately not set from the layer. The state flood dataset holds no
        # Lismore data at all, so it can confirm flooding but never rule it out;
        # treating "not found" as "not flood affected" would be the single most
        # harmful thing this could assert.
        flood = None

    return flood, heritage, bushfire, (
        f"Heritage and bushfire read from the NSW planning layers for "
        f"{result.get('matched_address')}. Flood was not, and cannot be, ruled out this way."
    )


def checklist_key(term: str) -> str | None:
    """The DA_CHECKLISTS key a development type resolves to, or None."""
    match = resolve(term or "", DA_CHECKLISTS, CHECKLIST_SYNONYMS)
    return match.key if match else None


def short_name(document: str) -> str:
    """The document's name, without the explanation that follows it.

    Checklist entries are written to be read — "Access report — compliance with
    the Disability (Access to Premises) Standards (commonly required)" — so the
    name is the part before the em dash or the parenthesis. Matching against the
    whole string instead would let any two entries mentioning "Council" look
    alike.
    """
    name = document.split(" — ")[0].split(" (")[0]
    return name.strip().rstrip(",.")


def _words(text: str) -> list[str]:
    """Comparable words, in order.

    Punctuation is stripped before `canonical_use` singularises, or the comma in
    "Operating hours, staff numbers" leaves the token "hour," which matches
    nothing an applicant would type.
    """
    cleaned = re.sub(r"[^a-z0-9 ]", " ", canonical_use(text))
    return [w for w in cleaned.split() if len(w) > 1 and w not in _NOISE]


def _tokens(text: str) -> set[str]:
    return set(_words(text))


def _expand(claim: str) -> str:
    """Turn a counter-shorthand into the phrasing the checklists use.

    'SEE' shares no word at all with 'Statement of Environmental Effects', so
    without this the single most universally prepared document in a DA is
    reported missing to anyone who calls it by its acronym.
    """
    return DOCUMENT_SYNONYMS.get(str(claim).strip().lower(), claim)


# Words that open a requirement's name without saying what it is about — "Details
# of operating hours, staff numbers and deliveries". Dropped from the front of
# either side before the first-word rule below, and only from the front: in
# "Signage details" the subject comes first.
_LEADING_FILLER = {"detail", "description"}


def _subject_words(text: str) -> list[str]:
    words = _words(text)
    while len(words) > 1 and words[0] in _LEADING_FILLER:
        words = words[1:]
    return words


def _claims(claim: str, requirement: str) -> bool:
    """Does this claim refer to this requirement, as typed or as its synonym?

    Both forms are tried, because `DOCUMENT_SYNONYMS` maps a name onto one
    checklist's wording and the checklists do not agree (a synonym for "access
    report" would stop it matching a list that says "Access report"). The
    as-typed form goes through the same strict rules, so it adds only real matches.
    """
    expanded = _expand(claim)
    return any(_claims_one(form, requirement)
               for form in dict.fromkeys([str(claim), expanded]))


def _claims_one(claim: str, requirement: str) -> bool:
    """Does this claim plausibly refer to this requirement?

    Deliberately strict in one direction. Requiring the head noun to agree stops
    "fire safety schedule" from being accepted as "fire safety upgrade report" —
    two documents that share most of their words and none of their content. The
    cost of being strict is a requirement listed as missing that the applicant
    already has, which they will notice; the cost of being loose is a lodgement
    reported complete that Council rejects.
    """
    claim_words, name_words = _subject_words(claim), _subject_words(short_name(requirement))
    claim_tokens, name_tokens = set(claim_words), set(name_words)
    if not claim_tokens or not name_tokens:
        return False
    # A subset still has to agree on the *first* word — what the document is
    # about — or a bare "management plan" would clear both "waste management
    # plan" and "stormwater management plan". "site plan" ⊆ "site plan (1:100
    # or 1:200 scale)" still passes: the subset drops only trailing detail.
    if claim_tokens <= name_tokens or name_tokens <= claim_tokens:
        return claim_words[0] == name_words[0]
    # Both ends have to agree: the head noun says what the document *is*, and
    # the first word says what it is *about*. Overlap alone is not enough —
    # "waste management plan" and "stormwater management plan" share two words
    # out of three, agree on the head, and are different documents.
    return (claim_words[-1] == name_words[-1]
            and claim_words[0] == name_words[0]
            and len(claim_tokens & name_tokens) >= 2)


def document_gap(required: list[str], claimed: list[str]) -> dict:
    """Which required documents the applicant has said they have.

    Never asserts a document is adequate, only that it was named. Words that
    matched no requirement come back under `not_recognised` rather than being
    dropped — an applicant who typed a document nobody asked for should be told
    so, not left believing it counted.
    """
    claimed = [c for c in (claimed or []) if str(c).strip()]
    matched: dict[str, list[str]] = {}
    for requirement in required:
        hits = [c for c in claimed if _claims(c, requirement)]
        if hits:
            matched[requirement] = hits

    used = {c for hits in matched.values() for c in hits}
    return {
        "said_to_be_ready": [
            {"requirement": r, "you_listed": hits} for r, hits in matched.items()
        ],
        "missing": [r for r in required if r not in matched],
        "not_recognised": [c for c in claimed if c not in used],
    }


def _permissibility(p: Proposal) -> list[dict]:
    """Can this use operate on this land at all. The one true blocker."""
    if canonical_use(p.proposed_use) in _PROCESS_WORDS:
        return [{
            "severity": "stop",
            "finding": f"'{p.proposed_use}' describes the work, not the use that will operate "
                       "on the land, so permissibility has not been checked at all.",
            "why": "The LEP land use table answers one question — may this use operate here. "
                   "Asked with a process word it falls through to the table's catch-all and "
                   "returns a confident answer to a question nobody asked.",
            "do_this": "Re-run with the use itself: 'restaurant or cafe' for a cafe, "
                       "'office premises' for an office. Put the change of use in "
                       "development_type instead.",
        }]

    if not p.zone_code:
        return [{
            "severity": "stop",
            "finding": "The zone is not known, so nothing here has checked whether the use is "
                       "permitted.",
            "why": "Permissibility is the first thing that can stop an application, and it is "
                   "the cheapest to check.",
            "do_this": "Supply property_address, or zone_code if you already know it. "
                       "lookup_zone_by_address derives it from the address — never guess it.",
        }]

    zone = ZONES.get(p.zone_code.upper())
    if not zone:
        return [{
            "severity": "stop",
            "finding": f"Zone '{p.zone_code}' is not a Lismore LEP 2012 zone.",
            "why": "The B and IN series were retired in 2023 — B3 is now E2, IN1 is now E4.",
            "do_this": "Call list_zones for the current codes.",
        }]

    classified = classify_land_use(p.proposed_use, zone, p.zone_code.upper())

    # Same defined term in and out is not a change of use at all, and may mean
    # no application is needed, so it goes first. Compared on the defined term,
    # not the table row: in E2 a shop and a café both match "Commercial premises".
    if p.existing_use and p.proposed_use:
        if same_defined_use(p.existing_use, p.proposed_use):
            return [{
                "severity": "confirm_before_lodging",
                "finding": "The existing use and the proposed use fall under the same defined "
                           "land use term, so this may not need development consent at all.",
                "why": "The land use table works on defined terms, not on trading names or "
                       "fitouts. Where the term does not change, there may be no change of "
                       "use to consent to — and some changes between similar commercial uses "
                       "are exempt or complying development under the Codes SEPP in any event. "
                       "Nothing in this repository can settle either point.",
                "source": "LEP 2012 land use table; Codes SEPP",
                "do_this": "Put this to the free Duty Planner before spending anything: "
                           f"'the premises is approved as {p.existing_use}, I want to operate "
                           f"as {p.proposed_use} — do I need a DA?'. Everything below assumes "
                           "the answer is yes.",
            }]

    if not classified:
        return []
    if classified["permissible"] is False:
        return [{
            "severity": "stop",
            "finding": classified["statement"],
            "why": "A prohibited use cannot be approved in the zone, so the application would "
                   "be refused rather than rejected — and that costs the fee, the drafting and "
                   "the wait.",
            "do_this": "Check the result against check_permissibility, which explains the "
                       "match. Note this reads the LEP land use table only: a State "
                       "Environmental Planning Policy can permit a use the table omits and "
                       "prevails over the LEP, so this is not a settled refusal. Take it to the "
                       "Duty Planner before abandoning the site.",
        }]
    if classified["permissible"] is None:
        return [{
            "severity": "address_in_the_see",
            "finding": classified["statement"],
            "why": "An unsettled permissibility question becomes Council's first question, and "
                   "it is asked before anything else is assessed.",
            "do_this": "Settle the land use term with the Duty Planner and use Council's term "
                       "in the description of development. get_definition gives the Standard "
                       "Instrument definitions.",
        }]
    return []


def _statutory(p: Proposal, approval_names: list[str]) -> list[dict]:
    """The Regulation's own content requirements, and the s39 grounds they map to."""
    findings = []

    # s25(b) with s39(1)(d). The rejection ground businesses have never heard
    # of: the application must *list* the other approvals, and a blank field is
    # a ground to reject rather than an omission to be tidied up later.
    findings.append({
        "severity": "confirm_before_lodging",
        "finding": "The application must list the other approvals this development needs, "
                   "whether or not you have them yet.",
        "why": STATUTORY_CONTENT["list_of_approvals"]["plain"],
        # s25(b) only: the rejection ground applies to integrated development,
        # so citing it here would make every proposal look rejectable.
        "source": STATUTORY_CONTENT["list_of_approvals"]["clause"],
        "applies_to": STATUTORY_CONTENT["list_of_approvals"]["applies_to"],
        "do_this": "List these, at least: " + ", ".join(approval_names)
                   + ". get_other_approvals returns them with the issuing authority for each. "
                   + "If any of them is an approval from another agency that makes this "
                   + "integrated development, say so — "
                   + REJECTION_GROUNDS["approvals_not_identified"]["clause"]
                   + " then makes an incomplete list a ground to reject outright.",
    })

    if p.contravenes_development_standard:
        findings.append({
            "severity": "rejection_risk",
            "finding": "A written request under LEP clause 4.6 must accompany the application.",
            "why": STATUTORY_CONTENT["clause_4_6_request"]["plain"],
            "source": STATUTORY_CONTENT["clause_4_6_request"]["clause"],
            "do_this": "Address both limbs: why compliance is unreasonable or unnecessary here, "
                       "and what environmental planning grounds justify the contravention. "
                       "Arguing only that the proposal is reasonable answers half the test.",
        })
    elif p.contravenes_development_standard is None:
        findings.append({
            "severity": "confirm_before_lodging",
            "finding": "It has not been stated whether the proposal contravenes a development "
                       "standard — height, floor space ratio or minimum lot size.",
            "why": "If it does, a clause 4.6 request has to be in the application. Offering one "
                   "after Council notices the breach is a request for information at best.",
            "do_this": "lookup_site_constraints reads the height limit and minimum lot size for "
                       "the address. A DCP control is not a development standard and clause 4.6 "
                       "does not apply to it — that is argued as a variation instead.",
        })

    if checklist_key(p.development_type) == "dwelling" or "dwelling" in p.proposed_use.lower():
        findings.append({
            "severity": "confirm_before_lodging",
            "finding": "A BASIX certificate must accompany the application and must have been "
                       "issued no earlier than three months before you submit.",
            "why": STATUTORY_CONTENT["basix_certificate"]["plain"],
            "source": STATUTORY_CONTENT["basix_certificate"]["clause"],
            "do_this": "Check the issue date on the certificate you hold before submitting, not "
                       "after.",
        })

    findings.append({
        "severity": "confirm_before_lodging",
        "finding": "The description of development has to say plainly what consent is sought.",
        "why": REJECTION_GROUNDS["unclear"]["means"],
        "source": REJECTION_GROUNDS["unclear"]["clause"],
        "do_this": _suggested_description(p),
    })
    return findings


def _operation(p: Proposal, checklist: str | None) -> list[dict]:
    """How the business will run, where that is what the application is judged on."""
    findings = []
    if p.is_venue:
        findings += [{"severity": "confirm_before_lodging", **check} for check in VENUE_CHECKS]
    if p.is_venue or checklist in ("commercial", "change_of_use", "industrial"):
        findings.append({"severity": "confirm_before_lodging", **DOCUMENTS_MUST_AGREE})
    return findings


def _suggested_description(p: Proposal) -> str:
    """A description of development built from what the applicant actually said."""
    use = p.proposed_use or "[the use]"
    if p.is_change_of_use:
        from_use = p.existing_use or "[the existing approved use]"
        core = f"Change of use from {from_use} to {use}"
    else:
        core = f"Development for the purposes of {use}"
    extras = []
    if p.floor_area_sqm:
        extras.append(f"{p.floor_area_sqm:g}m² gross floor area")
    extras.append("associated fitout")
    return (f"Something in the shape of: \"{core}, with " + " and ".join(extras) + "\". "
            "Name the use, the change, and every component you want consented — signage "
            "included, since a component left out of the description is not consented.")


def _site(p: Proposal) -> list[dict]:
    """What the site itself requires be in the application."""
    findings = []

    # Flood is unconditional in this LGA, for the same reason the SEE generator
    # makes it unconditional: the state flood layer holds no Lismore features
    # at all, so nothing here can rule flooding out, and an application silent
    # on flood is one Council comes back on.
    if p.flood:
        findings.append({
            "severity": "incomplete",
            "finding": "The site is flood affected. A Flood Risk Assessment and floor levels "
                       "relative to the Flood Planning Level are required.",
            "why": "LEP 2012 clause 5.21 and DCP Chapter 8. For commercial development a "
                   "proportion of the gross floor area must sit above the Flood Planning Level.",
            "source": "LEP 2012 cl 5.21; DCP Chapter 8",
            "do_this": "get_flood_requirements for the requirement; ask Council for the Flood "
                       "Planning Level at the address.",
        })
    else:
        findings.append({
            "severity": "address_in_the_see",
            "finding": "Flood has not been established for this site — and cannot be ruled out "
                       "from mapping here.",
            "why": "The NSW state Flood Planning Map holds no features for the Lismore LGA, so "
                   "an empty result means the dataset does not cover this council, not that the "
                   "site is unaffected. Much of the LGA is flood affected and the CBD was "
                   "inundated in 2022.",
            "source": "LEP 2012 cl 5.21; DCP Chapter 8",
            "do_this": "Ask Council for the flood status and the Flood Planning Level at the "
                       "address before lodging. An application that says nothing about flood in "
                       "this LGA invites the first request for information.",
        })

    # cl 5.22 reaches past the flood planning area, to the probable maximum
    # flood, for the uses it calls sensitive and hazardous — a childcare centre,
    # a school, a boarding house. get_flood_requirements raised it (S5) and this
    # did not, so a childcare centre at a CBD address was told only that flood
    # was "not established": and the Flood Planning Level that settles that
    # cannot settle this. SCENARIOS.md run 2, carried over from run 1.
    # Matched on the applicant's words, as flood.py does, because the checklist
    # category cannot tell a childcare centre from a shop.
    if is_sensitive_or_hazardous(f"{p.proposed_use} {p.development_type}"):
        clause = LEP_FLOOD_CLAUSES["5.22"]
        findings.append({
            "severity": "confirm_before_lodging",
            "finding": f"'{p.proposed_use or p.development_type}' looks like the kind of use LEP "
                       "cl 5.22 calls sensitive and hazardous development, so the flood "
                       "question reaches further than the flood planning area.",
            "why": f"{clause['effect']} A Flood Planning Level answers cl 5.21 and DCP Chapter 8; "
                   "it does not answer this, because the land this clause reaches lies above "
                   "the flood planning area.",
            "source": "LEP 2012 cl 5.22",
            "do_this": "Ask Council whether the site lies between the flood planning area and "
                       "the probable maximum flood, and how evacuation would work. "
                       "get_flood_requirements with this use sets out the clause.",
        })

    if p.heritage:
        findings.append({
            "severity": "confirm_before_lodging",
            "finding": "The site is heritage affected. Council may require a heritage "
                       "management document — ask which, before commissioning one.",
            "why": "LEP cl 5.10(5): the consent authority *may* require a heritage management "
                   "document, which is a conservation management plan, a Heritage Impact "
                   "Statement, or any other document giving management guidelines. It is not "
                   "automatic and it is not necessarily a HIS. What is not discretionary is "
                   "cl 5.10(4) — Council must consider the effect on heritage significance "
                   "whether or not a document is required. Heritage also changes what signage "
                   "is available: DCP §9.2 prohibits advertising in a heritage area, excepting "
                   "building and business identification signs.",
            "source": "LEP 2012 cl 5.10(4)–(5), Schedule 5; DCP §9.2",
            "do_this": "Ask the Duty Planner what heritage document is wanted for this "
                       "proposal — for minor external work it is often satisfied by far less "
                       "than a consultant's report. Then get_signage_requirements with "
                       "is_heritage set, before designing a sign.",
        })
    elif p.heritage is False:
        # A "no" from the state layer is a point reading: the address point is
        # not inside a mapped item. It hardened into silence here, dropping the
        # vicinity rule and the conservation area question that the same tool
        # raises when no address is given — so supplying an address made the
        # answer less careful. SCENARIOS.md run 2, carried over from run 1.
        findings.append({
            "severity": "address_in_the_see",
            "finding": "The address point is not within a mapped heritage item or area. That "
                       "is not the whole heritage question.",
            "why": "The state heritage layer is read at the address point only, so a lot partly "
                   "within a conservation area can be missed, and it is not a substitute for "
                   "Schedule 5 of the LEP and Council's own mapping. cl 5.10(5)(c) also reaches "
                   "land *in the vicinity of* a heritage item or conservation area, so a site "
                   "that is not itself listed can still be assessed for heritage impact.",
            "source": "LEP 2012 cl 5.10(5)(c), Schedule 5",
            "do_this": "Ask the Duty Planner whether the site is in a conservation area or near "
                       "a listed item. If it is neither, one sentence in the SEE saying so "
                       "closes the question.",
        })
    elif p.heritage is None:
        findings.append({
            "severity": "address_in_the_see",
            "finding": "Heritage status has not been established.",
            "why": "Unestablished is not the same as clear, and a heritage document is not "
                   "something to discover you need at lodgement. Note cl 5.10(5)(c) also "
                   "reaches land *in the vicinity of* a heritage item or conservation area, so "
                   "a site that is not itself listed can still be assessed for heritage impact.",
            "source": "LEP 2012 cl 5.10(5)(c), Schedule 5",
            "do_this": "lookup_site_constraints reads the mapped heritage layer; conservation "
                       "areas are Council's own mapping and are a Duty Planner question. Ask "
                       "about neighbouring items too, not only the site itself.",
        })

    if p.bushfire:
        findings.append({
            "severity": "incomplete",
            "finding": "The site is bushfire prone. A bushfire assessment is required, and the "
                       "application is likely integrated development.",
            "why": "A Bushfire Safety Authority under s100B of the Rural Fires Act is an "
                   "approval under EP&A Act s4.46 — which makes the application integrated, "
                   "extends the assessment period to 60 days, and must be listed on the "
                   "application.",
            "source": "Rural Fires Act s100B; EP&A Regulation s25(b), s39(1)(d)",
            "do_this": "check_referrals with 'bushfire_prone' for the documents the RFS needs.",
        })

    if _chapter_2_in_question(p):
        if p.takes_over_existing_premises:
            findings.append({
                "severity": "address_in_the_see",
                "finding": "If the site is on Map 1 or Map 2 of DCP Chapter 2, any external work "
                           "— a new shopfront, an awning, signage, a colour scheme — brings in "
                           "that chapter's design controls.",
                "why": "Chapter 2 is written for new and renovating buildings and never mentions "
                       "a change of use, so an internal fitout meets nothing in it addressed to "
                       "that case. The front of the building is where that stops being true.",
                "source": "DCP Chapter 2, A.1, A.8-A.13; Table B1",
                "do_this": "get_commercial_requirements with work_type 'change_of_use_only' "
                           "lists what external work would bring in.",
            })
        else:
            findings.append({
                "severity": "address_in_the_see",
                "finding": "If the site is on Map 1 of DCP Chapter 2 (the CBD), its design "
                           "principles apply, and a new building needs a site analysis submitted "
                           "with the DA. On Map 2 (Brewster Street), Table B1 applies instead.",
                "why": "A.13: 'A site analysis is to be prepared and submitted as part of the "
                       "Development Application for any new building in the CBD.' Both maps are "
                       "images, so whether either applies is a question for Council, not "
                       "something the zone settles.",
                "source": "DCP Chapter 2, A.13; Table B1",
                "do_this": "get_commercial_requirements for the controls; ask the Duty Planner "
                           "which map, if either, the site is on.",
            })

    if p.is_change_of_use:
        findings.append({
            "severity": "address_in_the_see",
            "finding": "Contamination has to be addressed where the use becomes more sensitive.",
            "why": "A workshop, service station or dry cleaner becoming a food premises or a "
                   "child care centre can require a Preliminary Site Investigation with no "
                   "building work at all. It is listed here whether or not it applies, because "
                   "discovering it at lodgement costs weeks and a consultant's lead time.",
            "source": "Conditional document in get_da_checklist",
            "do_this": "If the previous use was industrial or automotive, commission the "
                       "Preliminary Site Investigation now rather than when asked.",
        })
    return findings


def _chapter_2_in_question(p: Proposal) -> bool:
    """Whether DCP Chapter 2 might reach this site.

    Never whether it does: its two maps are images. Over-listed on the zones
    the CBD and Brewster Street sit in, and on the applicant's own word that the
    site is in the CBD — a wrongly-raised question costs a sentence.
    """
    return p.in_cbd is True or p.zone_code.strip().upper() in ("E2", "MU1")


def referral_triggers(p: Proposal) -> dict:
    """Referrals the proposal appears to trigger, from characteristics and site.

    Derived triggers are kept apart from stated ones. A site flagged on the
    heritage layer is not necessarily on the State Heritage Register, and only
    the State Register brings in the Heritage Council — so a derived trigger
    produces Council's own cl 5.10 assessment and a question about integrated
    development, never an assertion that the application is integrated.

    Every matching trigger is collected, as check_referrals does: 'state_heritage'
    reaches both Council's assessment and the Heritage Council's.
    """
    triggered: dict[str, str] = {}
    unrecognised = []
    for characteristic in p.development_characteristics or []:
        text = str(characteristic).lower().replace(" ", "_")
        hits = [r for key, r in CHARACTERISTIC_TRIGGERS.items() if key in text]
        for hit in hits:
            triggered.setdefault(hit, f"stated: '{characteristic}'")
        if not hits:
            unrecognised.append(characteristic)

    if p.bushfire:
        triggered.setdefault("rural_fire_service", "site is on bushfire prone land")
    if p.heritage:
        triggered.setdefault(
            "council_heritage_assessment",
            "site is heritage affected on the mapped layer. Whether it is also on the State "
            "Heritage Register — the only case that brings in the Heritage Council — the "
            "mapping here does not distinguish; ask Council, or pass 'state_heritage' if it is")
    if p.flood:
        triggered.setdefault("council_flood_assessment", "site is flood affected")

    return {
        "triggered": {
            key: {"because": why, **{k: v for k, v in REFERRAL_REQUIREMENTS.get(key, {}).items()
                                     if k in ("trigger", "approval", "documents")}}
            for key, why in triggered.items()
        },
        "not_recognised": unrecognised,
        # Whether integrated development is even in question. An external referral
        # raises it. So does a heritage item not known to be on the State Register,
        # stated or mapped, because that is the one fact that would make it
        # integrated and nothing here can settle it. Council's own flood
        # assessment does not.
        "integrated_in_question": (
            any(is_external(key) for key in triggered)
            or "council_heritage_assessment" in triggered
        ),
    }


def open_questions(p: Proposal, has_parking_shortfall: bool | None = None) -> list[dict]:
    """The Duty Planner questions this proposal actually raises, in cost order.

    Every one of these is a question some tool in this server declined to
    answer. Assembling them is the whole point: individually each looked like a
    caveat on one answer, and together they are the agenda for the fifteen free
    minutes that can settle them.
    """
    triggered = referral_triggers(p)["integrated_in_question"]
    consent = earlier_consent.find(p.proposed_use, p.site)
    applies = {
        "earlier_consent": consent,
        "codes_sepp_or_existing_use_rights": p.takes_over_existing_premises,
        "cbd_boundary": p.in_cbd is None,
        "nimbin_precinct": p.zone_code.strip().upper() == "RU5",
        "flood_planning_level": True,
        "section_64_charge": p.is_food or bool(p.floor_area_sqm),
        "contribution_discount_policy": p.is_change_of_use,
        "contribution_catchment": not p.catchment,
        "existing_use_allowance": p.takes_over_existing_premises,
        "integrated_development": triggered,
        "parking_contribution_in_lieu": has_parking_shortfall is not False and p.in_cbd is not False,
        # Not only when unknown: the state layer's "no" is a point reading, and
        # the question's own text says it does not stand in for Schedule 5 or
        # Council's conservation area mapping.
        "heritage_status": p.heritage is not True,
        "gfa_increase_within_tenancy": p.takes_over_existing_premises,
        "commercial_design_precinct": _chapter_2_in_question(p) and not p.takes_over_existing_premises,
    }
    return [{**q, **earlier_consent.ask(consent)} if consent and q["key"] == "earlier_consent" else q
            for q in DUTY_PLANNER_QUESTIONS if applies.get(q["key"])]


def _expected_conditions(p: Proposal, checklist: str | None) -> list[dict]:
    """What the consent is likely to ask for, from what Council has done before.

    Business proposals only — the consents it was read off are all business ones.
    Nothing here is outstanding before lodgement, so it has its own severity and
    never moves the verdict.
    """
    if checklist in ("dwelling", "subdivision", "signage", "demolition"):
        return []
    return _usual_conditions(p) + [{
        "severity": "expect_in_the_consent",
        "finding": f"Expect a condition requiring a {c['condition']}"
                   + ("." if p.flood else ", if the site is on the floodplain."),
        "why": f"{c['practice_not_rule']} {c['what_the_documents_say']}",
        "covers": c["what_it_covers"],
        "due": c["when_it_was_due"],
        "source": f"{c['source']}: {', '.join(c['seen_in'])}",
        "do_this": c["do_this"],
    } for c in conditions_to_expect(p.flood)]


def _usual_conditions(p: Proposal) -> list[dict]:
    """The kinds of condition on most approvals for this kind of business, where enough were read."""
    # The flood evacuation plan has an entry of its own, with what goes in one.
    usual = [(g, precedents.conditions_in_a_line(g, leave_out=("flood_plan",)))
             for g in precedents.groups(p.proposed_use)]
    return [{
        "severity": "expect_in_the_consent",
        "finding": f"Conditions Council has put on most approvals like this one ({g.name}): {line}.",
        "why": "Read off the Notices of Determination. It is what Council has done, not a rule, and the building and "
               "the site decide a good deal of it.",
        "source": f"Council's DA Tracker, read {precedents.long_date(precedents.READ_ON)}",
        "do_this": "Read these before you settle the fitout and the lease. find_precedents says what each one asks "
                   "of you, and the hours others were given.",
    } for g, line in usual if line]


def assess(p: Proposal, has_parking_shortfall: bool | None = None) -> dict:
    """Everything outstanding on this proposal, worst first."""
    checklist = checklist_key(p.development_type) or checklist_key(p.proposed_use)
    required = list(UNIVERSAL_DOCUMENTS)
    if checklist:
        required += DA_CHECKLISTS[checklist]["documents"]

    approval_keys, approval_questions = relevant_approvals(
        p.proposed_use, connected_to_sewer=None)
    approval_names = [APPROVALS[k]["name"] for k in approval_keys]

    documents = document_gap(required, p.documents_prepared)
    findings = (_permissibility(p) + _statutory(p, approval_names) + _site(p)
                + _expected_conditions(p, checklist))

    # One finding carrying the list, rather than one finding per document. The
    # reasoning is identical for every entry, and repeating it fifteen times
    # buries the rejection risks above it under a wall the reader skips.
    if documents["missing"]:
        findings.append({
            "severity": "incomplete",
            "finding": f"{len(documents['missing'])} required document(s) not listed as ready.",
            "not_ready": documents["missing"],
            "why": "Required by Council's checklist for this kind of development. An incomplete "
                   "lodgement does not pass the completeness check, so the fee is not paid, so "
                   "the application is not lodged and no clock starts — the weeks spent going "
                   "back and forth before lodgement are not in the assessment period at all.",
            "source": f"get_da_checklist ({checklist})" if checklist
                      else "documents required for every DA",
            "do_this": "Prepare each, or where one does not apply, say so in the SEE rather than "
                       "leaving the gap unexplained. If you have a document listed here, name it "
                       "in documents_prepared — matching is conservative, so anything not "
                       "clearly recognised is reported as missing.",
        })

    findings += _operation(p, checklist)

    # "confirm_before_lodging" is separated from "rejection_risk" deliberately.
    # Sections 25 and 39(1)(a) apply to every application, so emitting them as
    # deficiencies made the verdict read "not ready" for every proposal ever
    # checked — a warning present on every answer carries no information, which
    # is how the fee scale sat two years stale behind a standing caveat
    # (PLAN.md 0.1). They are still statutory and still rejection grounds; they
    # are simply not evidence that this proposal has something wrong with it.
    order = {"stop": 0, "rejection_risk": 1, "incomplete": 2,
             "confirm_before_lodging": 3, "address_in_the_see": 4, "expect_in_the_consent": 5}
    findings.sort(key=lambda f: order.get(f["severity"], 9))

    blocking = [f for f in findings if f["severity"] == "stop"]
    result = {
        "development_type_used": checklist,
        "findings": findings,
        "documents": documents,
        "referrals": referral_triggers(p),
        "approvals_to_list_on_the_application": approval_names,
        "approval_questions": approval_questions,
        "questions_for_council": open_questions(p, has_parking_shortfall),
        "blocking": bool(blocking),
    }

    # "You may not need this application" is not a blocker, so severity order
    # buries it; surface it at the top level without inflating its severity.
    same_term = [f for f in findings if "may not need development consent" in f["finding"]]
    if same_term:
        result["before_you_read_any_of_this"] = same_term[0]["finding"] + " " + same_term[0]["do_this"]

    return result
