"""What Lismore City Council has been seen to do, where no document says it will.

ROADMAP.md T4. Everything else in `data/` is transcribed from a document, and a
document cannot show standing practice: DCP Chapter 8 asks for a flood evacuation
plan of new motels and a few other cases only, and Council put one on nine of the
fifteen business consents read in Phase T.

An entry here is an observation, never a rule:

* `seen_in` lists the Notices of Determination it was read off, by DA number —
  public, and enough to fetch each again. Never an applicant's name.
* `out_of` is how many comparable notices were read, so the count can be shown
  with its base. `tests/test_observed.py` holds both to
  `tests/fixtures/tracker_cases.json`.
* Nothing that decides a number, or whether a use is allowed, reads this file.
  It tells an applicant what to have ready.

They are conditions on consents that were granted, so none of this says anything
about whether an application will be approved.
"""

SOURCE = (
    "Notices of Determination on Council's public DA Tracker, business DAs lodged since "
    "1 July 2024, read 27 September 2026"
)

OBSERVED_CONDITIONS = {
    "flood_evacuation_plan": {
        "condition": "Flood Evacuation Plan",
        "seen_in": [
            "DA 2024/153", "DA 2024/198", "DA 2024/291", "DA 2025/38", "DA 2025/157",
            "DA 2025/178", "DA 2025/182", "DA 2025/192", "DA 2026/15",
        ],
        "out_of": 15,
        "kinds_of_business": (
            "cafés and other food premises, a pub, a barber, a beauty salon, a medical centre, "
            "a gym, a creative industry and a storage yard"
        ),
        "what_it_covers": [
            "the height on the Wilsons River gauge at which you start evacuating",
            "the evacuation procedure, step by step, and who does what",
            "where hazardous materials are kept — above the Flood Planning Level",
            "the routes out of Lismore",
        ],
        "when_it_was_due": (
            "Within three months of the consent, or before the Occupation Certificate, "
            "depending on the notice."
        ),
        "what_the_documents_say": (
            "DCP Chapter 8 requires one only of new motels and other temporary accommodation in "
            "the High Flood Risk Area, and of some development beside the airport. For any other "
            "business it is Council's practice, which no document here states."
        ),
        "do_this": (
            "Draft it while the application is being assessed. It is short, it is about how you "
            "run the premises rather than how it is built, and it can hold up opening if it is "
            "left until the consent arrives."
        ),
    },
}
