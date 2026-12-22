"""What Council did with others for the same kind of business. ROADMAP.md U2.

The two ways this could mislead are a run of approvals read as a chance, and a refusal
that was there and not shown.
"""

import json

import pytest

from lismore_da_mcp import earlier_consent, lease, precedents, site_history
from lismore_da_mcp.data.activities import ALSO_CALLED, NEAR_KINDS, SAME_KIND
from lismore_da_mcp.data.conditions import TOPICS
from lismore_da_mcp.data.site_history import APPLICATIONS
from lismore_da_mcp.readiness import Proposal


def told(call, use, **more):
    return call("find_precedents", {"proposed_use": use, **more})["what_happened"]


class TestWhatIsFound:
    @pytest.mark.parametrize("use,da", [
        ("cafe", "2025/38/1"), ("coffee shop", "2023/131/1"), ("barber", "2026/15/1"), ("dentist", "2017/334/1"),
        ("gym", "2011/318/1"), ("small bar", "2021/408/1"), ("tattoo studio", "2024/246/1")])
    def test_a_known_one(self, use, da):
        assert any(r["da"] == da for g in precedents.groups(use) for r in g.records)

    def test_both_gym_refusals_and_one_is_only_called_a_recreation_facility(self):
        assert [r["da"] for r in precedents.group("gym").refused] == ["2019/96/1", "2016/231/1"]

    def test_that_wider_name_is_not_used_to_rely_on_a_consent(self):
        """A dance school's consent must not be offered to somebody opening a gym."""
        site = site_history.Site("34 Union Street", {"2018/257/1": "address"})
        assert "recreational facility" in APPLICATIONS["2018/257/1"]["what"].lower()
        assert earlier_consent.find("gym", site) is None

    def test_work_on_a_business_already_there_is_not_one_opening(self):
        """DA 2025/280, alterations to a cafe, was withdrawn. Nobody was refused a cafe."""
        assert "2025/280/1" not in [r["da"] for r in precedents.group("cafe or restaurant").records]

    def test_a_change_to_a_consent_is_not_counted(self):
        assert all(r["da"].endswith("/1") for held in precedents._OF_KIND.values() for r in held)

    def test_every_refusal_of_a_new_business_is_under_a_kind_or_known_not_to_be(self):
        """Two subdivisions, a caretaker's residence and a mixed-use building."""
        filed = {r["da"] for held in precedents._OF_KIND.values() for r in held}
        left = {r["da"] for r in APPLICATIONS.values() if r["outcome"] == "refused" and r["da"].endswith("/1")} - filed
        assert left == {"2020/488/1", "2021/221/1", "2022/90/1", "2022/318/1"}


class TestWhatIsSaid:
    def test_the_counts_are_the_records(self, call):
        cafe = told(call, "cafe")[0]
        held = precedents.group("cafe or restaurant").records
        assert cafe["in_short"].startswith(f"{len(held)} applications")
        shown = [*cafe["look_at_first"], *cafe["latest_approved"]]
        assert len(shown) + len(cafe["the_rest"]) == len(held)

    def test_refused_comes_before_approved(self, call):
        bar = told(call, "small bar")[0]
        assert bar["look_at_first"][0]["da"] == "DA 2026/24"
        assert list(bar).index("look_at_first") < list(bar).index("latest_approved")

    def test_it_is_never_a_chance(self, call):
        for use in ("cafe", "small bar", "brewery"):
            said = json.dumps(call("find_precedents", {"proposed_use": use}))
            assert "%" not in said and "likel" not in said
            assert "Do not give this as a chance of approval" in said

    def test_too_few_is_said_and_nothing_summed_up(self, call):
        brewery = told(call, "brewery")[0]
        assert "too few" in brewery["in_short"] and "how_long_they_took" not in brewery
        assert [k["kind"] for k in brewery["not_the_same_but_close"]] == ["bar", "pub"]

    def test_three_pubs_have_no_middle(self, call):
        pub = told(call, "pub")[0]
        assert "from 42 to 700 days" in pub["in_short"] and "how_long_they_took" not in pub

    def test_one_sent_back_and_approved_on_the_second_try_says_so(self, call):
        back = {x["da"]: x for x in told(call, "tattoo studio")[0]["look_at_first"]}
        assert back["DA 2024/243"]["later_approved_here"] == "DA 2024/246"
        assert "later_approved_here" not in back["DA 2021/1"]

    def test_two_kinds_are_counted_apart(self, call):
        answer = call("find_precedents", {"proposed_use": "cafe and small bar"})
        assert [g["kind"] for g in answer["what_happened"]] == ["cafe or restaurant", "bar"]
        assert "read_together" in answer

    def test_the_street_asked_about_is_first(self, call):
        first = told(call, "barber", street="Magellan")[0]["latest_approved"][0]
        assert "Magellan" in first["address"]
        assert told(call, "barber")[0]["latest_approved"][0]["da"] == "DA 2026/213"

    def test_a_kind_it_does_not_know_is_not_none_found(self, call):
        answer = call("find_precedents", {"proposed_use": "florist"})
        assert answer["found"] is None and "shop" in answer["kinds_to_ask_about"]


    def test_the_brief_carries_a_line_of_it(self):
        points = dict(lease.before_you_sign(Proposal(proposed_use="cafe", zone_code="E2")))
        assert points["Others like it (cafe or restaurant)"].startswith("21 applications")
        assert "days" not in points["Others like it (cafe or restaurant)"], "older and shorter than the wait to budget for"
        assert not [k for k in dict(lease.before_you_sign(Proposal(proposed_use="brewery", zone_code="E2")))
                    if k.startswith("Others")]


class TestTheConditions:
    def test_each_is_given_with_how_many_had_it(self, call):
        asked = told(call, "cafe")[0]["what_council_asked_of_them"]
        assert asked["notices_read"].startswith("18 of 20 approvals")
        assert asked["on_most_of_them"][0] == {
            "condition": "Food premises", "on": "17 of 18", "do": TOPICS["food"]["do"]}
        assert "not a rule" in asked["read_it_as"]

    def test_most_is_more_than_half_and_some_is_a_quarter(self):
        for g in precedents.every_group():
            most, some = precedents.expect(g)
            assert all(n * 2 > len(g.notices) for _, n in most)
            assert all(len(g.notices) <= n * 4 and n * 2 <= len(g.notices) for _, n in some)

    def test_two_notices_are_too_few_so_each_is_shown_instead(self, call):
        bar = told(call, "small bar")[0]
        assert "too few" in bar["what_council_asked_of_them"]["notices_read"]
        notice = next(a for a in bar["latest_approved"] if a["da"] == "DA 2021/408")["the_notice_of_determination"]
        assert "no amplified music" in notice["hours"] and "50 people" in notice["most_people"]
        assert "A plan of management" in notice["conditions"]

    def test_a_notice_with_nothing_left_to_say_is_not_shown_empty(self):
        shown = [precedents._example(r) for g in precedents.every_group() for r in g.records]
        assert all(x.get("the_notice_of_determination", True) for x in shown)

    def test_what_happened_on_the_way_reads_whole(self):
        said = {site_history._while_it_decided({"asked_for_more": a, "neighbours_told": n})
                for a in (True, False) for n in (True, False)}
        assert len(said) == 4 and all(line.startswith("Council's record ") for line in said)

    def test_the_hours_others_were_given(self, call):
        hours = told(call, "cafe")[0]["what_council_asked_of_them"]["hours_approved"]
        assert hours[0].startswith("DA 2025/38, 133 Keen Street, Lismore: 9am to 5pm")

    def test_why_a_gym_was_refused(self, call):
        refused = [x for x in told(call, "gym")[0]["look_at_first"] if x["outcome"] == "refused"]
        assert len(refused) == 2 and all("refused_because" in x for x in refused)

    def test_reasons_that_are_not_published_are_not_said_to_be(self, call):
        """The bar's page on the tracker has no notice, so nobody is sent there to read it."""
        assert "reasons are not in this record" in told(call, "small bar")[0]["why_first"]
        site = site_history.Site("133 Keen Street", {"2026/24/1": "address"})
        points = dict(lease.before_you_sign(Proposal(proposed_use="small bar", zone_code="E2", site=site)))
        assert "not on the DA Tracker when it was read" in points["Refused here before"]

    def test_the_wait_with_and_without_a_request_for_more(self, call):
        asked, not_asked, looked_at = site_history.middle_wait_by_request()
        assert asked > not_asked and looked_at > 200
        assert any(f"took {asked} days" in line and "not all of that is the asking" in line
                   for line in call("find_precedents", {"proposed_use": "cafe"})["how_to_use_it"])

    def test_the_brief_says_what_to_expect(self, call):
        text = call("prepare_prelodgement_brief", {"proposed_use": "barber", "zone_code": "E2"})
        said = " ".join(text.split())
        assert "Conditions Council has put on most approvals like this one (hairdresser or barber): health premises (10)" in said
        assert said.count("Flood Evacuation Plan") and "flood evacuation plan (" not in said, "it has its own entry"


def test_the_kinds_named_are_kinds():
    assert {k for alike in NEAR_KINDS for k in alike} | set(ALSO_CALLED) <= set(SAME_KIND)
