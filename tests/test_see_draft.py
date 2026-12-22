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


# Said of every proposal until R9, in a document that goes to Council over the applicant's name.
NOBODY_CHECKED = ["located within the Lismore CBD", "consistent with the relevant provisions of Lismore DCP",
                  "Is consistent with Lismore Development Control Plan", "No draft EPIs affect",
                  "complies with the EP&A Regulation", "minimal environmental impact", "impacts are minimal",
                  "will be limited to", "in the public interest", "warrants the granting", "vitality of the",
                  "active street frontage", "consistent with the commercial"]


def _full(**changes):
    return " ".join(draft_see({"property_address": "[address]", "zone_code": "E2", "proposed_use": "cafe",
                               "development_type": "change_of_use", "floor_area_sqm": 80, **changes}).split())


@pytest.mark.parametrize("changes", [
    {}, {"zone_code": "RU1", "proposed_use": "rural supplies"}, {"existing_parking_spaces": 0, "num_employees": 3},
    {"proposed_use": "small bar with live music", "num_customers": 60}, {"development_type": "new_building"},
    {"is_flood_affected": True}, {"development_type": "alteration"},
])
def test_nothing_is_claimed_that_no_section_found(changes):
    text = _full(**changes)
    assert not [c for c in NOBODY_CHECKED if c in text]


def _section_6_dcp(text):
    return text[text.index("(a)(iii) Development Control Plans"):text.index("(a)(iiia)")]


def test_a_parking_shortfall_is_carried_through():
    text = _full(zone_code="E3", existing_parking_spaces=2, num_employees=3)
    assert "Parking Shortfall" in text
    assert "does not provide the parking Chapter 7 asks for" in _section_6_dcp(text)
    assert "Provides the car parking required" not in text


def test_enough_parking_is_said_and_nothing_wider():
    text = _full(zone_code="E3", proposed_use="shop", existing_parking_spaces=40, num_employees=3)
    assert "provides the parking Chapter 7 asks for" in _section_6_dcp(text)
    assert "[APPLICANT TO COMPLETE] List the other DCP chapters" in _section_6_dcp(text)
    assert "Provides the car parking required by DCP Chapter 7" in text


@pytest.mark.parametrize("changes", [{}, {"existing_parking_spaces": 6, "num_employees": 3},
                                     {"proposed_use": "something unheard of", "existing_parking_spaces": 50}])
def test_parking_that_is_not_settled_is_not_called_either_way(changes):
    text = _full(**changes)
    assert "[APPLICANT TO ADDRESS PARKING" in _section_6_dcp(text)
    assert "Provides the car parking required" not in text
    assert "provides the parking Chapter 7 asks for" not in text


def test_a_venue_is_told_to_answer_for_its_noise():
    assert "A venue is assessed on noise" in _full(proposed_use="small bar with live music")


def test_the_regulation_named_fits_the_work():
    assert "section 62)" in _full() and "section 64)" not in _full()
    assert "section 64)" in _full(development_type="alteration")
