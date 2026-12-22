"""Statement of Environmental Effects: guidance, drafting and the official form."""

import base64
import json
import tempfile
from pathlib import Path
from urllib.parse import quote

from mcp.types import BlobResourceContents, EmbeddedResource, TextContent

from lismore_da_mcp.config import DOCS_DIR, PUBLIC_MODE, SEE_TEMPLATE_PATH
from lismore_da_mcp.data.see_templates import SEE_TEMPLATES
from lismore_da_mcp.registry import tool
from lismore_da_mcp.see.draft import draft_see
from lismore_da_mcp.see.fields import PURPOSE_WRITTEN_SEE_HEADINGS, SEE_QUESTIONS, SEE_TEMPLATE_SCOPE
from lismore_da_mcp.see.fill import fill_see_pdf
from lismore_da_mcp.see.generate import generate_see_form_data
from lismore_da_mcp.vocabulary import SEE_SECTION_SYNONYMS, resolve, unresolved_error


@tool(
    name='get_see_template',
    description='Get Statement of Environmental Effects (SEE) section template with prompts for what to include. Returns structured guidance for writing each section of an SEE.',
    properties={
        'section': {'type': 'string', 'description': "SEE section: 'site_description', 'proposal_description', 'planning_framework', 'environmental_impacts', 'mitigation_measures', 'section_4_15_matters', or 'all'"},
    },
    required=['section'],
)
def get_see_template(arguments: dict):
    section = arguments.get("section", "all").lower()

    if section == "all":
        result = {
            "see_template": SEE_TEMPLATES,
            "usage": "Use these headings and prompts to structure your Statement of Environmental Effects",
            "source": "Based on EP&A Regulation Schedule 1 and Lismore Council requirements"
        }
    else:
        match = resolve(section, SEE_TEMPLATES, SEE_SECTION_SYNONYMS)
        if match.key:
            result = {
                "section": match.key,
                "template": SEE_TEMPLATES[match.key],
                "source": "Based on EP&A Regulation Schedule 1 and Lismore Council requirements"
            }
            if match.how != "exact":
                result["interpreted_as"] = f"Read '{section}' as section '{match.key}'."
        else:
            result = unresolved_error(section, match, "SEE section", SEE_TEMPLATES)

    return [TextContent(type="text", text=json.dumps(result, indent=2))]


@tool(
    name='generate_see_draft',
    description='Generate a draft Statement of Environmental Effects (SEE) document based on proposal details. Automatically pulls in zone information, parking requirements, flood planning, and other relevant data to create a structured SEE ready for review and refinement.',
    properties={
        'property_address': {'type': 'string', 'description': 'Street address of the property'},
        'lot_dp': {'type': 'string', 'description': "Lot and DP number (e.g., 'Lot 1 DP 123456')"},
        'zone_code': {'type': 'string', 'description': "Zone code (e.g., 'E2', 'R1', 'MU1')"},
        'site_area_sqm': {'type': 'number', 'description': 'Site area in square metres', 'minimum': 0},
        'existing_use': {'type': 'string', 'description': 'Current/existing use of the property'},
        'proposed_use': {'type': 'string', 'description': "Proposed land use (e.g., 'restaurant or cafe', 'shop', 'dwelling house')"},
        'development_type': {'type': 'string', 'description': "Type of development: 'new_building', 'alteration', 'change_of_use', 'fitout'"},
        'floor_area_sqm': {'type': 'number', 'description': 'Gross floor area of the proposal in square metres', 'minimum': 0},
        'building_description': {'type': 'string', 'maxLength': 5000, 'description': "Description of proposed works (e.g., 'Internal fitout for cafe with kitchen, counter, and 8-seat dining area')"},
        'hours_of_operation': {'type': 'string', 'description': "Proposed hours of operation (e.g., '7am-4pm Monday to Saturday')"},
        'num_employees': {'type': 'integer', 'description': 'Number of employees', 'minimum': 0},
        'num_customers': {'type': 'integer', 'description': 'Maximum number of customers/patrons at any time', 'minimum': 0},
        'estimated_cost': {'type': 'number', 'description': 'Estimated cost of development works in dollars', 'minimum': 0},
        'is_flood_affected': {'type': 'boolean', 'description': 'Is the property within the flood planning area?'},
        'is_heritage': {'type': 'boolean', 'description': 'Is the property a heritage item or in a heritage conservation area?'},
        'existing_parking_spaces': {'type': 'integer', 'description': 'Number of existing on-site parking spaces (0 if none)', 'minimum': 0},
        'applicant_name': {'type': 'string', 'description': 'Name of the applicant'},
    },
    required=['property_address', 'zone_code', 'proposed_use', 'development_type', 'floor_area_sqm'],
    local_only=True,
)
def generate_see_draft(arguments: dict):
    return [TextContent(type="text", text=draft_see(arguments))]


def _see_form(arguments: dict, name: str):
    """Shared implementation for preview_see_form and fill_see_pdf.

    The two differ only in what they do with the generated form data, and
    `name` selects which. Kept as one function so the scope checks, blocking
    issues and field derivation cannot drift between preview and fill — a
    preview that did not match what got written would be worse than none.
    """
    shared_keys = (
        "applicant_name", "property_address", "lot_dp", "zone_code", "proposed_use",
        "development_type", "floor_area_sqm", "minor_development_type",
        "building_description", "site_description", "surrounding_context", "existing_use",
        "hours_of_operation", "num_employees", "num_customers", "estimated_cost",
        "is_flood_affected", "is_bushfire_prone", "is_heritage", "in_heritage_conservation_area",
        "internal_works_only", "parking_spaces_provided", "stormwater_to_council_system",
        "unit", "street_number", "street", "suburb", "building_name",
        "lot", "plan_type", "plan_number", "section", "answers", "comments",
    )
    kwargs = {key: arguments[key] for key in shared_keys if key in arguments}
    result = generate_see_form_data(**kwargs)

    form_data = result["fields"]
    unanswered = result["unanswered_questions"]
    blocking = result["blocking_issues"]

    # The form cannot be written while a scope or identification issue stands.
    if blocking:
        return [TextContent(type="text", text=json.dumps({
            "success": False,
            "blocking_issues": blocking,
            "purpose_written_see_headings": (
                PURPOSE_WRITTEN_SEE_HEADINGS
                if any("Minor Development Only" in issue for issue in blocking) else None
            ),
            "template_scope": SEE_TEMPLATE_SCOPE,
            "next_step": "Resolve the issues above, or use generate_see_draft to build a purpose-written SEE.",
        }, indent=2))]

    summary = {
        "applicant": form_data["applicant_name"],
        "premises": " ".join(p for p in (
            form_data["address_number"], form_data["street_name"], form_data["suburb"]) if p),
        "land": " ".join(p for p in (
            f"Lot {form_data['lot']}" if form_data["lot"] else "",
            # the form's box is labelled DP, so a deposited plan carries no prefix there
            f"DP {form_data['dp']}" if form_data["dp"].isdigit() else form_data["dp"]) if p),
        "development_type": arguments.get("minor_development_type"),
        "questions_answered": len(SEE_QUESTIONS) - len([q for q in unanswered if q["key"] in SEE_QUESTIONS]),
        "questions_total": len(SEE_QUESTIONS),
    }

    if name == "preview_see_form":
        # Every field that will be written, so review sees exactly what the PDF gets.
        ticks = {
            key: ("Yes" if form_data.get(f"{key}_yes") else "No" if form_data.get(f"{key}_no") else "— unanswered")
            for key in SEE_QUESTIONS
        }
        for key, label in (("flooding", "flooding"), ("bushfire_prone", "bushfire prone"),
                           ("stormwater_council", "stormwater to Council system")):
            value = form_data.get(key)
            ticks[label] = "Yes" if value else "No" if value is False else "— unanswered"

        return [TextContent(type="text", text=json.dumps({
            # Present on both paths, so callers can check it.
            "success": True,
            "summary": summary,
            "text_fields": {
                key: value for key, value in form_data.items()
                if not key.endswith(("_yes", "_no")) and isinstance(value, str) and value
            },
            "empty_text_fields": [
                key for key, value in form_data.items()
                if not key.endswith(("_yes", "_no")) and isinstance(value, str) and not value
            ],
            "tick_boxes": ticks,
            "derived_answers": result["derived_answers"],
            "unanswered_questions": unanswered,
            "parking": result["parking"],
            "required_documents": result["required_documents"],
            "next_step": (
                "Collect answers to the unanswered questions and re-send them in `answers`/`comments`, "
                "then call fill_see_pdf. Unanswered questions are left blank on the form."
            ),
        }, indent=2))]

    # --- fill_see_pdf ------------------------------------------------------
    # Sanitize unconditionally: .name strips any directory components (including
    # absolute paths and ../ traversal), so this can only ever resolve to a bare
    # filename inside the directory we choose below.
    output_filename = Path(arguments.get("output_filename") or "SEE_filled.pdf").name
    if not output_filename or output_filename in (".", ".."):
        output_filename = "SEE_filled.pdf"
    if not output_filename.endswith(".pdf"):
        output_filename += ".pdf"

    pdf_bytes: bytes | None = None
    if PUBLIC_MODE:
        # The filled form carries the applicant's details: it exists only inside
        # this block, and the directory is removed however the fill ends.
        with tempfile.TemporaryDirectory(prefix="see_") as tmp_dir:
            output_path = Path(tmp_dir) / output_filename
            fill_result = fill_see_pdf(form_data, output_path)
            if fill_result["success"]:
                pdf_bytes = output_path.read_bytes()
    else:
        output_dir = DOCS_DIR / "output"
        output_dir.mkdir(exist_ok=True)
        output_path = output_dir / output_filename
        fill_result = fill_see_pdf(form_data, output_path)

    if not fill_result["success"]:
        return [TextContent(type="text", text=json.dumps({
            "success": False,
            "error": fill_result.get("error", "Failed to fill PDF."),
            "template": SEE_TEMPLATE_PATH.name,
        }, indent=2))]

    notes = [
        "Answer every blank question by hand before lodging — blanks are questions, not answers of 'No'",
        "Sign and date the declaration on page 7",
        "Lodge via NSW Planning Portal",
    ]
    if fill_result["overflowed_fields"]:
        notes.insert(0, (
            "Text longer than the printed box, trimmed to fit: "
            + ", ".join(fill_result["overflowed_fields"])
            + ". Continue it on an attachment; page 1's supporting-information box has been ticked."
        ))
    if fill_result["unresolved_fields"]:
        notes.insert(0, (
            "No box could be located in the template for: "
            + ", ".join(fill_result["unresolved_fields"])
            + " — complete these by hand."
        ))
    if fill_result["template_layout_changed"]:
        notes.insert(0, (
            "WARNING: the template's layout no longer matches what this tool expects ("
            + "; ".join(fill_result["template_layout_changed"])
            + "). Check every field position before lodging."
        ))

    response = {
        "success": True,
        "summary": summary,
        "unanswered_questions": unanswered,
        "derived_answers": result["derived_answers"],
        "required_documents": result["required_documents"],
        "parking": result["parking"],
        "notes": notes,
    }

    if pdf_bytes is None:
        response["output_path"] = str(output_path)
        return [TextContent(type="text", text=json.dumps(response, indent=2))]

    # Sent as a separate binary resource rather than base64 inside the JSON, so
    # the PDF does not land in the model's context as text.
    response["output_filename"] = output_filename
    notes.insert(0, (
        "The filled PDF is attached to this result as a separate application/pdf "
        "resource; nothing is kept on the server."
    ))
    return [
        TextContent(type="text", text=json.dumps(response, indent=2)),
        EmbeddedResource(
            type="resource",
            resource=BlobResourceContents(
                uri=f"lismore-da://see/{quote(output_filename)}",
                mime_type="application/pdf",
                blob=base64.b64encode(pdf_bytes).decode("ascii"),
            ),
        ),
    ]


# --- the official form's arguments ------------------------------------------
#
# preview_see_form and fill_see_pdf take exactly the same input: one shows what
# will be written, the other writes it. `_see_form()` already keeps their
# *behaviour* in step, for the reason given in its docstring — a preview that
# did not match what got written would be worse than no preview. This keeps
# their *schemas* in step too. They were 37 identical lines duplicated across
# both decorators, differing only in fill's extra output_filename, with nothing
# to stop an edit landing in one and not the other.

_SEE_FORM_NOTE = (
    ' A complete call needs only the eight required arguments — the address and'
    ' lot/DP components are parsed out of property_address and lot_dp, and the'
    ' optional arguments refine the answers rather than being needed to get one.'
)

_SEE_FORM_REQUIRED = ['applicant_name', 'property_address', 'lot_dp', 'zone_code', 'proposed_use', 'development_type', 'floor_area_sqm', 'minor_development_type']

_SEE_FORM_PROPERTIES = {
'applicant_name': {'type': 'string', 'description': 'Full name of the applicant'},
'minor_development_type': {'type': 'string', 'description': 'REQUIRED. Which of the four development types this Council template covers: dwelling_single_storey, residential_addition_single_storey, ancillary_residential_structure, strata_subdivision. Plain wording is accepted and resolved - "shed", "carport", "pool", "extension", "single storey dwelling". Anything outside that scope (commercial work, change of use, multi-storey) cannot use this form - build a purpose-written SEE with generate_see_draft instead.'},
'property_address': {'type': 'string', 'description': "Full street address, e.g. '45 Keen Street, Lismore NSW 2480' or 'Shop 3, 88 Keen Street, Lismore NSW 2480'. This is normally all that is needed: unit, street_number, street and suburb are parsed out of it. Supply those separately only to correct a parse."},
'unit': {'type': 'string', 'description': "Optional override. Derived from property_address when omitted. Tenancy identifier if any, e.g. 'Shop 3', 'Unit 2'"},
'street_number': {'type': 'string', 'description': "Optional override. Derived from property_address when omitted. Street number only, e.g. '88' or '5-7'"},
'street': {'type': 'string', 'description': "Optional override. Derived from property_address when omitted. Street name only, e.g. 'Keen Street'"},
'suburb': {'type': 'string', 'description': 'Optional override. Derived from property_address when omitted — but a single-segment address like "Keen Street" has nothing identifying a suburb, so supply it there. Suburb only, without NSW or postcode'},
'building_name': {'type': 'string', 'description': 'Building name, if known'},
'lot_dp': {'type': 'string', 'description': "Land identifier as text, e.g. 'Lot 12 DP 758651', 'Lot 5 Section 3 DP 1234' or 'SP 12345'. This is normally all that is needed: lot, plan_type, plan_number and section are parsed out of it. Supply those separately only to correct a parse. The form is not generated without a plan number."},
'lot': {'type': 'string', 'description': 'Optional override. Derived from lot_dp when omitted. Lot number on its own'},
'plan_type': {'type': 'string', 'description': 'Optional override. Derived from lot_dp when omitted. DP (Deposited), SP (Strata) or CP (Community) plan; case is normalised'},
'plan_number': {'type': 'string', 'description': "Optional override. Derived from lot_dp when omitted. Plan number on its own, e.g. '758651'"},
'section': {'type': 'string', 'description': 'Optional override. Derived from lot_dp when omitted. Section number, if the land has one'},
'zone_code': {'type': 'string', 'description': "Zone code under Lismore LEP 2012, e.g. 'R1', 'E2'. Employment zones replaced the B-series codes in 2023."},
'proposed_use': {'type': 'string', 'description': "Proposed land use, e.g. 'dwelling house', 'shed'"},
'development_type': {'type': 'string', 'description': "Type: 'new_building', 'alteration', 'change_of_use', 'fitout'"},
'floor_area_sqm': {'type': 'number', 'description': 'Floor area in square metres', 'minimum': 0},
'building_description': {'type': 'string', 'maxLength': 5000, 'description': "Description of the proposed works, in the applicant's own words. Used verbatim as the description of development."},
'site_description': {'type': 'string', 'maxLength': 5000, 'description': 'Physical description of the site: shape, slope, vegetation, waterways'},
'surrounding_context': {'type': 'string', 'maxLength': 5000, 'description': 'Land uses and development on surrounding land'},
'existing_use': {'type': 'string', 'description': 'Present and previous use of the site'},
'hours_of_operation': {'type': 'string', 'description': 'Proposed operating hours, where the use has any'},
'num_employees': {'type': 'integer', 'description': 'Number of employees', 'minimum': 0},
'num_customers': {'type': 'integer', 'description': 'Maximum customers at any time', 'minimum': 0},
'estimated_cost': {'type': 'number', 'description': 'Estimated cost of works in dollars', 'minimum': 0},
'is_flood_affected': {'type': 'boolean', 'description': 'Is the site flood prone? Omit if unknown - the tick is then left blank rather than guessed.'},
'is_bushfire_prone': {'type': 'boolean', 'description': 'Is the site bushfire prone? Omit if unknown.'},
'is_heritage': {'type': 'boolean', 'description': 'Is the site a heritage item under LEP 2012 Schedule 5? Omit if unknown.'},
'in_heritage_conservation_area': {'type': 'boolean', 'description': 'Is the site within a heritage conservation area? Omit if unknown.'},
'internal_works_only': {'type': 'boolean', 'description': 'True if the works are wholly internal. Lets the excavation and vegetation questions be answered from that fact.'},
'parking_spaces_provided': {'type': 'integer', 'description': 'Off-street parking spaces provided on site. Compared against the DCP Chapter 7 rate so any shortfall is stated.', 'minimum': 0},
'stormwater_to_council_system': {'type': 'boolean', 'description': 'True if stormwater goes to the Council drainage system; false if disposed of another way (describe it in comments.stormwater_details).'},
'answers': {'type': 'object', 'description': "The applicant's answers to the form's Yes/No questions, as {question_key: true|false}. Any question left out stays blank on the form and is returned in unanswered_questions - these are declarations signed as true, so they are never filled in on the applicant's behalf. Keys: zone_objectives, dcp_accordance, visually_prominent, inconsistent_streetscape, out_of_character, inconsistent_land_use, setback_variation, privacy_issues, overshadowing, acoustic_issues, views_impact, legal_access, increase_traffic, additional_access, parking_addressed, utilities_available, air_pollution, water_pollution, noise_impacts, excavation, erosion, contamination, sustainable, heritage_impact, aboriginal, remove_vegetation, threatened_species, effluent, trade_waste, hazardous_waste, rainwater_tanks, overland_risks, economic_social, crime_prevention, permissible."},
'comments': {'type': 'object', 'description': "Free text for the form's comment boxes, as {field: text}. Keys: hazards_comments, constraints, surrounding_land_use, planning_comments, context_comment, privacy_comments, access_comments, environmental_comments, flora_comments, waste_comments, social_comments, other_matters, stormwater_details, traffic_amount."},
}

# Only fill writes a file, so only fill takes a filename.
_FILL_ONLY_PROPERTIES = {
    'output_filename': {'type': 'string', 'description': "Output filename only — any path component is stripped. When running locally over stdio, saved to documents/output/; when served publicly over HTTP, attached to the result as an application/pdf resource and never kept on disk. Default: 'SEE_filled.pdf'"},
}


@tool(
    name='preview_see_form',
    description='Preview exactly what will be written into the official Lismore SEE PDF, including every tick. Shows the questions still unanswered and any issue that blocks the form being generated. Review this before calling fill_see_pdf.' + _SEE_FORM_NOTE,
    properties=dict(_SEE_FORM_PROPERTIES),
    required=_SEE_FORM_REQUIRED,
    local_only=True,
)
def preview_see_form(arguments: dict):
    return _see_form(arguments, "preview_see_form")


@tool(
    name='fill_see_pdf',
    description="Fill the official Lismore SEE PDF form and save it. Refuses proposals outside the template's 'Minor Development Only' scope, and refuses to write a blank land identifier. Questions the applicant has not answered are left blank and reported rather than guessed. Run preview_see_form first." + _SEE_FORM_NOTE,
    properties={**_SEE_FORM_PROPERTIES, **_FILL_ONLY_PROPERTIES},
    required=_SEE_FORM_REQUIRED,
    local_only=True,
)
def fill_see_pdf_tool(arguments: dict):
    return _see_form(arguments, "fill_see_pdf")
