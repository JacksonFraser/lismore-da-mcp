"""Section 64 is given per ET, from sources, and never as a total.

ROADMAP.md T3. The rates are the DSP's 2016 figures at the factor Council applies,
and the notices are what prove the factor.
"""

import json
from pathlib import Path

import pytest

from lismore_da_mcp.data.contributions import (
    ROUS_BULK_WATER_CHARGE,
    SECTION_64_CHARGES,
    SECTION_64_INDEX_SEEN,
    SECTION_64_NOTES,
    SECTION_64_POLICY_SOURCE,
    SECTION_64_SEEN,
)
from lismore_da_mcp.fees import estimate_total_cost, section_64_rates_now

ROOT = Path(__file__).resolve().parent.parent
CASES = json.loads((ROOT / "tests/fixtures/tracker_cases.json").read_text())
CASES = CASES.get("cases", CASES)
COUNCIL = {f"DA {key.rsplit('/', 1)[0]}": case["council"]
           for key, case in CASES.items() if isinstance(case, dict) and case.get("council")}
# A sign on its own has no proposed use, and is not counted.
BUSINESS_NOTICES = [case for case in CASES.values()
                    if isinstance(case, dict) and (case.get("council") or {}).get("notice")
                    and (case.get("inputs") or {}).get("proposed_use")]
SEEN = {entry["da"]: entry for entry in SECTION_64_SEEN["charged"]}


class TestAgainstTheNotices:
    def test_every_consent_that_carried_the_charge_is_listed(self):
        assert set(SEEN) == {da for da, c in COUNCIL.items() if c.get("s64_total")}
        assert SECTION_64_SEEN["out_of"] == len(BUSINESS_NOTICES)

    @pytest.mark.parametrize("da", SEEN)
    def test_the_ets_and_charge_are_the_notices(self, da):
        lines = {line["levy"]: line for line in COUNCIL[da]["s64_lines"]}
        assert SEEN[da]["water_ET"] == lines["Lismore Water"]["ets"]
        assert SEEN[da]["sewer_ET"] == lines["Lismore Sewer"]["ets"]
        assert SEEN[da]["charge"] == COUNCIL[da]["s64_total"]
        rebuilt = sum(line["ets"] * line["per_et"] for line in lines.values())
        assert rebuilt == pytest.approx(SEEN[da]["charge"], abs=0.03)

    @pytest.mark.parametrize("da", SEEN)
    def test_lismores_lines_are_a_dsp_rate_at_one_factor(self, da):
        rates = {"Lismore Water": "water", "Lismore Sewer": "wastewater"}
        factors = []
        for line in COUNCIL[da]["s64_lines"]:
            if line["levy"] in rates:
                base = {s[rates[line["levy"]]] for s in SECTION_64_CHARGES.values()} - {None, 0}
                close = [line["per_et"] / b for b in base if 1.2 < line["per_et"] / b < 1.35]
                assert len(close) == 1
                factors += close
        assert max(factors) - min(factors) < 0.001

    def test_the_factor_is_the_latest_seen(self):
        latest = max((c for c in COUNCIL.values() if c.get("s64_lines")),
                     key=lambda c: c["determined"])
        sewer = next(x["per_et"] for x in latest["s64_lines"] if x["levy"] == "Lismore Sewer")
        assert sewer / 11100 == pytest.approx(SECTION_64_INDEX_SEEN["factor"], abs=0.0001)


class TestRousIsFromRous:
    @pytest.mark.parametrize("amount", [
        ROUS_BULK_WATER_CHARGE["per_ET"], ROUS_BULK_WATER_CHARGE["last_adopted"]["per_ET"]])
    def test_the_figures_are_in_the_extracts(self, amount):
        text = (ROOT / ROUS_BULK_WATER_CHARGE["source"]).read_text().lower()
        assert f"${amount:,} per equivalent tenement" in text

    def test_the_draft_is_called_a_draft(self):
        assert "draft" in ROUS_BULK_WATER_CHARGE["status"]
        assert "not confirmed" in ROUS_BULK_WATER_CHARGE["status"]

    def test_nimbin_is_not_charged_it(self):
        rates = section_64_rates_now()
        assert "rous_bulk_water" not in rates["Nimbin"]
        assert all("rous_bulk_water" in r for area, r in rates.items() if area != "Nimbin")


class TestTheAnswer:
    def test_the_entitlement_rule_is_quoted(self):
        quote = SECTION_64_NOTES["when_it_is_charged"].split('"')[1]
        assert quote in (ROOT / SECTION_64_POLICY_SOURCE).read_text()

    def test_a_rate_and_no_total(self):
        s64 = estimate_total_cost(50_000)["parts"]["section_64_water_and_wastewater"]
        assert s64["amount"] is None
        assert s64["about_per_ET_now"]["South Lismore"] == {
            "council_water": 1800, "council_wastewater": 8370, "rous_bulk_water": 10990,
            "all_lines": 21160}

    def test_a_service_an_area_does_not_have_is_left_out(self):
        assert "council_wastewater" not in section_64_rates_now()["Dunoon"]

    def test_a_cafe_is_neither_condemned_nor_cleared(self):
        assert "several ETs" not in str(SECTION_64_NOTES)
        assert "does not show that a cafe is exempt" in SECTION_64_SEEN["food_premises"]
