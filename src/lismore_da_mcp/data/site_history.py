"""Business applications Council has dealt with, by address and by lot. ROADMAP.md U1.

`site_history.json` is a snapshot of Council's public DA Tracker, built by
`scripts/build_site_history.py` and never edited by hand. The server does not read the
tracker live. An answer from here is about what had been lodged on the day it was read,
so whatever shows it has to show that day too.

Public record only: DA number, dates, decision, address, description and lot, and for a
few what the Notice of Determination charged or required. Never a name.
"""

import json
from pathlib import Path

_SNAPSHOT = json.loads(Path(__file__).with_name("site_history.json").read_text(encoding="utf-8"))

READ_ON: str = _SNAPSHOT["read_on"]
SINCE: str = _SNAPSHOT["since"]

# As searched on the tracker, which matches part of a name: "Rous" found Rous Road.
STREETS: list[str] = _SNAPSHOT["streets"]

APPLICATIONS: dict[str, dict] = {a["da"]: a for a in _SNAPSHOT["applications"]}

# By the cadastre's id for the lot ("1//DP11350"). A lot that is not here is not known to
# be empty: a lot gets a new number when land is divided or joined.
LOTS: dict[str, list[str]] = _SNAPSHOT["lots"]
