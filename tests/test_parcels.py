"""Finding a site by lot and plan. ROADMAP.md T7.

A wrong lot number is still somebody's lot, so every unclear one is refused rather than
answered. The outlines are as NSW Spatial Services returned them on 22 December 2026.
"""

import os

import pytest

from lismore_da_mcp import addresses, parcels
from lismore_da_mcp.parcels import parse_lot_dp

KEEN_STREET = [[153.27827807519057, -28.809074088733695], [153.27824227283489, -28.809125756992536],
               [153.27782200613527, -28.808907798293284], [153.27785756594582, -28.808856012840327],
               [153.27827807519057, -28.809074088733695]]
STRATA = [[153.27835158882183, -28.808967991273835], [153.27827807519057, -28.809074088733695],
          [153.27785756594582, -28.808856012840327], [153.27792962767498, -28.808751044695075],
          [153.27835158882183, -28.808967991273835]]


def lot(lotid, ring=KEEN_STREET):
    _, section, plan = lotid.split("/")
    return {"attributes": {"lotidstring": lotid, "sectionnumber": section or None, "planlabel": plan},
            "geometry": {"rings": [ring]}}


@pytest.fixture
def maps(monkeypatch):
    """The cadastre and the zoning map, answering what a test sets. Records what was asked."""
    state = {"lots": [lot("1//DP11350")], "lga": "LISMORE", "asked": []}

    def answer(url, params):
        state["asked"].append((url, params))
        if url == parcels.CADASTRE_LOT_URL:
            if isinstance(state["lots"], Exception):
                raise state["lots"]
            return {"features": state["lots"]}
        if url == addresses.ZONING_LAYER_URL:
            return {"features": [{"attributes": {
                "LGA_NAME": state["lga"], "SYM_CODE": "E2", "LAY_CLASS": "Commercial Centre",
                "EPI_NAME": "Lismore Local Environmental Plan 2012"}}] if state["lga"] else []}
        if params.get("returnCountOnly"):
            return {"count": 1}
        return {"features": []}

    monkeypatch.setattr(addresses, "_get_json", answer)
    return state


class TestReadingWhatIsTyped:
    @pytest.mark.parametrize("text", [
        "Lot 1 DP 11350", "lot 1 dp11350", "1/11350", "1//DP11350", "1/DP11350", "DP 11350 Lot 1",
        "Lot 1 in Deposited Plan 11350", "Lot: 1, DP: 11350", "Lot 01 DP 0011350"])
    def test_one_lot(self, text):
        assert [p.label for p in parse_lot_dp(text)] == ["Lot 1 DP 11350"]

    @pytest.mark.parametrize("text", [
        "Lot 5 Section 3 DP 758615", "Lot 5 Sec 3 in DP 758615", "5/3/DP758615", "5/3/758615"])
    def test_a_section(self, text):
        assert [p.label for p in parse_lot_dp(text)] == ["Lot 5 Section 3 DP 758615"]

    @pytest.mark.parametrize("text,lots", [
        ("Lots 1 and 2 DP 11350", "12"), ("Lots 1, 2 & 3 DP 11350", "123"), ("Lots 1-3 DP 11350", "123")])
    def test_several_lots(self, text, lots):
        assert [p.lot for p in parse_lot_dp(text)] == list(lots)

    @pytest.mark.parametrize("text", [
        "", "DP 11350", "12 Keen Street, Lismore", "Lot 1", "Lot 1 DP 11350 and Lot 2 DP 5", "Part Lot 3 DP 5",
        "PT 1 DP 5", "Lot 1' OR 1=1 DP 5", "Lots 1-400 DP 5", "Lot 1 DP 11350, 12 Keen Street"])
    def test_anything_unclear_is_not_guessed(self, text):
        assert parse_lot_dp(text) == []


class TestFindingIt:
    def test_the_zone(self, call, maps):
        result = call("lookup_zone_by_address", {"lot_dp": "Lot 1 DP 11350"})
        assert result["zone_code"] == "E2"
        assert result["matched_address"] == "Lot 1 DP 11350"
        assert "a point inside the lot" in result["caveat"]
        assert "address service" not in str(result)

    def test_the_point_asked_about_is_in_the_lot(self, call, maps):
        call("lookup_zone_by_address", {"lot_dp": "Lot 1 DP 11350"})
        x, y = map(float, maps["asked"][-1][1]["geometry"].split(","))
        cuts = parcels._crossings(KEEN_STREET, y)
        assert cuts[0] < x < cuts[1]

    def test_the_constraints(self, call, maps):
        result = call("lookup_site_constraints", {"lot_dp": "1/11350"})
        assert result["constraints"]["heritage"]["answer"] == "not_within_a_mapped_area"
        assert result["matched_address"] == "Lot 1 DP 11350"

    @pytest.mark.parametrize("tool", ["lookup_zone_by_address", "lookup_site_constraints"])
    def test_a_lot_typed_as_the_address_is_read_as_one(self, call, maps, tool):
        assert call(tool, {"address": "Lot 1 DP 11350"})["matched_address"] == "Lot 1 DP 11350"

    @pytest.mark.parametrize("tool", ["lookup_zone_by_address", "lookup_site_constraints"])
    def test_the_lot_wins_over_the_address(self, call, maps, tool):
        call(tool, {"address": "999 Nowhere Road, Lismore", "lot_dp": "Lot 1 DP 11350"})
        assert addresses.GEOCODER_URL not in [url for url, _ in maps["asked"]]

    def test_only_indexed_numbers_reach_the_query(self, call, maps):
        call("lookup_zone_by_address", {"lot_dp": "Lot 1 DP 11350"})
        assert maps["asked"][0][1]["where"] == "plannumber=11350 AND lotnumber='1'"

    def test_a_unit_is_answered_for_its_building_and_says_so(self, call, maps):
        maps["lots"] = [lot("//SP19414", STRATA)]
        result = call("lookup_zone_by_address", {"lot_dp": "Lot 4 SP 19414"})
        assert result["zone_code"] == "E2"
        assert "not the unit" in result["confirm_this_is_the_right_property"]

    def test_the_other_lots_are_named_not_dropped(self, call, maps):
        result = call("lookup_zone_by_address", {"lot_dp": "Lots 1 and 2 DP 11350"})
        assert "Only Lot 1 DP 11350 was read. Ask again for Lot 2 DP 11350" in \
            result["confirm_this_is_the_right_property"]


class TestRefusing:
    def test_a_lot_in_another_council(self, call, maps):
        maps["lga"] = "BYRON"
        for tool in ("lookup_zone_by_address", "lookup_site_constraints"):
            result = call(tool, {"lot_dp": "Lot 1 DP 11350"})
            assert "error" in result and "Byron" in str(result).title()
            assert "constraints" not in result and "zone_code" not in result

    def test_a_lot_whose_council_is_unknown_gets_no_constraints(self, call, maps):
        maps["lga"] = None
        assert "constraints" not in call("lookup_site_constraints", {"lot_dp": "Lot 1 DP 11350"})

    def test_a_missing_section_is_asked_for(self, call, maps):
        """Lot 5 of the Lismore town plan is seven different properties."""
        maps["lots"] = [lot("5/46/DP758615"), lot("5/3/DP758615")]
        result = call("lookup_zone_by_address", {"lot_dp": "Lot 5 DP 758615"})
        assert "needs its section" in result["error"]
        assert "sections 3, 46" in result["note"]

    def test_the_right_section_is_used(self, call, maps):
        maps["lots"] = [lot("5/46/DP758615"), lot("5/3/DP758615")]
        assert call("lookup_zone_by_address", {"lot_dp": "Lot 5 Section 3 DP 758615"})["zone_code"] == "E2"

    def test_a_strata_plan_with_the_same_number_is_not_it(self, call, maps):
        maps["lots"] = [lot("//SP11350", STRATA)]
        assert "No current NSW lot" in call("lookup_zone_by_address", {"lot_dp": "Lot 1 DP 11350"})["error"]

    def test_an_unreadable_one_says_how_to_write_it(self, call, maps):
        result = call("lookup_zone_by_address", {"lot_dp": "that corner block"})
        assert "Lot 1 DP 11350" in result["note"] and "rates notice" in result["note"]
        assert maps["asked"] == []

    def test_an_outage_is_an_answer(self, call, maps):
        maps["lots"] = addresses.LookupUnavailable("TimeoutError")
        assert "could not be reached" in call("lookup_zone_by_address", {"lot_dp": "Lot 1 DP 11350"})["error"]

    def test_the_switch_turns_it_off_too(self, call, maps, monkeypatch):
        monkeypatch.setenv("LISMORE_ADDRESS_LOOKUP", "off")
        assert "switched off" in call("lookup_zone_by_address", {"lot_dp": "Lot 1 DP 11350"})["error"]
        assert maps["asked"] == []

    @pytest.mark.parametrize("arguments", [{}, {"address": " "}, {"lot_dp": ""}])
    def test_neither_given(self, call, arguments):
        for tool in ("lookup_zone_by_address", "lookup_site_constraints"):
            assert "Missing" in call(tool, arguments)["error"]


class TestWhereAnAddressFails:
    def test_a_rejected_address_offers_the_lot(self, call):
        """The canned geocoder answers 12 Keen Street whatever it is asked."""
        result = call("lookup_zone_by_address", {"address": "133 Keen Street, Lismore"})
        assert "closest_match_rejected" in result
        assert "send lot_dp instead" in result["or_use_the_lot_number"]

    def test_the_brief_offers_it_too(self, call):
        text = call("prepare_prelodgement_brief", {
            "proposed_use": "cafe", "property_address": "133 Keen Street, Lismore"})
        assert "send lot_dp instead" in " ".join(text.split())

    def test_the_brief_works_from_a_lot_alone(self, call, maps):
        text = call("prepare_prelodgement_brief", {"proposed_use": "cafe", "lot_dp": "Lot 1 DP 11350"})
        assert "Address:        Lot 1 DP 11350" in text
        assert "Zone:           E2" in text
        assert "Heritage  no" in text


class TestAPointInside:
    @pytest.mark.parametrize("ring", [
        KEEN_STREET,
        [[0, 0], [10, 0], [10, 1], [1, 1], [1, 10], [0, 10], [0, 0]],
        [[0, 0], [2, 0], [2, 8], [8, 8], [8, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
    ], ids=["a town lot", "L-shaped", "U-shaped"])
    def test_it_is_inside(self, ring):
        x, y = parcels._inside(ring)
        assert sum(x > cut for cut in parcels._crossings(ring, y)) % 2 == 1


@pytest.mark.skipif(not os.environ.get("LISMORE_LIVE_TESTS"), reason="live NSW services")
class TestLive:
    def test_the_cadastre_still_answers(self, monkeypatch):
        monkeypatch.undo()
        assert parcels.lookup_zone("Lot 1 DP 11350")["zone_code"] == "E2"
        assert parcels.lookup_zone("SP 19414")["zone_code"] == "E2"
