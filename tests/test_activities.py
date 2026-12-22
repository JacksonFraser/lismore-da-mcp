"""What a business does is decided in one place. ROADMAP.md R2.

A pizza shop was not a food business and a barber was a licensed one, because
five modules each matched their own words, mostly inside other words.
"""

import ast
from pathlib import Path

import pytest

from lismore_da_mcp.activities import does
from lismore_da_mcp.approvals import relevant
from lismore_da_mcp.data.activities import ACTIVITY_WORDS
from lismore_da_mcp.readiness import Proposal

SRC = Path(__file__).resolve().parent.parent / "src" / "lismore_da_mcp"

FOOD = ["cafe", "Café", "pizza shop", "burger joint", "kebab shop", "fish and chips", "tea house",
        "supermarket", "convenience store", "bakery", "bakeries", "sushi bar", "juice bar",
        "greengrocer", "ice creamery", "gelato shop", "delicatessen", "pub", "small bar",
        "restaurant or cafe", "food and drink premises", "coffee roastery", "take-away"]
NOT_FOOD = ["barber shop", "barber", "public hall", "nail bar", "brow bar", "hairdresser", "gym",
            "office", "republic bookshop", "accountant", "bargain store", "embarkation office",
            "yoga studio", "dwelling house", "warehouse", ""]


class TestTheAnswer:
    @pytest.mark.parametrize("use", FOOD)
    def test_food(self, use):
        assert does("food", use)

    @pytest.mark.parametrize("use", NOT_FOOD)
    def test_not_food(self, use):
        assert not does("food", use)

    @pytest.mark.parametrize("use", ["pub", "wine bar", "bottle shop", "nightclub", "brewery",
                                     "breweries", "Hotel"])
    def test_alcohol(self, use):
        assert does("alcohol", use)

    @pytest.mark.parametrize("use", ["barber shop", "public hall", "nail bar", "cafe", "bargain store",
                                     "republic bookshop"])
    def test_no_alcohol(self, use):
        assert not does("alcohol", use)

    @pytest.mark.parametrize("use", ["barber", "barbershop", "nail bar", "hairdressing salon", "vet",
                                     "dry cleaner", "laundromat", "tattoo studio", "car wash"])
    def test_trade_waste(self, use):
        assert does("trade_waste", use)

    @pytest.mark.parametrize("use,yes", [
        ("childcare centre", True), ("preschool", True), ("private hospital", True),
        ("boarding house", True), ("hospitality training", False), ("shop", False),
        ("functional fitness gym", False)])
    def test_sensitive(self, use, yes):
        assert does("sensitive_or_hazardous", use) is yes

    def test_a_gym_is_not_a_function_centre(self):
        assert not does("alcohol_maybe", "functional fitness gym")

    def test_an_unknown_activity_is_an_error_not_a_no(self):
        with pytest.raises(KeyError):
            does("fod", "cafe")

    def test_words_do_not_join_across_descriptions(self):
        assert not does("venue", "small", "bar")


class TestEveryToolGivesTheSameAnswer:
    @pytest.mark.parametrize("use", FOOD + [u for u in NOT_FOOD if u])
    def test_approvals_and_readiness_agree(self, use):
        listed = "food_business_notification" in relevant(use)[0]
        assert listed is Proposal(proposed_use=use).is_food

    def test_a_barber_needs_no_licence(self, call):
        text = str(call("get_other_approvals", {"proposed_use": "barber shop"})["approvals"])
        assert "Liquor licence" not in text
        assert "Food Safety Supervisor" not in text
        assert "Liquid Trade Waste" in text

    def test_a_pizza_shop_is_told_to_register(self, call):
        text = str(call("get_other_approvals", {"proposed_use": "pizza shop"})["approvals"])
        assert "Food business notification" in text
        assert "Liquid Trade Waste" in text


class TestThereIsOneList:
    def test_no_other_module_keeps_its_own(self):
        """A tuple or set called *_WORDS that lists what businesses do."""
        activities = {w.rstrip("*") for words in ACTIVITY_WORDS.values() for w in words}
        found = []
        for path in SRC.rglob("*.py"):
            if path.name == "activities.py":
                continue
            for node in ast.walk(ast.parse(path.read_text())):
                if not (isinstance(node, ast.Assign) and isinstance(node.value, ast.Tuple | ast.Set)):
                    continue
                words = {e.value for e in node.value.elts
                         if isinstance(e, ast.Constant) and isinstance(e.value, str)}
                if len(words & activities) >= 3:
                    found.append(f"{path.name}:{node.lineno}")
        assert found == []

    def test_no_word_is_shadowed_by_the_plural_rule(self):
        for words in ACTIVITY_WORDS.values():
            assert len(set(words)) == len(words)
            assert all(w == w.lower().strip() for w in words)


class TestTheDraftDoesNotSpeakForTheApplicant:
    def test_music_is_left_to_them(self, call):
        text = str(call("generate_see_draft", {
            "property_address": "12 Keen Street, Lismore NSW 2480", "zone_code": "E2",
            "proposed_use": "restaurant", "existing_use": "shop", "development_type": "change_of_use",
            "floor_area_sqm": 80}))
        assert "No amplified music" not in text
        assert "TO STATE WHETHER ANY MUSIC" in text
