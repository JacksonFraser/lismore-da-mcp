"""What Council has decided at a site. ROADMAP.md U1.

The snapshot is committed to a public repository, so half of this is about what is in it.
"""

import re
import sys
from datetime import date
from pathlib import Path

import pytest

from lismore_da_mcp import addresses, parcels, site_history
from lismore_da_mcp.data.conditions import TOPICS
from lismore_da_mcp.data.notices import HOURS, PEOPLE, WHY_REFUSED
from lismore_da_mcp.data.site_history import APPLICATIONS, LOTS, READ_ON
from lismore_da_mcp.site_history import history, place

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_site_history as build  # noqa: E402


@pytest.fixture
def maps(monkeypatch):
    """Put the address on these lots, or on none where the state cannot place it."""
    def on(*lots):
        monkeypatch.setattr(site_history, "_lots_at", lambda address: list(lots))
    on()
    return on


def numbers(answer):
    return [a["da"] for a in answer.get("applications", [])]


class TestTheCaseItWasBuiltFor:
    """A bar refused where a café had been approved, with its hours limited."""

    @pytest.mark.parametrize("asked", [
        {"address": "133 Keen Street, Lismore"},      # how Council files it
        {"address": "135 Keen Street, Lismore"},      # the only number the state knows
        {"lot_dp": "Lot 1 DP 11350"},
        {"lot_dp": "Lot 2 DP 11350"},                 # the bar is not filed under this one
        {"address": "1/11350"},                       # a lot typed as the address
    ])
    def test_however_it_is_asked(self, maps, asked):
        answer = history(**asked)
        assert {"DA 2026/24", "DA 2025/38"} <= set(numbers(answer))
        assert answer["read_first"][0].startswith("Council refused DA 2026/24 here.")

    def test_it_gives_the_hours_and_the_charges(self, maps):
        cafe = next(a for a in history("133 Keen Street, Lismore")["applications"] if a["da"] == "DA 2025/38")
        notice = cafe["the_notice_of_determination"]
        assert notice["section_7_11_charged"] == notice["section_64_charged"] == "nil"
        assert notice["hours"] == "9am to 5pm on weekdays and 9:30am to 2:30pm on Saturday"
        assert {"Food premises", "Trade waste", "Flood evacuation plan"} <= set(notice["conditions"])

    def test_the_brief_says_it_too(self, maps, call):
        text = call("prepare_prelodgement_brief", {
            "proposed_use": "small bar", "property_address": "133 Keen Street, Lismore", "zone_code": "E2"})
        decided = text.split("Decided here before")[1]
        assert decided.index("DA 2026/24, refused 18 June 2026") < decided.index("DA 2025/38, approved")

    def test_the_brief_says_nothing_where_nothing_was_found(self, maps, call):
        assert "Decided here before" not in call("prepare_prelodgement_brief", {"proposed_use": "cafe"})


class TestMatching:
    @pytest.mark.parametrize("typed", [
        "Shop 3, 98 Woodlark Street, Lismore", "98 woodlark st lismore nsw 2480", "3/98 Woodlark Street Lismore",
        "98 Woodlark Street"])
    def test_how_an_address_is_typed(self, maps, typed):
        assert "DA 2023/131" in numbers(history(typed))

    def test_a_letter_is_a_different_property(self):
        assert not place("54A Ballina Road, Lismore").covers(place("54 Ballina Road, Lismore"))

    def test_a_run_of_numbers_covers_each(self):
        assert place("48-52 Ballina Road, Lismore").covers(place("50 Ballina Road, Lismore"))
        assert not place("48-52 Ballina Road, Lismore").covers(place("54 Ballina Road, Lismore"))

    def test_a_street_of_the_same_name_in_a_village_is_not_the_one_in_town(self):
        assert not place("10 Union Street, South Lismore").covers(place("10 Union Street, Nimbin"))
        assert place("10 Union Street, South Lismore").covers(place("10 Union Street, Lismore"))

    def test_the_lots_under_the_address_find_what_the_number_does_not(self, maps):
        assert numbers(history("9 Keen Street, Lismore")) == []
        maps("1//DP11350")
        found = {a["da"]: a["found_by"] for a in history("9 Keen Street, Lismore")["applications"]}
        assert found["DA 2026/24"] == "lot"

    def test_a_festival_does_not_make_the_town_one_site(self, maps):
        """It was on eight lots, and brought in every business on them."""
        everything = history("51 Cullen Street, Nimbin")["applications"]
        assert all("51 Cullen" in a["address"] or a.get("found_by") == "lot" for a in everything)

    def test_an_outage_leaves_the_address(self, monkeypatch):
        def down(url, params):
            raise addresses.LookupUnavailable("down")
        monkeypatch.setattr(addresses, "_get_json", down)
        assert "DA 2025/38" in numbers(history("133 Keen Street, Lismore"))

    def test_the_maps_are_asked_what_lot_it_is(self, monkeypatch):
        asked = []
        monkeypatch.setattr(addresses, "resolve_address",
                            lambda a: {"match": {}, "longitude": 153.278, "latitude": -28.809})
        monkeypatch.setattr(parcels, "_features", lambda **p: asked.append(p) or [
            {"attributes": {"lotidstring": "1//DP11350"}}])
        answer = history("135 Keen Street, Lismore")
        assert answer["site"]["lots"] == ["Lot 1 DP 11350"]
        assert asked[0]["geometry"] == "153.278,-28.809"


class TestNothingFound:
    def test_a_street_that_was_read(self, maps):
        answer = history("12 Woodlark Street, Lismore")
        assert answer["found"] == 0
        assert "No business application" in answer["in_short"]

    def test_a_street_that_was_not(self, maps):
        answer = history("12 Wyrallah Road, East Lismore")
        assert answer["found"] is None
        assert "nothing is known either way" in answer["in_short"]

    def test_a_lot_with_nothing_under_it_is_not_an_empty_site(self, maps):
        """A lot gets a new number when land is divided, and its history stays under the old one."""
        answer = history(lot_dp="Lot 99 DP 1999999")
        assert answer["found"] is None
        assert "renumbered" in answer["why"]

    @pytest.mark.parametrize("asked", [{}, {"address": "Keen Street"}, {"lot_dp": "the corner one"}])
    def test_what_cannot_be_read_is_refused(self, call, maps, asked):
        answer = call("site_history", asked)
        assert "error" in answer and "found" not in answer


class TestWhatItSays:
    def test_every_answer_says_the_day(self, maps):
        for address in ("133 Keen Street, Lismore", "12 Woodlark Street, Lismore", "1 Nowhere Road, Lismore"):
            assert history(address)["read_on"] == f"{date.fromisoformat(READ_ON):%-d %B %Y}"

    def test_the_use_to_claim_is_in_place_by_the_plans_date(self, maps):
        """Section 2.7 of the contributions plan: lawful as at 1 January 2024."""
        lead = history("98 Woodlark Street, Lismore")["evidence_of_the_existing_use"]
        assert lead["da"] == "DA 2023/131"
        assert "evidence_of_the_existing_use" not in history("133 Keen Street, Lismore")

    def test_it_is_never_a_refusal_or_a_change_to_a_consent(self, maps):
        for address in {a["address"] for a in APPLICATIONS.values()}:
            lead = history(address).get("evidence_of_the_existing_use")
            if lead:
                record = APPLICATIONS[lead["da"].removeprefix("DA ") + "/1"]
                assert record["outcome"].startswith("approved") and record["decided"] < "2024"

    def test_a_long_list_is_cut_and_counted(self, maps):
        answer = history("8 Bruxner Highway, South Lismore")
        assert len(answer["applications"]) == site_history.SHOWN
        assert len(answer["applications"]) + len(answer["older_ones"]) == answer["found"]

    def test_every_application_is_found_by_its_own_address(self, maps):
        for da, record in APPLICATIONS.items():
            answer = history(record["address"])
            listed = " ".join(numbers(answer) + answer.get("older_ones", []))
            assert site_history.number(da) in listed, record["address"]


class TestTheFile:
    """It is public, so it holds public record and nothing about a person."""

    FIELDS = {"da", "lodged", "decided", "outcome", "address", "what", "also_at", "notice", "council_says",
              "asked_for_more", "neighbours_told"}

    def test_only_these_fields(self):
        assert {k for a in APPLICATIONS.values() for k in a} <= self.FIELDS
        assert {k for a in APPLICATIONS.values() for k in a.get("notice", {})} == {
            "section_7_11", "section_64", "hours", "flood_evacuation_plan", "conditions"}

    def test_a_condition_is_kept_as_its_kind_and_never_its_words(self):
        for a in APPLICATIONS.values():
            assert set(a.get("notice", {}).get("conditions", [])) <= set(TOPICS), a["da"]
            assert a.get("notice", {}).get("hours", "limited by a condition") == "limited by a condition"

    def test_what_was_copied_by_hand_is_for_the_right_applications(self):
        for da in HOURS:
            assert "hours" in APPLICATIONS[da]["notice"]["conditions"], da
        for da in PEOPLE:
            assert "limit_on_people" in APPLICATIONS[da]["notice"]["conditions"], da
        assert {APPLICATIONS[da]["outcome"] for da in WHY_REFUSED} == {"refused"}

    def test_nobody_is_named_or_can_be_contacted(self):
        contact = re.compile(r"@|\b0\d ?\d{4} ?\d{4}\b|\b04\d\d ?\d{3} ?\d{3}\b|\b(Mr|Mrs|Ms|Miss|Dr)\b|applicant:|owner:", re.I)
        assert [a["da"] for a in APPLICATIONS.values() if contact.search(a["what"])] == []

    def test_no_application_is_only_about_a_home(self):
        homes = [a["da"] for a in APPLICATIONS.values() if build.kind(a["what"]) == "home"]
        assert homes == []

    def test_every_lot_leads_to_an_application(self):
        assert all(das and set(das) <= set(APPLICATIONS) for das in LOTS.values())

    def test_the_outcomes_are_ones_the_answer_understands(self):
        assert {a["outcome"] for a in APPLICATIONS.values()} <= {
            *(plain for _, plain in build.OUTCOMES), "not decided when read", "unclear"}


class TestBuildingIt:
    @pytest.mark.parametrize("text, kind", [
        ("Change of use to a barber", "trade"),
        ("Change of use from dwelling to medical centre", "trade"),
        ("Dwelling with home office and garage", "home"),
        ("Two storey dwelling, pool and studio", "home"),
        ("Alterations and additions", "unclear")])
    def test_what_is_a_business(self, text, kind):
        assert build.kind(text) == kind

    def test_alterations_count_only_where_there_is_a_business(self):
        rows = [{"da": f"2020/{n}/1", "address": f"{a} Keen Street LISMORE NSW 2480", "description": d}
                for n, a, d in [(1, 5, "Change of use to a cafe"), (2, 5, "Alterations and additions"),
                                (3, 9, "Alterations and additions")]]
        assert [r["da"] for r in build.businesses(rows)] == ["2020/1/1", "2020/2/1"]

    @pytest.mark.parametrize("said, outcome", [
        ("Conditional Consent - Council Staff", "approved"),
        ("Surrender of Development Consent", "consent surrendered"),
        ("Refused - JRPP", "refused"),
        (None, "not decided when read"),
        ("Something new", "unclear")])
    def test_what_council_decided(self, said, outcome):
        assert build.outcome(said) == outcome

    @pytest.mark.parametrize("text, others", [
        ("DA25/38 - 133 135 Keen Street Lismore - Cafe", ["135 Keen Street"]),
        ("DA21/452-1112 Bruxner Highway McKees Hill - Depot", ["1112 Bruxner Highway"]),
        ("DA24/318-2 - 133 Keen Street - S4.55(1)", []),
        ("Shop 10, 104A Molesworth Street - Change of use", ["104A Molesworth Street"]),
        ("4 & 5/121 Keen Street - Shop Top Housing", ["121 Keen Street"]),
        ("G9 and G10 44 Carrington Street", ["44 Carrington Street"]),
        ("9 Wilson Street South - Advertising sign", [])])
    def test_the_other_numbers_a_description_gives(self, text, others):
        assert build.other_addresses(text, "133 Keen Street LISMORE NSW 2480") == others

    def test_a_title_that_only_repeats_is_said_once(self):
        assert build.once("DA20/1 - Pub fitout Pub fitout and signage") == "Pub fitout and signage"
        assert build.once("Section 96 modification Extend trading to midnight").startswith("Section 96")
