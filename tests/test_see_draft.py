"""The SEE draft says one thing about permission from start to end. ROADMAP.md R8."""

import pytest

from lismore_da_mcp.see.draft import draft_see


def _draft(use, zone):
    return " ".join(draft_see({
        "property_address": "[address]", "zone_code": zone, "proposed_use": use,
        "development_type": "change_of_use", "floor_area_sqm": 80}).split())


CLAIMS = ["The use is permissible with consent", "Is permissible in the", "zone that permits"]


@pytest.mark.parametrize("use,zone", [
    ("warehouse", "R1"),          # prohibited
    ("something unheard of", "R1"),  # not placed
    ("cafe", "ZZ"),               # no such zone
])
def test_permission_is_not_claimed_where_it_was_not_found(use, zone):
    text = _draft(use, zone)
    assert not [c for c in CLAIMS if c in text]
    assert "[APPLICANT TO ADDRESS PERMISSIBILITY" in text
    assert "[PERMISSIBILITY NOT ESTABLISHED" in text


def test_a_permitted_use_still_says_so():
    text = _draft("cafe", "E2")
    assert "The use is permissible with consent in the E2 zone." in text
    assert "Is permissible in the E2 - Commercial Centre zone" in text
    assert "PERMISSIBILITY" not in text
