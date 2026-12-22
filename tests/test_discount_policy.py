"""Council Policy 11.3.3 may waive both contributions, and its area is never inferred.

ROADMAP.md T11. The policy is worth more to a CBD change of use than any rate in
the contributions plan, and it is not in the plan.
"""

import re
from pathlib import Path

import pytest

from lismore_da_mcp.contributions import discount_policy
from lismore_da_mcp.data.contributions import CONTRIBUTION_DISCOUNT_POLICY as POLICY
from lismore_da_mcp.fees import estimate_total_cost

ROOT = Path(__file__).resolve().parent.parent
CAFE = {"development_cost": 50_000, "development_type": "cafe", "gross_floor_area_m2": 80,
        "catchment": "urban", "existing_use": "office"}


def _flat(text):
    return re.sub(r"\s+", " ", text)


class TestThePolicyIsQuoted:
    @pytest.mark.parametrize("words", [
        POLICY["exempts"], *POLICY["conditions"], POLICY["does_not_cover"],
        POLICY["pending_applications"]])
    def test_words_are_in_the_document(self, words):
        assert _flat(words) in _flat((ROOT / POLICY["source"]).read_text())

    def test_the_limit_is_the_one_quoted(self):
        assert f"more than {POLICY['gfa_increase_limit']:.0%}" in POLICY["conditions"][0]


class TestTheAreaIsAskedNotAssumed:
    def test_unknown_area_keeps_the_contribution_and_shows_both_budgets(self, call):
        result = call("calculate_da_fees", CAFE)
        policy = result["contribution_discount_policy"]
        net = result["parts"]["section_7_11_contributions"]["net_contribution"]["urban"]
        assert policy["applies"] is None
        assert net > 0
        assert result["budget_at_least"] - policy["budget_at_least_if_it_applies"] == (
            pytest.approx(net, abs=0.01))

    def test_inside_the_area_it_is_counted_as_nil_and_still_shown(self, call):
        without = call("calculate_da_fees", CAFE)
        result = call("calculate_da_fees", {**CAFE, "in_discount_policy_area": True})
        part = result["parts"]["section_7_11_contributions"]
        assert result["contribution_discount_policy"]["applies"] is True
        assert part["counted_as"] == 0
        assert part["net_contribution"]["urban"] > 0
        assert result["budget_at_least"] == (
            without["contribution_discount_policy"]["budget_at_least_if_it_applies"])

    def test_outside_the_area_the_policy_is_not_mentioned(self, call):
        result = call("calculate_da_fees", {**CAFE, "in_discount_policy_area": False})
        assert "contribution_discount_policy" not in result

    def test_a_use_with_no_row_is_nil_inside_the_area(self):
        result = estimate_total_cost(50_000, "gym", {"gross_floor_area_m2": 200}, "urban", "shop",
                                     in_discount_area=True)
        assert "section_7_11_contributions" in result["what_that_covers"]

    def test_the_area_is_boolean(self, call):
        assert "error" in call("calculate_da_fees", {**CAFE, "in_discount_policy_area": "CBD"})


class TestTheConditionsTravel:
    def test_a_yes_carries_the_water_and_sewer_condition(self):
        result = discount_policy("cafe", "office", in_area=True)
        assert result["applies"] is True
        assert "water or sewer infrastructure" in result["what_that_means"]
        assert "Rous" in result["does_not_cover"]

    @pytest.mark.parametrize("new,applies", [(88, True), (89, False)])
    def test_ten_per_cent_is_the_limit(self, new, applies):
        result = discount_policy("cafe", "office", {"gross_floor_area_m2": new},
                                 {"gross_floor_area_m2": 80}, in_area=True)
        assert result["applies"] is applies

    def test_too_much_new_floor_is_charged(self, call):
        result = call("calculate_da_fees", {
            **CAFE, "gross_floor_area_m2": 200, "existing_gross_floor_area_m2": 80,
            "in_discount_policy_area": True})
        assert result["contribution_discount_policy"]["applies"] is False
        assert result["budget_at_least"] > 10_000

    def test_being_in_the_area_is_not_being_a_change_of_use(self):
        result = discount_policy("cafe", in_area=True)
        assert result["applies"] is None
        assert "change of use" in result["not_established"][0]

    @pytest.mark.parametrize("term,existing", [("cafe", "cafe"), ("dual occupancy", "shop")])
    def test_where_it_has_nothing_to_say(self, term, existing):
        assert discount_policy(term, existing, in_area=True) is None

    @pytest.mark.parametrize("term", ["fence", "carport", "deck", "house"])
    def test_ordinary_works_are_not_told_about_it(self, term):
        assert discount_policy(term) is None

    def test_rous_is_not_waived(self):
        result = estimate_total_cost(50_000, "cafe", {"gross_floor_area_m2": 80}, "urban",
                                     "office", in_discount_area=True)
        assert "Rous" in result["parts"]["section_64_water_and_wastewater"]["under_policy_11_3_3"]


class TestTheDutyPlannerIsAsked:
    @pytest.mark.parametrize("change,asked", [(True, True), (False, False)])
    def test_only_for_a_change_of_use(self, call, change, asked):
        result = call("prepare_prelodgement_brief", {
            "proposed_use": "cafe", "zone_code": "E2",
            **({"existing_use": "office"} if change else {})})
        assert ("Policy 11.3.3" in str(result)) is asked
