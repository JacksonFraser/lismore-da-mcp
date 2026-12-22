"""Asking first whether a consent Council already gave can be used.

The costly mistake is raising it where it does not hold, so most of this is about when the
question stays out. The sites are real ones from Council's DA Tracker.
"""

import pytest

from lismore_da_mcp import brief, brief_page, earlier_consent, site_history
from lismore_da_mcp.activities import kinds
from lismore_da_mcp.data.activities import SAME_KIND
from lismore_da_mcp.data.site_history import APPLICATIONS
from lismore_da_mcp.earlier_consent import approved_uses, units_named
from lismore_da_mcp.readiness import Proposal, open_questions
from lismore_da_mcp.site_history import look_up


@pytest.fixture(autouse=True)
def no_maps(monkeypatch):
    monkeypatch.setattr(site_history, "_lots_at", lambda address: [])


def consent(use, address):
    found = earlier_consent.find(use, look_up(address))
    return found.da if found else None


class TestWhereItIsAsked:
    @pytest.mark.parametrize("use, address, da", [
        ("cafe", "135 Keen Street, Lismore", "2025/38/1"),
        ("café", "133 Keen Street, Lismore", "2025/38/1"),
        ("restaurant", "133 Keen Street, Lismore", "2025/38/1"),   # one term in the LEP
        ("cafe", "1/11350", "2025/38/1"),                          # found by its lot
        ("small bar", "88 Magellan Street, Lismore", "2021/408/1"),
        ("barber", "Shop 18, 126 Molesworth Street, Lismore", "2017/269/1"),
        ("cafe", "Shop 8, 98 Woodlark Street, Lismore", "2023/131/1"),
        ("tattoo studio", "98 Woodlark Street, Lismore", "2026/213/1"),
        ("florist", "98 Woodlark Street, Lismore", "2016/203/1"),  # by its own word: no kind for it
    ])
    def test_the_same_kind_of_business(self, use, address, da):
        assert consent(use, address) == da


class TestWhereItStaysOut:
    @pytest.mark.parametrize("use, address, why", [
        ("small bar", "135 Keen Street, Lismore", "a cafe was approved and the bar refused"),
        ("cafe and small bar", "135 Keen Street, Lismore", "the consent is for half of it"),
        ("cafe with live music", "135 Keen Street, Lismore", "the consent is for half of it"),
        ("office", "135 Keen Street, Lismore", "another business"),
        ("cafe", "Unit 9, 154 Molesworth Street, Lismore", "changed from a cafe to beauty rooms"),
        ("bar", "98 Woodlark Street, Lismore", "a cafe was approved later in the same shops"),
        ("hairdresser", "2/38 Carrington Street, Lismore", "changed from a hair salon"),
        ("cafe", "59 Bridge Street, North Lismore", "for two years only"),
        ("takeaway", "Unit 5, 164 Molesworth Street, Lismore", "for twelve months, which only the notice says"),
        ("gym", "33 Holland Street, Goonellabah", "surrendered"),
        ("child care centre", "13 Rous Road, Goonellabah", "surrendered"),
        ("cafe", "Shop 5, 126 Molesworth Street, Lismore", "the cafe is shop 1"),
        ("restaurant", "178 Keen Street, Lismore", "seating for a restaurant approved some other time"),
        ("cafe", "8 Bruxner Highway, South Lismore", "a hardware store with a cafe in it"),
        ("small bar", "98 Keen Street, Lismore", "a pub"),
        ("small bar", "Unit 20, 126 Molesworth Street, Lismore", "a bottle shop's tasting counter"),
        ("cafe", "10 Carrington Street, Lismore", "it shares a lot with one, through some artworks"),
        ("cafe", "3 Woodlark Street, Lismore", "nothing found"),
        ("cafe", "", "no address"),
        ("", "135 Keen Street, Lismore", "no use"),
    ])
    def test_and_why(self, use, address, why):
        assert consent(use, address) is None, why

    def test_only_ever_an_approval_that_names_the_use(self):
        """Every site in the snapshot against every kind of business."""
        asked = 0
        for address in {a["address"] for a in APPLICATIONS.values()}:
            site = look_up(address)
            for words in SAME_KIND.values():
                found = earlier_consent.find(words[0].rstrip("*"), site)
                if not found:
                    continue
                asked += 1
                record = APPLICATIONS[found.da]
                assert record["outcome"].startswith("approved")
                assert site.found[found.da] in ("address", "lot")
                assert any(kinds(use) for use in approved_uses(record["what"]))
                assert "temporary" not in record["what"].lower()
        assert asked > 100


class TestReadingADescription:
    @pytest.mark.parametrize("what, uses", [
        ("Change of Use from Cafe to Beauty Rooms", ["Beauty Rooms"]),
        ("To change the use of part of the retail premises to a food and drink premises (café) and "
         "associated internal alterations", ["a food and drink premises (café)"]),
        ("Change of use of an existing shop (rear of the arcade) to a food storage area ancillary to the "
         "adjacent cafe", ["a food storage area"]),
        ("Change of use to use the basement level as seating for the existing restaurant", ["use the basement level as seating for the"]),
        ("Alterations to existing cafe", []),
    ])
    def test_what_it_was_changed_to(self, what, uses):
        assert approved_uses(what) == uses

    @pytest.mark.parametrize("text, units", [
        ("Unit 3, 21 Conway Street, Lismore", {3}), ("7/98, 8/98 & 9/98 Woodlark Street", {7, 8, 9}),
        ("(Shops 7 – 9)", {7, 8, 9}), ("shops 10, 11 and 12", {10, 11, 12}), ("4 & 5/121 Keen Street", {4, 5}),
        ("21 Conway Street, Lismore", set()), ("DA25/38 - 133 135 Keen Street", set())])
    def test_units(self, text, units):
        assert units_named(text) == units

    def test_a_barber_shop_is_not_a_shop_and_a_nail_bar_is_not_a_bar(self):
        assert set(kinds("barber shop")) == {"hairdresser or barber"}
        assert set(kinds("nail bar")) == {"beauty salon"}
        assert set(kinds("clothing shop")) == {"shop"}


class TestWhatItSays:
    KEEN = {"proposed_use": "cafe", "property_address": "135 Keen Street, Lismore", "zone_code": "E2"}
    ASKED = ("Does DA 2025/38 (cafe, approved 12 June 2025) cover my tenancy, is it still in force, and can I "
             "trade under it? Its hours are 9am to 5pm on weekdays and 9:30am to 2:30pm on Saturday. Can they be "
             "changed?")

    def test_it_comes_first_in_the_text(self, call):
        text = " ".join(call("prepare_prelodgement_brief", self.KEEN).split())
        assert "Q1. Does DA 2025/38 (cafe, approved 12 June 2025) cover this tenancy" in text
        assert self.ASKED in text

    def test_and_on_the_page(self):
        p = Proposal(**self.KEEN, site=look_up(self.KEEN["property_address"]))
        page = brief.sheet(p, open_questions(p))
        assert page["questions"][0]["ask"] == self.ASKED
        assert brief_page.render(page).startswith(b"%PDF")

    def test_and_in_the_readiness_check(self, call):
        first = call("check_da_readiness", self.KEEN)["questions_for_council"][0]
        assert first["question"].startswith("Does DA 2025/38")

    def test_it_never_says_no_da_is_needed(self):
        """Only Council can say that. This is a question."""
        said = earlier_consent.ask(earlier_consent.find("cafe", look_up("135 Keen Street, Lismore")))
        assert "may be no change of use to apply for" in said["why_it_matters"]
        assert not any("need a DA" in text for text in said.values())

    def test_a_later_approval_of_something_else_is_put_to_council(self):
        asked = earlier_consent.ask(earlier_consent.find("tattoo studio", look_up("133 Magellan Street, Lismore")))
        assert asked["on_paper"].endswith("DA 2026/15 approved something else here later. Which one applies?")

    def test_the_longest_one_still_fits_the_page(self):
        longest = max((c for a in {r["address"] for r in APPLICATIONS.values()} for w in SAME_KIND.values()
                       if (c := earlier_consent.find(w[0].rstrip("*"), look_up(a)))),
                      key=lambda c: len(earlier_consent.ask(c)["on_paper"]))
        p = Proposal(proposed_use="x" * 80, existing_use="y" * 80, property_address="z" * 120,
                     floor_area_sqm=1234.5, development_type="change of use")
        questions = [{**open_questions(p)[0], **earlier_consent.ask(longest)}, *open_questions(p)]
        assert brief_page.render(brief.sheet(p, questions)).startswith(b"%PDF")
