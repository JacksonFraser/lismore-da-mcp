"""What a business is told before it signs a lease. ROADMAP.md U3.

The money is committed at the lease, so the costly mistakes are a comfortable answer that
is wrong: a wait that looks short, a prohibited use that looks possible, a refusal left out.
"""

import json
from datetime import date
from pathlib import Path

import pytest

from lismore_da_mcp import earlier_consent, lease, site_history, timing
from lismore_da_mcp.data.site_history import APPLICATIONS
from lismore_da_mcp.data.timing import OBSERVED_TURNAROUND
from lismore_da_mcp.readiness import Proposal

KEEN = "135 Keen Street, Lismore"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(site_history, "_lots_at", lambda address: [])


def told(use, address="", rent=None, **more):
    p = Proposal(proposed_use=use, property_address=address, zone_code=more.pop("zone_code", "E2"),
                 site=site_history.look_up(address) if address else None, **more)
    return dict(lease.before_you_sign(p, rent))


class TestTheWait:
    def test_it_is_counted_off_the_records(self):
        """Counted a second way here, so a change to the filter shows."""
        days = []
        for r in APPLICATIONS.values():
            if (r["da"].endswith("/1") and r["lodged"] and r["lodged"] >= "2024-07-01" and r["decided"]
                    and r["outcome"] in ("approved", "refused", "approved, with conditions to meet before it starts")
                    and any(w in r["what"].lower() for w in ("change of use", "change the use", "changes in use"))):
                took = (date.fromisoformat(r["decided"]) - date.fromisoformat(r["lodged"])).days
                if took >= 0:
                    days.append(took)
        seen = timing.changes_of_use()
        slow = seen["three_quarters_decided_within_days"]
        assert seen["DAs"] == len(days) and seen["longest_days"] == max(days)
        assert sum(d <= slow for d in days) / len(days) >= 0.75
        assert sum(d < slow for d in days) / len(days) < 0.75

    def test_the_known_ones_are_what_the_tracker_said(self):
        cases = json.loads((Path(__file__).parent / "fixtures/tracker_cases.json").read_text())["cases"]
        checked = 0
        for da, case in cases.items():
            r = APPLICATIONS.get(da)
            if r and r["decided"] and case["council"].get("days"):
                assert (date.fromisoformat(r["decided"]) - date.fromisoformat(r["lodged"])).days == case["council"]["days"]
                checked += 1
        assert checked >= 10

    def test_two_readings_of_the_tracker_agree(self):
        """T5 counted 33 business DAs in September. This counts changes of use in December."""
        assert abs(timing.changes_of_use()["median_days"] - OBSERVED_TURNAROUND["median_days"]) <= 10

    def test_changes_withdrawals_and_the_court_are_left_out(self, monkeypatch):
        ordinary = {"da": "2025/1/1", "lodged": "2025-01-01", "decided": "2025-01-31", "outcome": "approved",
                    "address": KEEN, "what": "Change of use to a cafe"}
        others = [{**ordinary, "da": "2025/1/2"}, {**ordinary, "outcome": "withdrawn"},
                  {**ordinary, "outcome": "approved by the court"}, {**ordinary, "decided": None},
                  {**ordinary, "lodged": "2025-03-01"}, {**ordinary, "what": "New shed"},
                  {**ordinary, "lodged": "2020-01-01"}]
        monkeypatch.setattr(site_history, "APPLICATIONS", dict(enumerate([ordinary, *others])))
        assert site_history.days_to_decide_changes_of_use("2024-07-01") == [30]


class TestTheRent:
    def test_it_is_weeks_of_rent_to_the_nearest_hundred(self):
        said = timing.rent_while_waiting(700)
        for wait in (said["a_middling_wait"], said["a_slow_one"]):
            assert wait["rent"] == wait["days"] * 100
        assert f"${said['a_slow_one']['rent']:,}" in said["in_short"]

    def test_the_slow_case_is_always_beside_the_middle_one(self):
        for rent in (None, 800):
            text = told("cafe", rent=rent)["Rent while you wait"]
            seen = timing.changes_of_use()
            assert f"{seen['median_days']} days" in text
            assert f"more than {seen['three_quarters_decided_within_days']}" in text

    def test_it_says_the_wait_is_not_the_whole_wait(self, call):
        assert "Occupation Certificate come after it" in told("cafe", rent=800)["Rent while you wait"]
        answer = call("get_assessment_timeline", {"weekly_rent": 800})
        assert "Occupation Certificate" in answer["rent_while_you_wait"]["what_it_leaves_out"]
        assert "rent_while_you_wait" not in call("get_assessment_timeline", {})

    @pytest.mark.parametrize("rent", [0, -5])
    def test_a_rent_of_nothing_is_refused(self, call, rent):
        assert "error" in call("get_assessment_timeline", {"weekly_rent": rent})


class TestWhatCouldStopThem:
    def test_a_prohibited_use_is_first_and_plain(self):
        name, text = next(iter(told("warehouse", zone_code="R2").items()))
        assert name == "Is the use allowed there"
        assert "prohibits it in R2" in text and "Do not commit" in text

    def test_an_unknown_zone_is_not_called_allowed(self):
        assert told("cafe", zone_code="")["Is the use allowed there"].startswith("Not checked")

    def test_an_earlier_approval_is_a_question_and_not_an_answer(self):
        text = told("cafe", KEEN)["Do you need a DA"]
        assert "DA 2025/38" in text and "may not need another" in text and "Ask Council before you sign" in text

    @pytest.mark.parametrize("use", ["small bar", "cafe and small bar"])
    def test_a_refusal_of_any_part_of_it_is_said(self, use):
        assert "DA 2026/24" in told(use, KEEN)["Refused here before"]

    @pytest.mark.parametrize("use,address", [("cafe", KEEN), ("small bar", "154 Molesworth Street, Lismore")])
    def test_a_refusal_of_something_else_is_not(self, use, address):
        assert "Refused here before" not in told(use, address)

    def test_a_refusal_approved_later_is_not_raised(self, monkeypatch):
        refused = {"da": "2025/1/1", "lodged": "2025-01-01", "decided": "2025-01-31", "outcome": "refused",
                   "address": KEEN, "what": "Change of use to a gym"}
        approved = {**refused, "da": "2025/9/1", "decided": "2025-09-30", "outcome": "approved"}
        monkeypatch.setattr(earlier_consent, "APPLICATIONS", {"2025/1/1": refused, "2025/9/1": approved})
        site = site_history.Site(KEEN, {"2025/1/1": "address"})
        assert [r["da"] for r in earlier_consent.refusals("gym", site)] == ["2025/1/1"]
        both = site_history.Site(KEEN, {"2025/1/1": "address", "2025/9/1": "address"})
        assert earlier_consent.refusals("gym", both) == []

    def test_the_credit_for_the_use_already_there_is_said_once(self):
        assert "make it nothing" in told("cafe")["Council's contribution"]
        assert "make it nothing" not in told("cafe", existing_use="shop")["Council's contribution"]


class TestWhoIsTold:
    @pytest.mark.parametrize("given", [{"proposed_use": "cafe"},
                                       {"proposed_use": "florist", "development_type": "change of use"},
                                       {"proposed_use": "florist", "weekly_rent": 500}])
    def test_a_business(self, call, given):
        assert "BEFORE YOU SIGN A LEASE" in call("prepare_prelodgement_brief", given)

    @pytest.mark.parametrize("given", [{"proposed_use": "granny flat"}, {"proposed_use": "deck"},
                                       {"proposed_use": "dual occupancy", "existing_use": "house"},
                                       {"proposed_use": "shop", "development_type": "signage"}])
    def test_not_somebody_at_home(self, call, given):
        assert "BEFORE YOU SIGN A LEASE" not in call("prepare_prelodgement_brief", given)

    def test_the_printed_page_leaves_the_rent_off_and_the_answer_carries_it(self, monkeypatch):
        import asyncio
        import base64

        import fitz

        from lismore_da_mcp import config
        from lismore_da_mcp import server as srv
        monkeypatch.setattr(config, "PUBLIC_MODE", True)
        answer, page = asyncio.run(srv.call_tool("prepare_prelodgement_brief", {
            "proposed_use": "cafe", "weekly_rent": 800, "format": "pdf"}))
        assert "$800 a week" in json.loads(answer.text)["tell_them_before_they_sign_a_lease"]["Rent while you wait"]
        with fitz.open(stream=base64.b64decode(page.resource.blob)) as doc:
            assert "800 a week" not in doc[0].get_text()
