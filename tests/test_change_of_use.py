"""Whether two words name the same use, and whether a proposal is a change of use.

One answer, in `landuse`, for every module that asks. Readiness ("this may not
need consent at all") and contributions (the s2.7 same-use branch) used to ask
it two different ways and could disagree about the same pair of words.
"""

import pytest

from lismore_da_mcp.contributions import estimate_contribution
from lismore_da_mcp.landuse import defined_use, is_change_of_use, same_defined_use
from lismore_da_mcp.readiness import Proposal, assess

SAME = [
    ("cafe", "restaurant"),               # both "restaurant or cafe" via DEFINITION_SYNONYMS
    ("café", "restaurant or cafe"),       # an accent is not a different use
    ("Restaurants or cafes", "restaurant or cafe"),  # the table's spelling and the Dictionary's
    ("Shops", "shop"),
    ("hairdresser", "business premises"),
    ("pub", "pub"),
    ("widget emporium", "Widget Emporium"),  # unidentified, but typed the same
]

DIFFERENT = [
    ("shop", "cafe"),                     # same Table E2 row, different defined terms
    ("office premises", "business premises"),
    ("shopp", "shop"),                    # a near-spelling is never a match
    ("resturant", "restaurant"),
    ("widget emporium", "gadget emporium"),
]


class TestSameDefinedUse:
    @pytest.mark.parametrize(("a", "b"), SAME)
    def test_same(self, a, b):
        assert same_defined_use(a, b)
        assert same_defined_use(b, a)

    @pytest.mark.parametrize(("a", "b"), DIFFERENT)
    def test_different(self, a, b):
        assert not same_defined_use(a, b)

    def test_an_everyday_word_reaches_its_defined_term(self):
        assert defined_use("cafe") == defined_use("Restaurants or cafes") == "restaurant or cafe"

    def test_an_unidentified_word_is_returned_as_typed(self):
        assert defined_use("Widget Emporium") == "widget emporium"

    def test_blank_words_are_never_the_same_use(self):
        assert not same_defined_use("", "")
        assert not same_defined_use("cafe", "  ")


class TestIsChangeOfUse:
    def test_a_different_existing_use(self):
        assert is_change_of_use("", "cafe", "shop")

    def test_the_same_defined_use_is_not_a_change_of_use(self):
        assert not is_change_of_use("change_of_use", "cafe", "restaurant")

    def test_described_as_a_change_of_use(self):
        assert is_change_of_use("change of use", "cafe", "")

    def test_a_process_word_for_the_development_type(self):
        assert is_change_of_use("fitout", "cafe", "")

    def test_a_new_building_with_no_existing_use(self):
        assert not is_change_of_use("commercial", "cafe", "")

    def test_the_proposal_uses_it(self):
        assert Proposal(proposed_use="cafe", existing_use="shop").is_change_of_use
        assert not Proposal(proposed_use="cafe", existing_use="restaurant").is_change_of_use


def _readiness_says_same(existing: str, proposed: str) -> bool:
    findings = assess(Proposal(proposed_use=proposed, existing_use=existing, zone_code="E2"))["findings"]
    return any("may not need development consent" in f["finding"] for f in findings)


def _contributions_says_same(existing: str, proposed: str) -> bool:
    result = estimate_contribution(proposed, {"gross_floor_area_m2": 80}, catchment="urban",
                                   existing_use=existing)
    allowance = result.get("existing_development_allowance") or {}
    return "same use" in allowance.get("why_not", "")


@pytest.mark.parametrize(("existing", "proposed"), [
    ("restaurant", "cafe"),
    ("shop", "cafe"),
    ("Shops", "shop"),
    ("pub", "pub"),
    ("office premises", "business premises"),
])
def test_readiness_and_contributions_agree(existing, proposed):
    assert _readiness_says_same(existing, proposed) == _contributions_says_same(existing, proposed) \
        == same_defined_use(existing, proposed)


class TestTheSameUseInExistingPremises:
    """Not a change of use, but still a tenancy with a use already in it."""

    P = Proposal(proposed_use="shop", existing_use="shop", zone_code="E2")

    def test_the_codes_sepp_question_is_still_asked(self):
        questions = " ".join(q["question"] for q in assess(self.P)["questions_for_council"])
        assert "Codes SEPP" in questions

    def test_contamination_is_not_raised_when_the_use_does_not_change(self):
        findings = " ".join(f["finding"] for f in assess(self.P)["findings"])
        assert "more sensitive" not in findings
        changed = Proposal(proposed_use="cafe", existing_use="shop", zone_code="E2")
        assert "more sensitive" in " ".join(f["finding"] for f in assess(changed)["findings"])
