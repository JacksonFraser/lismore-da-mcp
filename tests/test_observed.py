"""What Council has been seen to do, kept apart from what a document says.

ROADMAP.md T4. Nine of fifteen business consents carried a Flood Evacuation Plan
condition that DCP Chapter 8 does not ask for, and no tool mentioned one. These
tests hold the observation to the consents it came from, and hold it to being
labelled an observation.
"""

import json
from pathlib import Path

import pytest

from lismore_da_mcp.approvals import conditions_to_expect
from lismore_da_mcp.data.observed import OBSERVED_CONDITIONS

CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "tracker_cases.json").read_text())["cases"]
# Business consents whose notice was read. Signs are graded on their pathway.
NOTICES = {k: v for k, v in CASES.items()
           if v["council"].get("notice") and v["inputs"].get("proposed_use")}


def _da(number: str) -> str:
    return "DA " + number.rsplit("/", 1)[0]


class TestTheCountIsTheConsents:
    def test_seen_in_is_exactly_the_consents_that_required_one(self):
        required = {_da(k) for k, v in NOTICES.items() if v["council"]["flood_evacuation_plan"]}
        assert set(OBSERVED_CONDITIONS["flood_evacuation_plan"]["seen_in"]) == required

    def test_the_base_is_the_notices_read(self):
        assert OBSERVED_CONDITIONS["flood_evacuation_plan"]["out_of"] == len(NOTICES)


class TestItIsLabelledAsPractice:
    @pytest.mark.parametrize("flood", [True, None])
    def test_the_count_and_what_the_documents_say_travel_together(self, flood):
        entry, = conditions_to_expect(flood)
        assert "9 of the 15" in entry["practice_not_rule"]
        assert "no document here states" in entry["what_the_documents_say"]
        assert "DA 2025/38" in entry["seen_in"]

    def test_an_unknown_flood_status_is_worded_as_a_condition(self):
        assert "if the site is on the floodplain" in conditions_to_expect(None)[0]["practice_not_rule"]
        assert "so expect one" in conditions_to_expect(True)[0]["practice_not_rule"]

    def test_a_site_stated_dry_is_not_told_to_expect_one(self):
        assert conditions_to_expect(False) == []


class TestWhereItSurfaces:
    def test_get_other_approvals(self, call):
        result = call("get_other_approvals", {"proposed_use": "cafe"})
        entry, = result["conditions_to_expect_in_the_consent"]
        assert entry["condition"] == "Flood Evacuation Plan"
        assert entry["condition"] not in [a["approval"] for a in result["approvals"]]
        dry = call("get_other_approvals", {"proposed_use": "cafe", "flood_affected": False})
        assert "conditions_to_expect_in_the_consent" not in dry

    def test_readiness_lists_it_last_and_does_not_let_it_move_the_verdict(self, call):
        result = call("check_da_readiness", {"proposed_use": "cafe", "zone_code": "E2",
                                             "existing_use": "shop",
                                             "development_type": "change of use"})
        last = result["outstanding"][-1]
        assert last["severity"] == "expect_in_the_consent"
        assert "Flood Evacuation Plan" in last["finding"]
        assert len(last["covers"]) == 4

    @pytest.mark.parametrize("args", [
        {"proposed_use": "dwelling house", "development_type": "dwelling", "zone_code": "R1"},
        {"proposed_use": "sign", "development_type": "signage", "zone_code": "E2"},
    ])
    def test_it_is_for_businesses(self, call, args):
        """Every consent it was read off is a business's."""
        result = call("check_da_readiness", args)
        assert "expect_in_the_consent" not in {f["severity"] for f in result["outstanding"]}

    def test_the_printed_brief_carries_it(self, call):
        text = call("prepare_prelodgement_brief", {"proposed_use": "cafe", "zone_code": "E2"})
        text = " ".join((text if isinstance(text, str) else json.dumps(text)).split())
        assert "Expect a condition requiring a Flood Evacuation Plan" in text
        assert "will the consent ask for a Flood Evacuation Plan?" in text
