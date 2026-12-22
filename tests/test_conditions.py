"""The kinds of condition Council puts on a business, read off its notices. ROADMAP.md U2.

A notice names the applicant, the officer and whoever drew the plans, and none of them may
get into a public file. So what is kept is which kinds of condition it had.
"""

import json
import re
import sys
from pathlib import Path

import pytest

from lismore_da_mcp.data.conditions import ONLY_WHILE_BUILDING, TOPICS
from lismore_da_mcp.data.site_history import APPLICATIONS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_site_history as build  # noqa: E402

# Laid out as Council's are, with its line breaks, page numbers and split words. Made up.
NOTICE = """
Dear Sir or Madam
1. Read the conditions about parking.
2. Pay the fees for your signage.
Notice of Determination
Terms and Reasons for Conditions
GENERAL
Approved Plans and Documents
1. The development must be in accord ance with the plans by A. Drafter, dated 12 May 2020,
which show the hours of operation and a grease trap.
Reason: To ensure the development is as approved.
Hours of Operation
2. The hours of oper ation are limited to:
1. Monday to Friday 7.00am to 5.00pm
2. Saturday 8.00am to 1.00pm
Reason: To protect the amenity of the neighbourhood.
Food premises
3. The fitout must meet AS 4674 - 2004.
DA5.2020.1.1 Page 3 of 4
-3-
Reason: To meet the Food Act 2003.
Hours of work
5. Offensive noise from building may only be made from 7.00am to 6.00pm.
Reason: To protect the neighbours while the work is done.
Before you Dig Australia
Advice about signage, car parking and footpaths that is not a condition.
"""


class TestReadingANotice:
    def test_each_condition_with_its_heading(self):
        found = build.conditions_in(NOTICE)
        assert [heading for heading, _ in found] == [
            "Approved Plans and Documents", "Hours of Operation", "Food premises", "Hours of work"]

    def test_a_list_inside_one_does_not_start_another(self):
        assert "8.00am to 1.00pm" in build.conditions_in(NOTICE)[1][1]

    def test_the_kinds_it_had(self):
        """Split words are read, building hours are not trading hours, and a number lost is stepped over."""
        assert build.topics_of(NOTICE) == ["hours", "food"]

    def test_the_approved_plans_are_never_looked_at(self):
        """That condition names people and firms, and mentions everything on the plans."""
        assert "trade_waste" not in build.topics_of(NOTICE)

    def test_the_advice_after_the_last_one_is_not_a_condition(self):
        assert not {"signs", "parking", "footpath"} & set(build.topics_of(NOTICE))

    def test_a_page_gives_facts_and_no_words_of_the_notice(self):
        page = "Application Received 01/02/2020 Adjoining Owner Notification 09/02/2020"
        assert build.what_a_page_says(page, [NOTICE], "approved") == {
            "asked_for_more": False, "neighbours_told": True,
            "notice": {"conditions": ["hours", "food"], "hours": "limited by a condition"}}

    def test_reasons_for_a_refusal_are_not_conditions(self):
        assert "notice" not in build.what_a_page_says("", [NOTICE], "refused")

    def test_a_rebuild_keeps_what_was_read(self):
        before = [{"da": "2020/1/1", "asked_for_more": True, "neighbours_told": False, "notice": {"conditions": ["food"]}}]
        after = [{"da": "2020/1/1", "notice": {"section_7_11": 0.0}}, {"da": "2020/2/1"}]
        build.add_what_was_read(after, build.already_read(before))
        assert after == [{**before[0], "notice": {"section_7_11": 0.0, "conditions": ["food"]}}, {"da": "2020/2/1"}]


class TestAgainstTheOtherReading:
    """Eleven of these notices were read months apart by other code, for Phase T. They must agree."""

    CASES = json.loads((Path(__file__).parent / "fixtures" / "tracker_cases.json").read_text())["cases"]
    READ = {da: case["council"] for da, case in CASES.items()
            if case["council"].get("notice") and "conditions" in APPLICATIONS.get(da, {}).get("notice", {})}

    def test_there_are_some(self):
        assert len(self.READ) == 11

    @pytest.mark.parametrize("fact, key", [
        ("flood_evacuation_plan", "flood_plan"), ("hours_conditioned", "hours"),
        ("s711_total", "section_7_11"), ("s64_total", "section_64")])
    def test_a_condition(self, fact, key):
        for da, council in self.READ.items():
            assert bool(council[fact]) == (key in APPLICATIONS[da]["notice"]["conditions"]), da

    def test_a_request_for_more(self):
        for da, council in self.READ.items():
            assert council["information_request"] == APPLICATIONS[da]["asked_for_more"], da


class TestTheKinds:
    def test_a_pattern_has_no_spaces_or_capitals(self):
        """What it is matched against has neither, so one that did could never be found."""
        for says in (ONLY_WHILE_BUILDING, *(t["says"] for t in TOPICS.values())):
            assert not re.search(r"\s|[A-Z]", says)
            re.compile(says)

    @pytest.mark.parametrize("key", TOPICS)
    def test_each_says_what_to_do_in_plain_words(self, key):
        assert set(TOPICS[key]) == {"name", "says", "do"}
        assert TOPICS[key]["do"].endswith(".") and len(TOPICS[key]["do"]) < 200
        assert not re.search(r"\bpursuant|\bshall\b|proponent", json.dumps(TOPICS[key]["do"]))
