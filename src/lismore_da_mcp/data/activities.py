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
    # Not a hospital and not a school, in the LEP's terms or anyone's.
    "veterinary hospital", "vet hospital", "animal hospital", "information and education",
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
        # "Tourist and visitor accommodation", (p) in the clause.
        "tourist and visitor accommodation", "tourist accommodation", "visitor accommodation", "motel",
        "bed and breakfast", "backpacker*", "farm stay", "serviced apartment", "holiday accommodation",
    ),
}

# Which businesses are the same kind, for asking whether a consent Council already gave
# covers the one proposed (earlier_consent.py). Narrow, unlike the lists above: a match
# leads somebody to ask whether they need a DA, so a wrong one is worse than none. The
# LEP's own terms are too wide for it. A tattoo studio and an accountant are both
# business premises, and a consent for one says little about the other.
SAME_KIND = {
    "cafe or restaurant": (
        "cafe", "coffee shop", "coffee house", "espresso bar", "restaurant", "refreshment room",
        "bistro", "brasserie", "diner", "eatery", "tea room", "tearoom", "pizzeria",
    ),
    "takeaway": ("takeaway", "take away", "take-away", "gelato", "ice cream", "frozen yoghurt"),
    # A pub's consent is not a small bar's: another licence, more patrons, later hours.
    "bar": ("small bar", "wine bar", "cocktail bar", "bar"),
    "pub": ("pub", "tavern"),
    "brewery or distillery": ("brewery", "microbrewery", "brewpub", "distillery"),
    "live entertainment or functions": (
        "function centre", "reception centre", "wedding venue", "entertainment facility",
        "live music", "music venue", "live entertainment", "nightclub", "night club",
    ),
    "bottle shop": ("bottle shop", "bottle-o"),
    "hairdresser or barber": ("hairdress*", "hair dress*", "hair salon", "barber*", "hair and beauty"),
    "beauty salon": ("beauty", "beautician", "nail*", "brow bar", "lash bar", "hair and beauty"),
    "tattoo studio": ("tattoo*",),
    "gym": ("gym", "gymnasium", "personal training", "fitness"),
    "medical or health practice": (
        "medical centre", "medical practice", "medical clinic", "doctor", "general practice",
        "dental", "dentist", "denture", "physio*", "health services facility", "health care practice",
        "health premises", "consulting room", "pathology",
    ),
    "office": ("office", "accountant"),
    "vehicle repair": ("vehicle repair", "car repair", "motor repair", "mechanic*", "motorcycle repair"),
    "vehicle sales": ("vehicle sales", "car sales", "car yard"),
    "child care": ("child care", "childcare", "child minding", "preschool", "pre-school"),
    "community facility": ("community facility", "community centre"),
    "place of worship": ("place of public worship", "place of worship", "church"),
    "funeral home": ("funeral home", "funeral"),
    "self storage": ("self storage", "self-storage", "storage premises"),
    "warehouse": ("warehouse", "distribution centre"),
    "transport depot": ("transport depot",),
}

# Kinds near enough to learn from where there are too few of the one proposed. Not the
# same business, so what is found this way is always said to be the other kind.
NEAR_KINDS = (
    ("cafe or restaurant", "takeaway"),
    ("hairdresser or barber", "beauty salon", "tattoo studio"),
    ("bar", "pub", "brewery or distillery", "live entertainment or functions", "bottle shop"),
    ("self storage", "warehouse", "transport depot"),
    ("vehicle repair", "vehicle sales"),
)

# Council writes a gym up by the LEP's term, which is wider: dance, martial arts and indoor
# sport are recreation facilities too. Good enough to learn from, not to rely on a consent.
ALSO_CALLED = {"gym": ("recreation facilit*", "recreational facilit*")}

# A shop is only a shop when it is nothing above: a barber shop and a coffee shop are not.
PLAIN_SHOP = ("shop", "retail premises", "retail premise", "retail shop", "retail store", "retail outlet")
NOT_A_PLAIN_SHOP = ("shop top housing", "shop top", "fish and chip shop", "chicken shop", "cake shop",
                    "pie shop", "butcher shop", "bakery", "pizza shop", "sandwich shop", "adult shop", "sex shop",
                    "specialised retail premises")
