"""The kinds of business `openings.py` checks an address for. ROADMAP.md U4.

A list to run past the tables, not a claim about what sells in Lismore. Each `use` is a word the
rest of this package already places, so the zoning, the parking and the contribution are read the way
the other tools read them; `tests/test_openings.py` fails on one that is not. A business nobody here can
place without guessing (a laundromat, a tattoo studio, a bakery) is left off and named in `NOT_ON_THE_LIST`.

`only_in` keeps a farm business off a main street, where the table may allow it and nobody would open it.
`instead_of` drops the smaller thing where the bigger one is allowed.
`needs_room` is the ordinary case for the trade and not a rule.
`home` is run from the home of whoever lives there, so it is no use to somebody leasing a shop.
"""

_RURAL = ("RU1", "RU2", "RU3", "RU5", "R5", "C2", "C3")

BUSINESSES: tuple[dict, ...] = (
    {"name": "Cafe or restaurant", "use": "cafe"},
    {"name": "Takeaway food shop", "use": "takeaway"},
    {"name": "Small food maker with a shop or tastings", "use": "artisan food and drink industry"},
    {"name": "Small bar", "use": "small bar"},
    {"name": "Pub", "use": "pub"},
    {"name": "Brewery or distillery with tastings", "use": "brewery"},
    {"name": "Live music venue, theatre or cinema", "use": "entertainment facility"},
    {"name": "Function or wedding venue", "use": "function centre"},
    {"name": "Shop (clothes, gifts, books, groceries)", "use": "shop"},
    {"name": "Corner shop for the neighbourhood", "use": "neighbourhood shop", "instead_of": "shop"},
    {"name": "Bottle shop", "use": "bottle shop"},
    {"name": "Hairdresser or barber", "use": "hairdresser"},
    {"name": "Beauty or nail salon", "use": "beauty salon"},
    {"name": "Dry cleaner", "use": "dry cleaner"},
    {"name": "Office", "use": "office"},
    {"name": "Medical, dental or physio practice", "use": "medical centre"},
    {"name": "Gym or fitness studio", "use": "gym"},
    {"name": "Child care centre", "use": "centre-based child care facility"},
    {"name": "Vet", "use": "veterinary hospital"},
    {"name": "Gallery, museum or visitor centre", "use": "information and education facility"},
    {"name": "Showroom for bulky goods, like furniture", "use": "specialised retail premises", "needs_room": True},
    {"name": "Hardware and building supplies", "use": "hardware and building supplies", "needs_room": True},
    {"name": "Garden centre", "use": "garden centre", "needs_room": True},
    {"name": "Landscaping supplies", "use": "landscaping material supplies", "needs_room": True},
    {"name": "Car or equipment sales and hire", "use": "vehicle sales or hire premises", "needs_room": True},
    {"name": "Mechanic", "use": "vehicle repair station", "needs_room": True},
    {"name": "Smash repairs", "use": "vehicle body repair workshop", "needs_room": True},
    {"name": "Workshop or light industry", "use": "light industry"},
    {"name": "Warehouse", "use": "warehouse"},
    {"name": "Self storage", "use": "self-storage units"},
    {"name": "Transport depot", "use": "transport depot", "needs_room": True},
    {"name": "Motel", "use": "motel"},
    {"name": "Backpackers", "use": "backpackers' accommodation"},
    {"name": "Bed and breakfast", "use": "bed and breakfast accommodation", "home": True},
    {"name": "Business run from home", "use": "home business", "home": True},
    {"name": "Making things at home to sell", "use": "home industry", "home": True},
    {"name": "Working from home, with no staff or signs", "use": "home occupation", "home": True},
    {"name": "Roadside stall", "use": "roadside stall", "only_in": _RURAL},
    {"name": "Cellar door", "use": "cellar door premises", "only_in": _RURAL},
    {"name": "Farm stay", "use": "farm stay accommodation", "only_in": _RURAL},
    {"name": "Kennels, cattery or animal training", "use": "animal boarding or training establishment",
     "only_in": (*_RURAL, "E3", "E4")},
)

NOT_ON_THE_LIST = "bakery, laundromat, tattoo studio, dance studio, car wash"

# The size limits in LEP clause 5.4 that a business on the list has to fit inside. `figure` is in the
# clause's own words, which data/definitions.py quotes in full.
SIZE_LIMITS = {
    "neighbourhood shop": {"most_m2": 200, "says": "No more than 200m² of shop floor (LEP cl 5.4(7)).",
                           "definition": "neighbourhood_shop", "figure": "200 square metres"},
    "home business": {"most_m2": 50, "says": "No more than 50m² of the home (LEP cl 5.4(2)).",
                      "definition": "home_business", "figure": "50 square metres"},
    "home industry": {"most_m2": 60, "says": "No more than 60m² of the home (LEP cl 5.4(3)).",
                      "definition": "home_industry", "figure": "60 square metres"},
    "bed and breakfast accommodation": {"says": "No more than 5 guest bedrooms (LEP cl 5.4(1)).",
                                        "definition": "bed_and_breakfast_accommodation", "figure": "5 bedrooms"},
}

# LEP 2012 Schedule 1: uses permitted with consent on particular land whatever its zone says (cl 2.5).
# The items about a business. Items 1 and 2 are subdivisions and item 3 is repealed.
# `uses` are the clause's own words. `at` is None where only a map says which land it is.
ADDITIONAL_USES: tuple[dict, ...] = (
    {"item": 4, "at": ("354 Broadwater Road, Dungarubba",), "part": True,
     "uses": ("industry (limited to the manufacture of concrete fence posts)",)},
    {"item": 5, "at": ("34 Union Street, South Lismore", "36 Union Street, South Lismore"), "part": True,
     "uses": ("office premises", "information and education facilities (limited to art galleries)",
              "entertainment facilities", "food and drink premises", "markets")},
    {"item": 6, "at": ("464 Broadwater Road, Dungarubba",), "part": True,
     "uses": ("general industry (limited to the manufacture of concrete erosion mats)",)},
    {"item": 7, "at": ("163 Invercauld Road, Goonellabah",), "part": False, "uses": ("function centre",)},
    {"item": 8, "at": ("1112 Bruxner Highway, McKees Hill",), "part": True, "uses": ("transport depot",)},
    {"item": 9, "at": None, "suburb": "south lismore", "part": True,
     "uses": ("community facilities", "entertainment facilities", "information and education facilities",
              "retail premises")},
)

# DCP Chapter 7 Map 1 draws the CBD for parking. It is a picture, read by eye on 25 December 2026: one
# outline on the city side of the Wilsons River, between Ballina Road, Brewster, Dawson and Brunswick
# Streets. All of it is in the suburb of Lismore, so an address in any other suburb is outside it. An
# address in Lismore can be on either side, and is asked about.
CBD_PARKING_SUBURB = "lismore"
