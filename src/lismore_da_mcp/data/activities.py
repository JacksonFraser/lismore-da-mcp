"""The words that say what a business does, once.

An activity is not a land use. The LEP calls a pizza shop and a wine bar the same
thing (food and drink premises) and a barber and an accountant the same thing
(business premises), and the approvals, the noise question and the flood clause all
turn on the difference. So this list is on the applicant's own words, and
`activities.py` is the only reader. ROADMAP.md R2.

Whole words, singular or plural. A trailing `*` matches any ending, for the few
where the ending varies ("child*" is childcare and children's). Kept generous: a
wrongly listed approval costs a sentence of reading and a missing one costs weeks.
But not careless: matching inside words told every barber to get a liquor licence.
"""

# Said of a business that is not what the word inside it suggests, and removed
# before anything is matched.
NOT_WHAT_IT_SOUNDS_LIKE = (
    "nail bar", "brow bar", "lash bar", "beauty bar", "blow dry bar", "hair bar", "skin bar",
    "public bar area", "kitchen showroom", "kitchen shop", "food photography",
)

ACTIVITY_WORDS = {
    # Selling or handling food, which is what the Food Act turns on. "We only do
    # coffee" is a food business, and so is a shop that sells packaged food.
    "food": (
        "cafe", "coffee", "espresso", "tea house", "tea room", "tearoom", "restaurant",
        "restaurant or cafe", "bistro", "brasserie", "diner", "eatery", "canteen", "cafeteria",
        "kiosk", "food", "kitchen", "caterer", "catering", "take away", "takeaway", "take-away",
        "pizza", "pizzeria", "burger", "kebab", "sushi", "ramen", "noodle", "dumpling", "curry",
        "taco", "fish and chip", "fish & chip", "fish shop", "chicken shop", "hot dog",
        "sandwich", "bagel", "bakery", "bakehouse", "baker", "patisserie", "cake shop",
        "donut", "doughnut", "ice cream", "icecream", "ice creamery", "gelato", "gelateria",
        "dessert", "chocolatier", "juice", "smoothie", "bubble tea", "butcher", "deli",
        "delicatessen", "fishmonger", "seafood", "grocer", "grocery", "greengrocer",
        "supermarket", "convenience store", "corner store", "general store", "milk bar",
        "service station", "roastery", "pub", "hotel", "tavern", "bar", "brewery",
        "microbrewery", "brewpub", "distillery", "winery", "cellar door", "function centre",
        "reception centre", "wedding venue", "registered club", "nightclub", "night club",
    ),
    "alcohol": (
        "pub", "hotel", "tavern", "bar", "wine bar", "small bar", "cocktail", "brewery",
        "microbrewery", "brewpub", "distillery", "winery", "cellar door", "bottle shop",
        "bottle-o", "liquor", "club", "nightclub", "clubhouse",
    ),
    # Plausible but not implied. A restaurant may or may not serve alcohol, and
    # guessing either way is worse than asking.
    "alcohol_maybe": (
        "restaurant", "cafe", "bistro", "brasserie", "diner", "eatery", "pizzeria", "function", "function centre",
        "reception centre", "wedding venue", "live music", "entertainment facility",
    ),
    # Something other than domestic sewage, without handling food — the trades
    # `liquid_trade_waste` in data/approvals.py says it is triggered by.
    "trade_waste": (
        "hairdress*", "hair salon", "salon", "barber*", "beauty", "beautician", "nail bar",
        "nail*", "brow bar", "lash bar", "mechanic*", "motor repair", "vehicle repair", "car repair", "panel beat*",
        "smash repair", "car wash", "carwash", "laundry", "laundromat", "laundrette",
        "launderette", "dry clean*", "dental", "dentist", "veterinary", "vet", "vet clinic",
        "photographic", "tattoo*",
    ),
    # Judged on noise and patrons (data/readiness.py VENUE_CHECKS). "bar" alone is
    # left out: a sushi bar is not a venue.
    "venue": (
        "small bar", "wine bar", "cocktail bar", "pub", "tavern", "nightclub", "night club",
        "registered club", "function centre", "reception centre", "wedding venue",
        "entertainment facility", "live music", "music venue", "live entertainment",
    ),
    # The LEP cl 5.22(5) categories, in the words an applicant uses.
    "sensitive_or_hazardous": (
        "child*", "day care", "daycare", "preschool", "pre-school", "kindergarten", "school",
        "education*", "boarding house", "caravan park", "camping", "hostel", "senior",
        "aged care", "nursing", "hospital", "health services", "correctional", "detention",
        "eco-tourist", "group home", "respite", "emergency services", "evacuation",
        "hazardous", "offensive",
    ),
}
