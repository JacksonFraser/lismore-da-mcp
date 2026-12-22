"""The Statement of Environmental Effects, drafted from what the applicant said.

The text, and what each section works out for itself: parking, flood, heritage and
bushfire. `tools/see.py` only hands the arguments over. ROADMAP.md R5.
"""

import textwrap

from lismore_da_mcp.activities import does
from lismore_da_mcp.data.parking import PARKING_RATES
from lismore_da_mcp.data.zones import ZONES
from lismore_da_mcp.fees import calculate_da_fee
from lismore_da_mcp.landuse import classify_land_use
from lismore_da_mcp.parking import cbd_spaces, estimate_spaces, resolve_parking_use
from lismore_da_mcp.readiness import site_constraints as _site_constraints


def _flood_section(is_flood, development_type):
    """Flood always gets a section. Silence is the failure mode here.

    Much of the Lismore LGA is flood affected, the CBD was inundated in 2022,
    and the state flood layer holds no Lismore data — so a draft that simply
    omits flood is one Council comes back on.
    """
    if is_flood:
        internal = development_type in ("change_of_use", "fitout")
        return (
            "The site is within the flood planning area. LEP 2012 clause 5.21 and DCP\n"
            "    Chapter 8 apply.\n"
            "    • [APPLICANT] State the Flood Planning Level for the site and the floor level\n"
            "      of the premises relative to it. Council provides the flood level on request.\n"
            # The controls turn on the flood hazard area, which Map 1 draws and
            # no tool here can derive — so the applicant has to state it.
            "    • [APPLICANT] Address structural soundness, and evacuation. Which controls\n"
            "      apply depends on the flood hazard area the site sits in (Floodway, High\n"
            "      Flood Risk, Flood Fringe, Low Flood Risk, or CBD Flood Liable) — that comes\n"
            "      from Map 1 of DCP Chapter 8, which is a map image. Ask Council which area\n"
            "      applies; get_flood_requirements sets out the controls for each.\n"
            "    • [APPLICANT] Address flood storage and conveyance, and the handling of\n"
            "      stock, plant and hazardous materials in a flood."
            + ("\n    • The proposal involves no external works and does not alter flood flows."
               if internal else "")
        )
    if is_flood is False:
        return (
            "The applicant has advised the site is not within the flood planning area.\n"
            "    [APPLICANT] Confirm this against Council's flood mapping and retain the\n"
            "    confirmation — much of the LGA is affected and the flood provisions are\n"
            "    under review."
        )
    return (
        "[APPLICANT TO COMPLETE — DO NOT LEAVE BLANK] Flood has not been established for\n"
        "    this site. Much of the Lismore LGA is flood affected, the CBD was inundated in\n"
        "    2022, and the NSW state flood layer holds no Lismore data, so it cannot rule\n"
        "    flooding out. Obtain the Flood Planning Level from Council, state the floor\n"
        "    level relative to it, and address clause 5.21 and DCP Chapter 8. A SEE that is\n"
        "    silent on flood is a common reason for a request for information."
    )


def _heritage_section(is_heritage):
    if is_heritage:
        return (
            "The site is a heritage item or within a heritage conservation area.\n"
            "    Council may require a heritage management document under LEP cl 5.10(5) — a\n"
            "    Heritage Impact Statement is the usual form, but a conservation management\n"
            "    plan or other guidance document also satisfies it. Ask which is wanted before\n"
            "    commissioning one. What is not discretionary is cl 5.10(4): the consent\n"
            "    authority must consider the effect on heritage significance whether or not a\n"
            "    document is required, so this SEE addresses it either way.\n"
            "    • [APPLICANT] Address any external change — shopfront, awning, signage,\n"
            "      colours, materials — which is where heritage objections usually arise."
        )
    if is_heritage is False:
        return "The site is not a heritage item and is not within a heritage conservation area."
    return (
        "[APPLICANT TO COMPLETE] Heritage status has not been established. Check the LEP\n"
        "    2012 Schedule 5 listing and the heritage map, or use lookup_site_constraints."
    )


def _parking_section(proposed_use, floor_area, existing_parking, num_employees,
                     zone_code=None):
    """Parking from the DCP rate, or an honest refusal — never an assumed pass.

    Uses `estimate_spaces`, the same estimator as get_parking_rates and the
    Council form, so all three agree. Where it declines to produce a figure, so
    does this: an unstated requirement is left to the applicant rather than
    quietly treated as met.

    Schedule 1 is only the rate *outside* the CBD (§7.7.2). Inside it §7.7.3.1
    substitutes a flat 3.3/100m², which for the same 80m² café is 3 spaces
    against Schedule 1's 14 — before the §7.7.3.4 credit. Nothing here can
    place the site: Map 1 is a bitmap, and the E2 zone is close to the boundary
    but is not the boundary. So on an E2 site this states both figures and
    refuses to assert a shortfall, rather than writing a number into a document
    that goes to Council over the applicant's name and may be four times too
    high.
    """
    match = resolve_parking_use(proposed_use or "")[0]
    entry = PARKING_RATES.get(match.key) if match and match.key else None
    existing_line = (
        f"Existing Spaces:     {existing_parking}" if existing_parking is not None
        else "Existing Spaces:     [NOT STATED]"
    )

    if not entry:
        return (
            "Parking Requirement: no DCP Chapter 7 rate could be matched to this use.\n"
            f"    {existing_line}\n"
            "    [APPLICANT TO COMPLETE] Identify the applicable rate in DCP Chapter 7\n"
            "    Schedule 1, state the requirement and the spaces provided, and address any\n"
            "    shortfall. Parking is one of the things a Council assessment argues about."
        )

    lines = [f"Parking Requirement: {entry['rate']}"]
    estimate = estimate_spaces(entry, floor_area or None, {"employees": num_employees})

    # `estimate_spaces` returns None when the rate has no computable form at all,
    # and a dict with `spaces_required: None` when it has one but a term of it was
    # not supplied. Both mean no number may be claimed here; the second case can
    # say what is missing.
    if not estimate or estimate["spaces_required"] is None:
        floor = (estimate or {}).get("at_least")
        lines.append("Required Spaces:     "
                     + (f"at least {floor} — [APPLICANT TO CALCULATE the full figure]" if floor
                        else "[APPLICANT TO CALCULATE — see the rate above]"))
        lines.append(existing_line)
        if floor and existing_parking is not None and existing_parking < floor:
            # Certain even though its size is not: the missing terms only add.
            lines.append(
                f"Parking Shortfall: at least {floor - existing_parking} space(s).\n"
                "    [APPLICANT TO ADDRESS] A shortfall has to be justified in the SEE. Raise it\n"
                "    with the Duty Planner before lodging.")
        if estimate:
            lines.append(
                "[APPLICANT TO COMPLETE] The rate above adds a term that was not supplied "
                f"({', '.join(estimate['supply'])}), so it\n"
                "    cannot be reduced to a space count and no compliance is claimed here. "
                "Supply it\n    and re-generate, or work the rate out against DCP Chapter 7 "
                "Schedule 1 and address\n    any shortfall."
            )
        else:
            lines.append(
                "[APPLICANT TO COMPLETE] The rate above cannot be turned into a space count from\n"
                "    the details supplied, so no compliance is claimed here. Work it out against\n"
                "    DCP Chapter 7 Schedule 1 and address any shortfall."
            )
        return "\n    ".join(lines)

    required = estimate["spaces_required"]

    # An E2 site may or may not be inside the CBD as Map 1 draws it, and the two
    # rates can differ by more than a factor of four. Asserting either one would
    # be inventing the answer to a question this repo cannot settle — but
    # declining to assess at all would give up the guarantee that matters most
    # here, that a shortfall is never written up as adequate. So both rates are
    # assessed, and the draft only defers where they actually disagree about the
    # outcome.
    cbd = cbd_spaces(floor_area or None) if zone_code == "E2" else None
    cbd_required = cbd["spaces_required"] if cbd else None
    alternatives = sorted({required, cbd_required}) if cbd_required is not None else [required]
    ambiguous = len(alternatives) > 1

    if ambiguous:
        lines.append(f"Required Spaces:     {required} (DCP Chapter 7 Schedule 1) or "
                     f"{cbd_required} (the fixed CBD rate, clause 7.7.3.1)")
    else:
        lines.append(f"Required Spaces:     {required}")
    lines.append(f"Basis:               {'; '.join(estimate['basis'])}")
    lines.append(existing_line)

    worst, best = max(alternatives), min(alternatives)

    if existing_parking is None:
        lines.append(
            "[APPLICANT TO COMPLETE] The number of existing on-site spaces was not stated,\n"
            "    so compliance is not assessed here. State it and address any shortfall."
        )
    elif existing_parking >= worst:
        # Compliant on either reading, so which rate applies does not change the
        # conclusion and the draft can state it plainly.
        lines.append(
            f"Parking Compliance: the {existing_parking} space(s) provided meet the DCP "
            f"requirement of {required}."
            + (f" They also meet the fixed CBD rate of {cbd_required}, so the "
               "conclusion holds whichever rate applies." if ambiguous else "")
        )
    else:
        gap = (f"between {best - existing_parking} and {worst - existing_parking} space(s), "
               f"depending on which rate applies"
               if ambiguous and existing_parking < best
               else f"{worst - existing_parking} space(s) under Schedule 1, but none under "
                    f"the fixed CBD rate" if ambiguous
               else f"{required - existing_parking} space(s)")
        lines.append(
            f"Parking Shortfall: {gap}.\n"
            "    [APPLICANT TO ADDRESS] A shortfall has to be justified in the SEE. Nearby\n"
            "    on-street or public parking is an argument for a variation, not evidence of\n"
            "    compliance; Council may also accept a contribution in lieu. Raise it with the\n"
            "    Duty Planner before lodging."
        )

    if ambiguous:
        lines.append(
            "[APPLICANT TO RESOLVE] This site is zoned E2, so it may fall within the\n"
            "    Lismore CBD as defined on Map 1 of DCP Chapter 7. Which rate applies is not\n"
            "    a detail: Schedule 1 applies outside the CBD (clause 7.7.2) and gives\n"
            f"    {required} space(s), while inside it the fixed rate of 3.3 spaces/100m² GFA\n"
            f"    (clause 7.7.3.1) gives {cbd_required}. If the site is in the CBD, a\n"
            "    deemed parking credit for the existing building (clause 7.7.3.4) reduces the\n"
            "    requirement further, and a shortfall may be met by a contribution in lieu\n"
            "    rather than by construction (clause 7.7.3.3). Confirm the site's position on\n"
            "    Map 1 with the Duty Planner, then state the applicable requirement here."
        )

    if estimate.get("caveat"):
        # Wrapped to the document's rule width. The café caveat is a paragraph
        # explaining which reading of Schedule 1's "(whichever is greater)" the
        # figure above follows, and as one unbroken line it is the thing an
        # applicant scrolls past rather than reads.
        lines.append("\n    ".join(
            textwrap.wrap(f"Note: {estimate['caveat']}", width=76,
                          subsequent_indent="  ")
        ))

    return "\n    ".join(lines)


def _bushfire_section(is_bushfire):
    if is_bushfire:
        return (
            "The site is on bushfire prone land. Planning for Bushfire Protection applies,\n"
            "    a bushfire assessment is required, and the development may be integrated\n"
            "    development requiring referral to the RFS."
        )
    if is_bushfire is False:
        return "The site is not mapped as bushfire prone land."
    return "[APPLICANT TO COMPLETE] Bushfire prone status has not been established."


def _dcp_statement(parking_block: str) -> tuple[str, bool]:
    """What sections 6 and 7 may say about the DCP, and whether it is a finding.

    Parking is the only DCP control this works out, so the most it can say is that the
    parking complies. The rest of the DCP is the applicant's to go through.
    """
    rest = ("[APPLICANT TO COMPLETE] List the other DCP chapters that apply, and say how the\n"
            "    proposal meets each one or why a variation is justified.")
    # Short at one rate and not at the other: which applies is not settled.
    if "Parking Shortfall" in parking_block and "but none under" not in parking_block:
        return ("The proposal does not provide the parking Chapter 7 asks for. Section 4.2.2 sets out\n"
                f"    the shortfall, and it must be justified there.\n    {rest}", False)
    if "Parking Compliance" in parking_block and "[APPLICANT" not in parking_block.split("Parking Compliance")[0]:
        return f"The proposal provides the parking Chapter 7 asks for (section 4.2.2).\n    {rest}", True
    return ("[APPLICANT TO ADDRESS PARKING - section 4.2.2 does not establish that the proposal\n"
            f"    complies with Chapter 7.]\n    {rest}", False)


def draft_see(arguments: dict) -> str:
    """The draft, as text. `arguments` are the tool's own, already validated."""
    # property_address, zone_code, proposed_use, development_type and
    # floor_area_sqm are declared required, and validate_arguments rejects a call
    # that omits one or sends it empty — so they are read directly. Defaulting
    # them here would only mask that gate if it ever regressed.
    property_address = arguments["property_address"]
    zone_code = arguments["zone_code"].upper()
    proposed_use = arguments["proposed_use"]
    development_type: str = arguments["development_type"]
    floor_area = arguments["floor_area_sqm"]

    lot_dp = arguments.get("lot_dp", "[LOT/DP NOT PROVIDED]")
    site_area = arguments.get("site_area_sqm", "[NOT PROVIDED]")
    existing_use = arguments.get("existing_use", "Vacant/Unknown")
    building_description = arguments.get("building_description", "[NOT PROVIDED]")
    hours = arguments.get("hours_of_operation", "[NOT PROVIDED]")
    num_employees = arguments.get("num_employees")
    num_customers = arguments.get("num_customers")
    employees_line = num_employees if num_employees is not None else "[NOT PROVIDED]"
    customers_line = num_customers if num_customers is not None else "[NOT PROVIDED]"
    estimated_cost = arguments.get("estimated_cost", 0)
    # Constraints the caller did not assert are looked up from the address, so
    # the draft is not silent about flooding on a Lismore site.
    is_flood, is_heritage, is_bushfire, constraint_note = _site_constraints(
        property_address,
        arguments.get("is_flood_affected"),
        arguments.get("is_heritage"),
    )
    # Left as None when not supplied. Defaulting to 0 would state a fact about
    # the site the applicant never gave, and the parking section declines to
    # assess compliance against an unstated figure rather than assuming one.
    existing_parking = arguments.get("existing_parking_spaces")
    applicant_name = arguments.get("applicant_name", "[APPLICANT NAME]")

    # Get zone information
    zone_info = ZONES.get(zone_code, {})
    zone_name = zone_info.get("name", "Unknown Zone")
    zone_objectives = zone_info.get("objectives", [])

    # The prose below varies on these rather than re-testing the same substrings
    # at each use, which is how "cafe" came to be checked four separate ways and
    # how an accented "café" slipped past all of them.
    is_centre = zone_code == "E2"
    internal_only = development_type in ("change_of_use", "fitout")
    is_food_premises = does("food", proposed_use)
    is_venue = does("venue", proposed_use)

    # Permissibility from the shared classifier, so this draft and
    # check_permissibility can't disagree about the same land use
    classification = classify_land_use(proposed_use, zone_info, zone_code)
    if not classification:
        permissibility, permissibility_detail = "Unknown", ""
    elif classification["permissible"] is True:
        permissibility = "Permitted with consent"
        permissibility_detail = classification["statement"]
    elif classification["permissible"] is False:
        permissibility = "Prohibited"
        permissibility_detail = classification["statement"]
    else:
        permissibility = "To be confirmed"
        permissibility_detail = classification["statement"]

    # Sections 6 and 7 rest on section 4.1.2. They used to claim permission whatever
    # it had found, so a draft could call a use prohibited and then permissible.
    if permissibility == "Permitted with consent":
        lep_statement = ("The proposal is consistent with Lismore LEP 2012. The use is permissible\n"
                         f"    with consent in the {zone_code} zone.")
        permitted_line = f"Is permissible in the {zone_code} - {zone_name} zone"
        suits = "The site is in a zone that permits the proposed use."
    else:
        lep_statement = ("[APPLICANT TO ADDRESS PERMISSIBILITY - section 4.1.2 does not establish that\n"
                         f"    the use is permitted in the {zone_code} zone. Settle this with Council before lodging.]")
        permitted_line = "[PERMISSIBILITY NOT ESTABLISHED - see section 4.1.2]"
        suits = "[APPLICANT TO ADDRESS - permissibility is not established]"

    parking_block = _parking_section(
        proposed_use, floor_area, existing_parking, num_employees, zone_code
    )

    dcp_statement, parking_complies = _dcp_statement(parking_block)
    dcp_line = ("Provides the car parking required by DCP Chapter 7" if parking_complies
                else "[STATE HOW THE DCP IS MET - see sections 4.2 and 6]")

    # A venue is judged on its noise and its patrons, so nothing here may call it quiet.
    if is_venue:
        noise = ("[APPLICANT TO ADDRESS] A venue is assessed on noise, patrons and closing time. State the\n"
                 "    patron number, any music, and what an acoustic report found.")
    elif is_food_premises:
        noise = ("The sources of noise are customers, kitchen equipment and any exhaust fan. [APPLICANT TO\n"
                 "    STATE where the exhaust and any plant are, and the nearest homes]")
    else:
        noise = "[APPLICANT TO DESCRIBE the sources of noise, and the nearest homes]"
    people = (f"at most {num_customers} customers at a time" if num_customers is not None
              else "[NUMBER] customers at a time")

    jobs = f"The proposal employs {num_employees} people. " if num_employees else ""

    # Sections 61 to 64 of the Regulation: demolition, fire safety on a change of use with no
    # building work, and upgrading a building that is being altered.
    upgrade = ("[APPLICANT TO ADDRESS whether the building should be upgraded. Council must consider it where\n"
               "    the work covers more than half the building, or its fire safety is inadequate (EP&A\n"
               "    Regulation 2021, section 64)]")
    regulation = {
        "change_of_use": ("[APPLICANT TO ADDRESS fire safety. Where no building work is proposed, Council must\n"
                          "    consider whether the building's fire protection and structure suit it (EP&A\n"
                          "    Regulation 2021, section 62)]"),
        "alteration": upgrade,
        "fitout": upgrade,
    }.get(development_type, "[APPLICANT TO CONFIRM with Council whether the EP&A Regulation 2021 raises any other matter]")

    # Calculate DA fee
    fee_info = calculate_da_fee(estimated_cost) if estimated_cost else {"estimated_fee": None}
    # Either may legitimately be unknown at draft stage, so format defensively
    # instead of applying a currency format to a placeholder string.
    cost_line = f"${estimated_cost:,.2f}" if estimated_cost else "[TO BE PROVIDED]"
    fee = fee_info.get("estimated_fee")
    fee_line = f"${fee:,.2f}" if isinstance(fee, (int, float)) else "[CALCULATE ONCE COST OF WORKS IS KNOWN]"

    # Development type description
    dev_type_desc = {
        "new_building": "Construction of a new building",
        "alteration": "Alterations and additions to existing building",
        "change_of_use": "Change of use of existing premises",
        "fitout": "Internal fitout of existing premises"
    }.get(development_type, development_type)

    # Build the SEE document
    see_document = f"""
    ================================================================================
                        STATEMENT OF ENVIRONMENTAL EFFECTS
    ================================================================================

    Prepared for: {applicant_name}
    Property: {property_address}
    Date: [INSERT DATE]

    ================================================================================
    1. INTRODUCTION
    ================================================================================

    This Statement of Environmental Effects (SEE) has been prepared in support of a
    Development Application for {dev_type_desc.lower()} at {property_address}.

    The proposal seeks consent for {proposed_use} within an existing {existing_use.lower()}
    premises.

    ================================================================================
    2. SITE DESCRIPTION
    ================================================================================

    2.1 Property Details
    --------------------
    Address:            {property_address}
    Legal Description:  {lot_dp}
    Site Area:          {site_area} m²
    Zone:               {zone_code} - {zone_name}

    2.2 Existing Development
    ------------------------
    The site currently contains {existing_use.lower() if existing_use != "Vacant/Unknown" else "a vacant premises"}.

    2.3 Site Constraints
    --------------------
    Flood:      {"Within the flood planning area" if is_flood else ("Applicant advises not flood affected - verify with Council" if is_flood is False else "NOT ESTABLISHED - see 4.1.4. Cannot be ruled out from mapping alone in this LGA")}
    Heritage:   {"Heritage item or conservation area" if is_heritage else ("Not a heritage item or conservation area" if is_heritage is False else "Not established")}
    Bushfire:   {"Bushfire prone land" if is_bushfire else ("Not mapped as bushfire prone" if is_bushfire is False else "Not established")}

    {constraint_note}

    2.4 Surrounding Context
    -----------------------
    The site is located within the {zone_name} zone. The surrounding area is
    [APPLICANT TO DESCRIBE: the adjoining properties, their uses and the streetscape].

    ================================================================================
    3. PROPOSED DEVELOPMENT
    ================================================================================

    3.1 Development Overview
    ------------------------
    Development Type:   {dev_type_desc}
    Proposed Use:       {proposed_use.title()}
    Floor Area:         {floor_area} m²

    3.2 Description of Works
    ------------------------
    {building_description}

    3.3 Operational Details
    -----------------------
    Hours of Operation: {hours}
    Number of Employees: {employees_line}
    Maximum Customers:  {customers_line}

    3.4 Estimated Cost
    ------------------
    Cost of Works:      {cost_line}
    DA Lodgement Fee:   {fee_line}

    ================================================================================
    4. PLANNING FRAMEWORK ASSESSMENT
    ================================================================================

    4.1 Lismore Local Environmental Plan 2012
    ------------------------------------------

    4.1.1 Zoning
    The site is zoned {zone_code} - {zone_name} under Lismore LEP 2012.

    Zone Objectives:
    {chr(10).join(f"• {obj}" for obj in zone_objectives[:3]) if zone_objectives else "[REFER TO LEP]"}

    4.1.2 Permissibility
    {permissibility_detail if permissibility_detail else f"The proposed {proposed_use} is {permissibility.lower()} in Zone {zone_code}."}

    Development consent is required for this proposal.

    4.1.3 Development Standards
    Height:             {"Not applicable - no external works" if internal_only else "[CHECK HEIGHT MAP]"}
    Floor Space Ratio:  {"Not applicable - no increase in GFA" if internal_only else "[CHECK FSR MAP]"}

    4.1.4 Clause 5.21 - Flood Planning
    {_flood_section(is_flood, development_type)}

    4.1.5 Heritage
    {_heritage_section(is_heritage)}

    4.1.6 Bushfire
    {_bushfire_section(is_bushfire)}

    4.2 Lismore Development Control Plan
    -------------------------------------

    4.2.1 Chapter 2 - Commercial Development
    {"[APPLICANT TO ADDRESS] Chapter 2 has detailed controls for the Lismore CBD and some centres. Ask the" + chr(10) + "    Duty Planner whether this address is inside one of its maps, and address the controls if so." if is_centre else "[APPLICANT TO CONFIRM whether Chapter 2 applies to this site, and address it if so.]"}

    4.2.2 Chapter 7 - Off-Street Car Parking
    {parking_block}

    4.3 State Environmental Planning Policies
    -----------------------------------------
    [APPLICANT TO COMPLETE] The SEPPs relevant to this proposal must be identified and
    addressed. Which apply depends on the use and the site - commonly the Housing SEPP,
    the Exempt and Complying Development Codes, Transport and Infrastructure, Resilience
    and Hazards (contamination, clause 4.6 of Chapter 4 applies to a change to a more
    sensitive use), and Industry and Employment for advertising. Do not state that no
    SEPP precludes consent unless that has actually been checked.

    ================================================================================
    5. ENVIRONMENTAL IMPACT ASSESSMENT
    ================================================================================

    5.1 Visual Impact
    -----------------
    {"The proposal involves internal works only with no change to the external appearance of the building. There is no adverse visual impact." if internal_only else "[ASSESS VISUAL IMPACT OF PROPOSED WORKS]"}

    5.2 Traffic and Parking
    -----------------------
    The proposed {proposed_use.lower()} will have {people}. Section 4.2.2 deals with parking.

    [APPLICANT TO DESCRIBE deliveries, the nearest public transport and how people reach the site]

    5.3 Noise and Amenity
    ---------------------
    The proposed hours of operation are {hours}.
    [APPLICANT TO STATE WHETHER ANY MUSIC OR ENTERTAINMENT IS PROPOSED]

    {noise}

    5.4 Waste Management
    --------------------
    {"Food waste and general waste will be stored in appropriate bins within the premises and collected by a licensed waste contractor." if is_food_premises else "Waste will be managed in accordance with Council requirements."}

    5.5 Stormwater and Drainage
    ---------------------------
    {"The proposal involves internal works only and does not change stormwater or drainage." if internal_only else "[APPLICANT TO ADDRESS STORMWATER MANAGEMENT]"}

    ================================================================================
    6. SECTION 4.15 MATTERS FOR CONSIDERATION
    ================================================================================

    (a)(i) Environmental Planning Instruments
    {lep_statement}

    (a)(ii) Draft Environmental Planning Instruments
    [APPLICANT TO CONFIRM whether any draft instrument on exhibition affects the site. Ask Council.]

    (a)(iii) Development Control Plans
    {dcp_statement}

    (a)(iiia) Planning Agreements
    [APPLICANT TO CONFIRM that no planning agreement applies to the land]

    (a)(iv) Regulations
    {regulation}

    (b) Likely Impacts
    {jobs}The likely impacts are assessed in section 5. {"The works are internal only." if internal_only else ""}
    [APPLICANT TO SUMMARISE what section 5 found, once it is complete, and how each impact is managed]

    (c) Suitability of the Site
    {suits}
    [APPLICANT TO ADDRESS how the site's constraints in section 2.3 are dealt with]

    (d) Submissions
    To be addressed following public exhibition (if required).

    (e) Public Interest
    [APPLICANT TO ADDRESS: how the proposal serves the zone objectives in section 4.1.1, and what
    it offers the area]

    ================================================================================
    7. CONCLUSION
    ================================================================================

    This Statement of Environmental Effects has assessed the proposed
    {proposed_use.lower()} at {property_address}.

    The proposal:
    • {permitted_line}
    • {dcp_line}
    • [ADD A POINT for each finding in sections 4 and 5 that supports the proposal]

    It is requested that Council grant consent to this Development Application.

    ================================================================================
                                  END OF DOCUMENT
    ================================================================================

    NOTES FOR APPLICANT:
    --------------------
    1. Replace all [BRACKETED TEXT] with actual information
    2. Attach required plans and supporting documents
    3. Verify all information before lodgement
    4. Consult Duty Planner if uncertain about any requirements
       - Available: Tuesdays and Thursdays, 8:30am-10:30am
       - Location: Corporate Centre, Goonellabah
       - Phone: (02) 6625 0500

    Generated by: Lismore DA MCP Server
    """

    return see_document
