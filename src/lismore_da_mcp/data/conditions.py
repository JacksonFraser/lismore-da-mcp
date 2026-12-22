"""The kinds of condition Council puts on a business, and what each will want of you.

ROADMAP.md U2. `scripts/build_site_history.py` sorts the numbered conditions of a Notice of
Determination under these and keeps which ones the notice had. Its wording is not kept.

`says` is looked for in one condition at a time, together with its heading. Both are first
put in lower case with every space taken out, because the PDFs break words in odd places
("accorda nce"). So a pattern here has no spaces. It is also kept to what Python and a
browser both read the same way, because the tracker can only be read from its own page.
One condition can be about several things.

`do` is what it means for somebody who has not lodged yet. It says what conditions like this
usually ask, never what one notice said.
"""

# About the building work, whatever else it mentions.
ONLY_WHILE_BUILDING = (
    r"hoursofwork|constructionnoise|constructionhours|noisegeneratingactivityrelatingtotheconstruction|"
    r"buildingnoise|hoursofconstruction|constructionworksmustnotunreasonably"
)

TOPICS: dict[str, dict[str, str]] = {
    "hours": {
        "name": "Hours of operation",
        "says": r"hoursof(?:the)?(?:operation|trading|business|opening)|(?:trading|operating|opening|business)hours|"
                r"operationalhours|operatingtimes|"
                r"(?:operate|trade|open)(?:tothepublic|forbusiness)?(?:only)?(?:between|from)[^.]{0,20}[0-9]",
        "do": "You can trade only in the hours approved. Ask for every hour you may want, late nights and Sundays "
              "included, because changing them later is another application.",
    },
    "noise": {
        "name": "Noise and amenity",
        "says": r"offensivenoise|noisecontrol|noisemanagement|noiselevel|noiseemission|acoustic|amplified|"
                r"backgroundnoise|noisefrom|interferen?c?e?(?:unreasonably)?withtheamenity|unreasonablyinterfere|"
                r"injur[a-z]+(?:to|of)theamenity",
        "do": "The business must not disturb its neighbours, music and air conditioning included. If there are homes "
              "near, say in the SEE how you will keep it quiet.",
    },
    "food": {
        "name": "Food premises",
        "says": r"as4674|foodpremises|foodact|foodstandards|foodsafety|foodbusiness|foodishandled|foodhandling",
        "do": "The kitchen has to meet AS 4674, and Council inspects it before you open. Give the standard to whoever "
              "designs the fitout before they start.",
    },
    "cooking": {
        "name": "Cooking limits and kitchen exhaust",
        "says": r"nodeep|deepfry|cookingrestriction|exceeding8kw|morethan8kw|foranycooking|nocooking|"
                r"mechanicalventilation|mechanicalexhaust|kitchenexhaust|exhausthood|exhaustsystem|as1668",
        "do": "Heavy cooking needs a proper exhaust. Without one, the consent can limit what you cook, so settle the "
              "menu and the equipment first.",
    },
    "trade_waste": {
        "name": "Trade waste",
        "says": r"tradewaste|greasetrap|greasearrest",
        "do": "You need Council's trade waste approval, and often a grease arrestor. Find out where one could go "
              "before you sign a lease.",
    },
    "health": {
        "name": "Health premises",
        "says": r"skinpenetration|publichealthact|publichealth\(|hairdress|beautytreatment|beautysalon",
        "do": "Hair, beauty and tattoo premises are fitted out to NSW Health's rules and registered with Council "
              "before they open.",
    },
    "waste": {
        "name": "Rubbish and bins",
        "says": r"wastestorage|storageofwaste|garbage|wastecollection|binstorage|wastecontainer|wastebin|"
                r"wastemanagementplan|refuse(?:storage|bin|collection|area|shall|must)|commercialwaste",
        "do": "Show on the plans where the bins go, and say who collects them.",
    },
    "flood_plan": {
        "name": "Flood evacuation plan",
        "says": r"evacuationplan|floodplan|floodsafeplan|floodemergency",
        "do": "Write a short plan for getting people and goods out in a flood. You can draft it while Council decides.",
    },
    "flood_building": {
        "name": "Building for floods",
        "says": r"floodcompatible|floodplanninglevel|standardfloodlevel|floodproof|impactsoffloodwater|"
                r"abovethe(?:adopted)?(?:1in100|flood)|electrical[^.]{0,80}flood|flood[^.]{0,80}electrical",
        "do": "Materials and power points below the flood level have to survive a flood. Ask Council for the level and "
              "price the fitout on it.",
    },
    "fire_safety": {
        "name": "Fire safety",
        "says": r"firesafety|essentialfire|fireextinguish|firesafetymeasures|smokealarm|exitsign|"
                r"clause9[34]|fireresist|egress",
        "do": "The fire safety measures are listed and certified before you open, and again every year. Ask a building "
              "certifier early what the building needs.",
    },
    "access": {
        "name": "Access for people with a disability",
        "says": r"disabilit|disabledaccess|disabledperson|disabledramp|disabledtoilet|as1428|accesstopremises",
        "do": "The entry, and often a toilet, has to work for somebody in a wheelchair. Check the step at the front "
              "door before you sign a lease.",
    },
    "parking": {
        "name": "Parking and vehicles",
        "says": r"carpark|parkingspace|linemark|parkingarea|vehiclemanoeuv|as2890|manoeuvring|parkingof",
        "do": "The parking shown on the plans has to be built, marked and kept free. Show only what will really fit.",
    },
    "deliveries": {
        "name": "Deliveries and loading",
        "says": r"loadingand|unloading|deliveryvehicle|deliveriesto|loadingbay|servicevehicle|loadingdock",
        "do": "Say where deliveries stop, in what size of vehicle, and when.",
    },
    "signs": {
        "name": "Signs",
        "says": r"signage|advertisingsign|advertisingstructure|advertisement|erectionofsign|businessidentification",
        "do": "Any sign that was not in the application may need its own approval. Put yours in the application.",
    },
    "section_7_11": {
        "name": "Section 7.11 contribution",
        "says": r"section7\.11|s7\.11|section94|s94|developmentcontribution",
        "do": "Council charges for the extra demand on roads and parks, and wants it paid before a set step. Say what "
              "the premises were last used for, because that comes off it.",
    },
    "section_64": {
        "name": "Water and sewer charges (Section 64)",
        "says": r"section64|headworks|equivalenttenement|section30[5-7]|watermanagementact|section10[5-7]|"
                r"certificateofcompliance[^.]{0,60}water|rouswater",
        "do": "Council wants its water and sewer charges settled, with a Certificate of Compliance to show for it. Ask "
              "what the site is already entitled to.",
    },
    "plumbing": {
        "name": "Plumbing and drainage approval",
        "says": r"plumbinganddrainage|section68|s68|backflow|sewerageworkshall|watersupplyandsewer|sanitaryplumbing",
        "do": "New sinks, toilets and drains need their own approval from Council, called Section 68, before the work.",
    },
    "construction_certificate": {
        "name": "Construction Certificate",
        "says": r"constructioncertificate",
        "do": "Building work cannot start until a certifier has issued this. It comes after the consent, so allow for "
              "it.",
    },
    "occupation_certificate": {
        "name": "Occupation Certificate",
        "says": r"occupationcertificate|interimoccupation|finaloccupation",
        "do": "You cannot open until a certifier has issued this, and most of the other conditions are due before it.",
    },
    "limit_on_people": {
        "name": "A limit on people",
        "says": r"maximum(?:number)?(?:of)?[^.]{0,30}(?:patrons|persons|people|clients|students|children|staff|seats|"
                r"practitioners|employees|customers|guests)|patronnumbers|numberofpatrons|"
                r"nomorethan[^.]{0,25}(?:patrons|persons|people|clients|students|children|staff|seats|practitioners|"
                r"employees|customers|guests)",
        "do": "The number of patrons, clients or staff you ask for becomes a limit. Ask for what you will need when "
              "you are busy.",
    },
    "management_plan": {
        "name": "A plan of management",
        "says": r"planofmanagement|managementplanfortheoperation|operationalmanagementplan|securityguard|cctv|"
                r"surveillance|securitypersonnel",
        "do": "How you will run the place becomes binding, so write only what you will do.",
    },
    "lighting": {
        "name": "Outside lighting",
        "says": r"as4282|obtrusive|externallighting|securitylighting|externallymounted|floodlight",
        "do": "Outside lights must not shine on neighbours or drivers.",
    },
    "footpath": {
        "name": "The footpath and road",
        "says": r"outdoordining|footpath|roadsact|roadreserve",
        "do": "Tables on the footpath, or any work on it, need a separate approval from Council.",
    },
    "time_limit": {
        "name": "A consent that ends",
        "says": r"consent(?:is|shallbe)?(?:limited|valid|granted)(?:to|for)(?:aperiod|[^.]{0,20}(?:year|month))|"
                r"limitedperiod|trialperiod|consentshall(?:expire|lapse|cease)|consentexpires|timelimited|"
                r"temporaryconsent|usesh?a?l?l?(?:is|to)?ceaseon",
        "do": "Some consents run for a set time. If yours could, ask how it would be renewed before you spend on the "
              "fitout.",
    },
}
