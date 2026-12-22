"""What Council has already approved or refused at a site."""

import json

from mcp.types import TextContent

from lismore_da_mcp.registry import tool
from lismore_da_mcp.site_history import history


@tool(
    name='site_history',
    description=(
        "What Lismore Council has already decided at a site: the business applications lodged there since "
        "2011, with the outcome, the dates and what each was for, and the hours or charges where they were "
        "read off the notice. Use it before a business signs a lease or lodges. A refusal, or a limit on "
        "hours, at the same address is the best single guide to what Council will ask about, and an earlier "
        "consent is evidence of the existing use that the Section 7.11 allowance needs. Takes an address or a "
        "lot and plan number. Covers the CBD, the commercial strips and the industrial estates from a dated "
        "copy of Council's public DA Tracker, so say the date it gives. Leaves out homes."
    ),
    properties={
        'address': {'type': 'string', 'description': "Street address, e.g. '133 Keen Street, Lismore'. Needed unless lot_dp is given, and the better of the two, because lots are renumbered."},
        'lot_dp': {'type': 'string', 'description': "Optional. The lot and plan number, e.g. 'Lot 1 DP 11350'. Used instead of the address when both are given."},
    },
)
def site_history(arguments: dict):
    answer = history(arguments.get("address") or "", arguments.get("lot_dp") or "")
    return [TextContent(type="text", text=json.dumps(answer, indent=2, ensure_ascii=False))]
