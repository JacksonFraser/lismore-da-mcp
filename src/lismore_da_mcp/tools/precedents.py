"""What Council has done with applications for the same kind of business."""

import json

from mcp.types import TextContent

from lismore_da_mcp.precedents import find
from lismore_da_mcp.registry import tool


@tool(
    name='find_precedents',
    description=(
        "What Lismore Council did with other applications for the same kind of business: how many it approved "
        "and refused since 2011, how long they took, the conditions it usually set with how many notices had "
        "each, the hours others were given, why any were refused, and the latest ones by DA number and address. "
        "Use it when somebody asks whether anyone has done this before, what Council will want, what hours they "
        "might get, or how long one like theirs took. Lists what was refused or withdrawn first. It is a list of real decisions to read, never a chance of approval. site_history does "
        "the same for one address. From a dated copy of Council's public DA Tracker, so say the date it gives."
    ),
    properties={
        'proposed_use': {'type': 'string', 'description': "The kind of business, in plain words: 'cafe', 'barber', 'gym', 'small bar', 'medical practice'. Name both for one that is two things: 'cafe and small bar'."},
        'street': {'type': 'string', 'description': "Optional. A street name, e.g. 'Keen'. Approvals there are shown first."},
    },
    required=['proposed_use'],
)
def find_precedents(arguments: dict):
    answer = find(arguments["proposed_use"], arguments.get("street") or "")
    return [TextContent(type="text", text=json.dumps(answer, indent=2, ensure_ascii=False))]
