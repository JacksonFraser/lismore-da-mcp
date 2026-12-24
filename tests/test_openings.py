"""What could open at an address. ROADMAP.md U4."""

import json
import re
from pathlib import Path

import pytest

from lismore_da_mcp import addresses, openings, site_history
from lismore_da_mcp.activities import does
from lismore_da_mcp.data.definitions import LAND_USE_DEFINITIONS
from lismore_da_mcp.data.openings import ADDITIONAL_USES, BUSINESSES, NOT_ON_THE_LIST, SIZE_LIMITS
from lismore_da_mcp.data.zones import ZONES
from lismore_da_mcp.landuse import classify_land_use
from lismore_da_mcp.openings import Premises, find_premises, what_could_open

LEP = Path(__file__).resolve().parent.parent / "documents" / "lep" / "lep-2012-nsw-full.txt"
CURRENT = [code for code, zone in ZONES.items() if "redirect_to" not in zone]
GROUPS = ("council_has_approved_here_before", "allowed_with_the_fewest_extra_steps", "allowed_with_more_to_sort_out")


@pytest.fixture(autouse=True)
def no_lots(monkeypatch):
    """By address alone, so an answer does not depend on what the map stub says about lots."""
    monkeypatch.setattr(site_history, "_lots_at", lambda address: [])


def at(address, zone, **more):
    if openings.outside_cbd_by_suburb(address):
        more.setdefault("in_cbd", False)
    return what_could_open(Premises(zone, address, address, site_history.look_up(address), **more))


def found(answer, business):
    """(group, entry) for a business that is allowed, or (None, None)."""
    return next(((g, b) for g in GROUPS for b in answer.get(g, []) if b["business"].startswith(business)), (None, None))


class TestTheList:
    @pytest.mark.parametrize("business", BUSINESSES, ids=lambda b: b["use"])
    @pytest.mark.parametrize("zone", ["R1", "E2", "E4"])
    def test_every_business_is_one_the_zoning_can_place(self, business, zone):
        reading = classify_land_use(business["use"], ZONES[zone], zone)
        assert reading["match_type"] in ("exact", "hierarchy", "catchall")

    @pytest.mark.parametrize("use", NOT_ON_THE_LIST.split(", "))
    def test_what_is_left_off_still_has_to_be(self, use):
        """Once the zoning can place one of these, it belongs on the list."""
        assert classify_land_use(use, ZONES["E2"], "E2")["match_type"] == "unrecognised"

    def test_the_size_limits_are_the_leps(self):
        for use, limit in SIZE_LIMITS.items():
            assert limit["figure"] in LAND_USE_DEFINITIONS[limit["definition"]]["additional_controls"]["control"], use
            assert any(b["use"] == use for b in BUSINESSES)

    def test_schedule_1_is_the_leps(self):
        text = LEP.read_text(encoding="utf-8").replace("\xa0", " ")
        schedule = text[text.rindex("Schedule 1 Additional permitted uses"):text.rindex("Schedule 2 Exempt development")]
        items = {int(n): body for n, body in re.findall(r"^(\d+) {3}(.*?)(?=^\d+ {3}|\Z)", schedule, re.S | re.M)}
        # Two subdivisions and a repealed one. Any other item has to be carried.
        assert set(items) == {1, 2, 3} | {e["item"] for e in ADDITIONAL_USES}
        for entry in ADDITIONAL_USES:
            body = items[entry["item"]]
            for use in entry["uses"]:
                assert use in body
            for address in entry["at"] or ():
                street_number, rest = address.split(" ", 1)
                assert re.search(rf"\b{street_number}\b", body) and rest in body
            assert entry["part"] == ("part of" in body or "Item 9" in body)


class TestAnAddress:
    def test_the_refusal_and_the_approval_at_keen_street(self):
        answer = at("133 Keen Street, Lismore", "E2")
        group, cafe = found(answer, "Cafe")
        assert group == "council_has_approved_here_before"
        assert "DA 2025/38" in cafe["approved_here_before"] and "Ask whether" in cafe["approved_here_before"]
        group, bar = found(answer, "Small bar")
        assert group == "allowed_with_more_to_sort_out"
        assert "refused one here: DA 2026/24" in bar["extra_steps"][0]
        assert "refused this here before: small bar" in answer["in_short"]

    def test_a_plain_shop_has_no_extra_steps_and_a_bar_does(self):
        answer = at("12 Keen Street, Lismore", "E2")
        assert found(answer, "Shop")[0] == "allowed_with_the_fewest_extra_steps"
        steps = " ".join(found(answer, "Small bar")[1]["extra_steps"])
        assert "liquor licence" in steps and "acoustic report" in steps and "Food registration" in steps

    def test_a_cafe_is_not_offered_in_an_industrial_zone(self):
        answer = at("5 Industry Drive, East Lismore", "E4")
        assert found(answer, "Cafe") == (None, None)
        assert "Cafe or restaurant" in answer["not_allowed_by_the_zoning_table"]["businesses"]
        assert "State policy" in answer["not_allowed_by_the_zoning_table"]["not_the_final_word"]
        assert found(answer, "Warehouse")[1]

    def test_the_corner_shop_is_only_offered_where_a_shop_is_not(self):
        assert found(at("1 Dawson Street, Lismore", "R1"), "Corner shop")[1]
        assert "Corner shop" not in json.dumps(at("12 Keen Street, Lismore", "E2"))

    def test_the_corner_shop_has_to_fit_its_limit(self):
        shop = found(at("1 Dawson Street, Lismore", "R1", floor_area_sqm=250), "Corner shop")[1]
        assert "too big" in shop["extra_steps"][0]

    def test_a_farm_business_is_not_offered_in_the_main_street(self):
        assert "Farm stay" not in json.dumps(at("12 Keen Street, Lismore", "E2"))
        assert found(at("5 Main Street, Clunes", "RU1"), "Farm stay")[1]

    def test_a_home_business_is_kept_apart(self):
        home = at("1 Dawson Street, Lismore", "R2")["only_if_somebody_lives_there"]
        assert "Business run from home" in [b["business"] for b in home["allowed"]]

    def test_a_consent_counts_where_the_zoning_does_not_name_the_use(self):
        """Council approved storage and a transport depot at 34 Union Street, and E4 names neither."""
        answer = at("34 Union Street, South Lismore", "E4")
        for business in ("Self storage", "Transport depot"):
            group, entry = found(answer, business)
            assert group == "council_has_approved_here_before"
            assert "does not name this" in entry["extra_steps"][0]
        assert "Self storage" not in answer["ask_council_first"]["businesses"]

    def test_a_consent_in_a_zone_that_no_longer_allows_it(self):
        entry = found(at("133 Keen Street, Lismore", "E4"), "Cafe")[1]
        assert "does not allow this now" in entry["extra_steps"][0]

    def test_the_same_street_name_in_another_town_is_another_street(self):
        """Bridge Street is in Nimbin and in North Lismore."""
        for use in ("cafe", "shop", "office", "gym", "medical centre"):
            for r in openings.approved_nearby(use, Premises("RU5", "1 Bridge Street, Nimbin")):
                assert "Nimbin" in r["address"]

    def test_nearby_leaves_out_this_address(self):
        premises = Premises("E2", "133 Keen Street, Lismore", history=site_history.look_up("133 Keen Street, Lismore"))
        assert "2025/38/1" not in [r["da"] for r in openings.approved_nearby("cafe", premises)]


class TestSchedule1:
    def test_union_street_is_allowed_what_the_schedule_names(self):
        bar = found(at("34 Union Street, South Lismore", "R1"), "Small bar")[1]
        assert "Schedule 1 item 5" in bar["extra_steps"][0] and "part of this land" in bar["extra_steps"][0]

    def test_it_is_only_for_the_land_it_names(self):
        assert found(at("38 Union Street, South Lismore", "R1"), "Small bar") == (None, None)

    def test_it_is_not_mentioned_where_the_zone_already_allows_it(self):
        cafe = found(at("34 Union Street, South Lismore", "R1"), "Cafe")[1]
        assert "Schedule 1" not in json.dumps(cafe)

    def test_a_licence_for_fence_posts_is_not_one_for_a_workshop(self):
        assert found(at("354 Broadwater Road, Dungarubba", "RU1"), "Workshop") == (None, None)

    def test_south_lismore_is_told_about_the_corridor(self):
        assert "ask_about_the_rail_corridor" in at("50 Casino Street, South Lismore", "E4")["site"]
        assert "ask_about_the_rail_corridor" not in at("12 Keen Street, Lismore", "E2")["site"]


class TestTheFigures:
    def test_both_parking_rates_where_the_cbd_is_not_settled(self):
        cafe = found(at("12 Keen Street, Lismore", "E2"), "Cafe")[1]
        assert cafe["car_spaces"] == "In the CBD parking area: 4. Outside it: at least 15."

    def test_another_suburb_is_outside_the_cbd(self):
        cafe = found(at("5 Oliver Avenue, Goonellabah", "E1"), "Cafe")[1]
        assert cafe["car_spaces"] == "at least 15"
        assert any("A lot of parking" in step for step in cafe["extra_steps"])

    def test_lismore_itself_is_never_assumed_either_way(self):
        assert not openings.outside_cbd_by_suburb("12 Keen Street, Lismore")
        assert not openings.outside_cbd_by_suburb("12 Keen Street")

    def test_a_motel_does_not_get_the_cbd_rate(self):
        """DCP Chapter 7 §7.7.3.1 keeps tourist accommodation on Schedule 1."""
        for name in ("Motel", "Backpackers"):
            assert "CBD" not in found(at("12 Keen Street, Lismore", "E2"), name)[1]["car_spaces"]

    def test_the_present_use_is_taken_off_the_contribution(self):
        before = found(at("12 Keen Street, Lismore", "E2"), "Cafe")[1]["contribution"]
        after = found(at("12 Keen Street, Lismore", "E2", existing_use="shop"), "Cafe")[1]["contribution"]
        assert before.startswith("$20,") and after.startswith("Nil")

    def test_the_figures_say_what_floor_they_are_for(self):
        assert "for 100m² of floor, so that" in " ".join(at("12 Keen Street, Lismore", "E2")["how_to_read_it"])
        assert "for 80m² of floor." in " ".join(at("12 Keen Street, Lismore", "E2", floor_area_sqm=80.0)["how_to_read_it"])


class TestTheWords:
    @pytest.mark.parametrize("zone", CURRENT)
    def test_every_zone_gets_an_answer_and_every_business_a_place(self, zone):
        answer = what_could_open(Premises(zone))
        placed = [b["business"] for g in GROUPS for b in answer.get(g, [])]
        placed += answer.get("ask_council_first", {}).get("businesses", [])
        placed += answer.get("not_allowed_by_the_zoning_table", {}).get("businesses", [])
        offered = [b["name"] for b in openings._offered(Premises(zone)) if not b.get("home")]
        assert sorted(placed) == sorted(offered)
        assert f"of the {len(offered)} kinds of business checked" in answer["in_short"]

    def test_it_never_forecasts_or_talks_about_trade(self):
        said = json.dumps([at("133 Keen Street, Lismore", "E2"), what_could_open(Premises("C1"))]).lower()
        for word in ("likely to be approved", "chance", "recommend", "profitable", "ideal", "perfect"):
            assert word not in said
        assert "whether a business would pay its way" in said

    def test_flood_is_never_ruled_out(self):
        assert at("12 Keen Street, Lismore", "E2")["site"]["flood"].startswith("Not known")


class TestFindingIt:
    def test_through_the_tool(self, call):
        answer = call("what_could_open_here", {"address": "12 Keen Street, Lismore"})
        assert answer["site"]["matched_address"] == "12 Keen Street Lismore 2480"
        assert answer["site"]["zone"] == "E2 Commercial Centre"
        assert answer["site"]["heritage"] == "not mapped here"

    def test_nothing_to_go_on(self, call):
        assert "error" in call("what_could_open_here", {})

    def test_an_address_that_is_not_found_is_refused(self, monkeypatch, call):
        monkeypatch.setattr(addresses, "_get_json", lambda url, params: {"addressResult": {"addresses": []}})
        assert "error" in call("what_could_open_here", {"address": "9999 Nowhere Street, Lismore"})

    def test_two_zones_are_not_chosen_between(self, monkeypatch):
        monkeypatch.setattr(addresses, "lookup_zone", lambda a: {
            "matched_address": a, "zones": [{"zone_code": "E1"}, {"zone_code": "R1"}], "split_zoning": True})
        assert "more than one zone: E1, R1" in find_premises("12 Keen Street, Lismore")["error"]
        assert find_premises("12 Keen Street, Lismore", zone_code="R1").zone_code == "R1"

    def test_another_council_is_refused_even_with_a_zone(self, monkeypatch):
        monkeypatch.setattr(addresses, "lookup_zone", lambda a: {"error": "not in the Lismore LGA", "lga": "Ballina"})
        assert "error" in find_premises("1 River Street, Ballina", zone_code="E2")

    def test_a_zone_can_stand_in_for_a_map_that_is_down(self, monkeypatch):
        monkeypatch.setattr(addresses, "lookup_zone", lambda a: {"error": "could not be reached"})
        monkeypatch.setattr(addresses, "lookup_constraints", lambda a: {"error": "could not be reached"})
        premises = find_premises("12 Keen Street, Lismore", zone_code="B3")
        assert premises.zone_code == "E2" and premises.heritage is None

    def test_a_zone_with_no_table(self, monkeypatch):
        monkeypatch.setattr(addresses, "lookup_zone", lambda a: {"matched_address": a, "zones": [{"zone_code": "DM"}]})
        monkeypatch.setattr(addresses, "lookup_constraints", lambda a: {})
        assert "no land use table" in find_premises("12 Keen Street, Lismore")["error"]


@pytest.mark.parametrize(("use", "named"), [
    ("motel", True), ("bed and breakfast accommodation", True), ("backpackers' accommodation", True),
    ("child care centre", True), ("private hospital", True), ("primary school", True),
    ("veterinary hospital", False), ("information and education facility", False), ("shop", False)])
def test_who_gets_the_stricter_flood_test(use, named):
    """LEP cl 5.22(5) lists hospitals, schools and tourist accommodation, and neither vets nor galleries."""
    assert does("sensitive_or_hazardous", use) is named
