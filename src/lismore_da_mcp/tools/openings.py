"""Which businesses the rules allow at an address."""

import json

from mcp.types import TextContent

from lismore_da_mcp.openings import find_premises, what_could_open
from lismore_da_mcp.parking import cbd_location
from lismore_da_mcp.registry import tool


@tool(
    name='what_could_open_here',
    description=(
        "Start here for somebody who has an address and no fixed idea: an owner with an empty shop, or a person "
        "looking at premises. Give it an address and it checks about 40 ordinary kinds of business against the "
        "zoning there and says which are allowed with the fewest extra steps, which are allowed with more to sort "
        "out (a liquor licence, a noise report, a lot of parking, a flood test), which to ask Council about, and which "
        "the zoning table does not allow. Shows what Council has already approved or refused at the address and on "
        "the street. It knows the planning rules and nothing about customers or the building, and it is not a chance "
        "of approval. Show the matched address. Once they pick one, use prepare_prelodgement_brief."
    ),
    properties={
        'address': {'type': 'string', 'description': "Street address, e.g. '135 Keen Street, Lismore'. Needed unless lot_dp is given."},
        'lot_dp': {'type': 'string', 'description': "Optional. The lot and plan number, e.g. 'Lot 1 DP 11350'. Use it where the address does not resolve."},
        'floor_area_sqm': {'type': 'number', 'description': "Optional. Floor area of the premises in square metres. Without it, parking and charges are compared at 100m².", 'minimum': 0},
        'existing_use': {'type': 'string', 'description': "Optional. What the premises are used for now, or were last, e.g. 'shop'. It is taken off Council's contribution and often leaves nothing."},
        'location': {'type': 'string', 'description': "Optional. 'cbd' if the site is inside the Lismore CBD on Map 1 of DCP Chapter 7, or 'outside_cbd'. It changes the parking. Do not infer it from the zone."},
        'zone_code': {'type': 'string', 'description': "Optional. The LEP zone, only where the address is in more than one or the map service is down. Never guess it."},
    },
)
def what_could_open_here(arguments: dict):
    premises = find_premises(
        address=arguments.get("address") or "",
        lot_dp=arguments.get("lot_dp") or "",
        zone_code=arguments.get("zone_code") or "",
        floor_area_sqm=arguments.get("floor_area_sqm"),
        existing_use=arguments.get("existing_use") or "",
        in_cbd=cbd_location(arguments.get("location")),
    )
    answer = premises if isinstance(premises, dict) else what_could_open(premises)
    return [TextContent(type="text", text=json.dumps(answer, indent=2, ensure_ascii=False))]
