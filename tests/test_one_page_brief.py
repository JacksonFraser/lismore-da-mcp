"""The brief as one printed page. ROADMAP.md A5.

It leaves the conversation and is read by someone who cannot ask it anything, so what
matters is that it is one page, that nothing typed or left out goes missing silently,
and that it never reads as Council's.
"""

import asyncio
import base64
import json
import re
from pathlib import Path

import fitz
import pytest

from lismore_da_mcp import brief, brief_page, config
from lismore_da_mcp import server as srv
from lismore_da_mcp.data.readiness import DUTY_PLANNER_QUESTIONS
from lismore_da_mcp.instructions import INSTRUCTIONS
from lismore_da_mcp.readiness import Proposal, open_questions
from lismore_da_mcp.registry import registered

CASES = json.loads((Path(__file__).parent / "fixtures" / "tracker_cases.json").read_text())["cases"]
BUSINESSES = {number: case for number, case in CASES.items() if "proposed_use" in case["inputs"]}
CAFE = {"proposed_use": "cafe", "existing_use": "office", "floor_area_sqm": 80,
        "development_type": "change of use"}


@pytest.fixture
def public(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_MODE", True)


def ask(**arguments):
    """Call the tool on the public server and return its JSON and its page."""
    content = asyncio.run(srv.call_tool("prepare_prelodgement_brief", {**arguments, "format": "pdf"}))
    summary = json.loads(content[0].text)
    if len(content) == 1:
        return summary, None
    assert content[1].resource.mime_type == "application/pdf"
    return summary, base64.b64decode(content[1].resource.blob)


def brief_arguments(inputs):
    """What the brief takes of a real application's inputs."""
    schema = srv.TOOL_SCHEMAS["prepare_prelodgement_brief"]["properties"]
    return {k: v for k, v in inputs.items() if k in schema}


def words(pdf):
    with fitz.open(stream=pdf) as doc:
        assert doc.page_count == 1
        return " ".join(doc[0].get_text().split())


def draw(p, **changes):
    page = {**brief.sheet(p, open_questions(p)), **changes}
    return brief_page.render(page)


class TestItIsOnePage:
    @pytest.mark.parametrize("number", BUSINESSES)
    def test_for_every_real_application(self, number, public):
        case = BUSINESSES[number]
        accepted = brief_arguments(case["inputs"])
        summary, pdf = ask(property_address=case["address"], **accepted)
        assert summary["success"]
        text = words(pdf)
        assert case["address"] in text
        assert accepted["proposed_use"] in text

    def test_at_the_longest_text_it_accepts(self):
        def filler(length):
            return ("motor vehicle repair workshop and panel beaters " * 9)[:length].strip()

        p = Proposal(**{name: filler(limit) for name, limit in brief.PRINTABLE_LENGTH.items()},
                     zone_code="RU5", floor_area_sqm=123456.5, development_type="change of use",
                     development_characteristics=["bushfire_prone"], bushfire=True)
        assert len(open_questions(p)) >= 10
        assert "Get quotes." in words(draw(p))

    def test_what_is_left_off_is_counted_on_the_page(self):
        text = words(draw(Proposal(**CAFE), also=[f"Is this question {n} long enough?" for n in range(40)]))
        shown = text.count("long enough?")
        assert 0 < shown < 40
        assert f"{40 - shown} more in the full brief" in text

    def test_nothing_runs_off_the_paper(self):
        p = Proposal(proposed_use="x" * 80, property_address="y" * 120, zone_code="E2")
        with fitz.open(stream=draw(p)) as doc:
            for block in doc[0].get_text("blocks"):
                assert block[0] >= 30 and block[2] <= doc[0].rect.width - 30
                assert block[3] <= doc[0].rect.height - 20

    def test_text_that_cannot_fit_is_refused_not_shrunk(self):
        page = brief.sheet(Proposal(proposed_use="cafe"), DUTY_PLANNER_QUESTIONS)
        page["questions"] = page["questions"] * 4
        with pytest.raises(brief_page.DoesNotFit):
            brief_page.render(page)

    def test_the_text_is_big_enough_to_read(self):
        with fitz.open(stream=draw(Proposal(**CAFE))) as doc:
            sizes = {round(span["size"], 1) for block in doc[0].get_text("dict")["blocks"]
                     for line in block.get("lines", []) for span in line["spans"]}
        assert min(sizes) >= 8, "only the two lines at the foot are under 9"
        assert min(brief_page.SIZES) >= 9


class TestWhatIsOnIt:
    def test_the_questions_match_the_full_brief_in_order(self, public):
        summary, _ = ask(**CAFE)
        full = [q["key"] for q in open_questions(Proposal(**CAFE))]
        first = [brief._on_paper(q, Proposal(**CAFE)) for q in DUTY_PLANNER_QUESTIONS
                 if q["key"] in full[:brief.QUESTIONS_IN_THE_SESSION]]
        assert summary["questions_on_the_page"] == first

    @pytest.mark.parametrize("question", DUTY_PLANNER_QUESTIONS, ids=lambda q: q["key"])
    def test_every_question_prints_with_its_blanks_filled(self, question):
        for p in (Proposal(**CAFE), Proposal(proposed_use="cafe")):
            text = brief._on_paper(question, p)
            assert "{" not in text
            assert " X" not in text and "Xm" not in text, "a placeholder meant for the reader"

    def test_braces_someone_types_are_only_text(self):
        assert "{oops}" in words(draw(Proposal(proposed_use="{oops}", existing_use="{0}")))

    def test_there_is_room_to_write_every_answer(self):
        placed = brief_page._fit(brief.sheet(Proposal(**CAFE), open_questions(Proposal(**CAFE))))
        assert placed.answer >= brief_page.ANSWER_MIN

    def test_the_contribution_is_the_one_the_fee_tool_gives(self, call):
        fees = call("calculate_da_fees", {
            "development_cost": 0, "development_type": "cafe", "gross_floor_area_m2": 80,
            "existing_use": "office"})
        net = fees["parts"]["section_7_11_contributions"]["net_contribution"]
        text = words(draw(Proposal(**CAFE)))
        assert f"${net['urban']:,.0f} (urban)" in text
        assert f"${net['rural_north']:,.0f} (rural)" in text
        assert "Policy 11.3.3 applies (question 5)" in text

    @pytest.mark.parametrize("stated", ["rural", "rural_village", "rural_north"])
    def test_a_stated_catchment_gives_one_figure(self, stated):
        text = words(draw(Proposal(**CAFE, catchment=stated)))
        assert "About $14,846 on the increase" in text
        assert "(urban)" not in text

    def test_a_shop_becoming_a_cafe_owes_nothing(self):
        assert "Nil, if Council accepts" in words(draw(Proposal(**{**CAFE, "existing_use": "shop"})))

    def test_a_use_with_no_rate_is_not_given_one(self):
        text = words(draw(Proposal(proposed_use="gym", existing_use="warehouse", zone_code="E2",
                                   development_type="change of use", floor_area_sqm=225)))
        assert "no set rate for this use" in text

    def test_no_floor_area_gives_the_rate(self):
        assert "per 100m2 of floor area" in words(draw(Proposal(proposed_use="cafe", zone_code="E2")))

    def test_a_venue_is_told_to_ask_about_noise(self):
        text = words(draw(Proposal(proposed_use="small bar with live music", zone_code="E2")))
        assert "Which noise criteria must the acoustic report meet?" in text
        assert "noise criteria" not in words(draw(Proposal(**CAFE)))


class TestTheUseAndTheZone:
    def test_an_unknown_zone_is_the_first_question(self):
        text = words(draw(Proposal(**CAFE)))
        assert "First: What zone is this address in" in text

    def test_a_prohibited_use_is_said_before_anything_else(self):
        text = words(draw(Proposal(proposed_use="warehouse", zone_code="R2")))
        assert "First: The LEP land use table prohibits this use in R2" in text

    def test_a_permitted_use_has_no_extra_question(self):
        text = words(draw(Proposal(**CAFE, zone_code="E2")))
        assert "permits this use with consent" in text and "First:" not in text

    @pytest.mark.parametrize("use", ["zzzz", "fitout"])
    def test_a_word_it_cannot_place_is_not_called_allowed(self, use):
        text = words(draw(Proposal(proposed_use=use, zone_code="E2")))
        assert "is not settled" in text and "Which defined land use term" in text

    def test_flood_is_never_ruled_out(self):
        for flood in (None, False):
            assert "Flood: ask Council" in words(draw(Proposal(**CAFE, flood=flood)))


class TestWhoseItIs:
    def test_it_says_it_is_not_councils(self):
        text = words(draw(Proposal(**CAFE)))
        assert "independent tool. Not made, reviewed or endorsed by Lismore City Council" in text
        assert "does not bind it" in text

    def test_an_old_fee_scale_is_marked_on_the_paper(self, monkeypatch):
        monkeypatch.setattr(brief, "schedule_status", lambda: {"status": "OUT OF DATE"})
        assert "OUT OF DATE" in words(draw(Proposal(**CAFE)))


class TestHowItIsHandedOver:
    def test_the_public_server_attaches_it_and_keeps_nothing(self, public, monkeypatch):
        def refuse(*_):
            raise AssertionError("the public server wrote a file")

        monkeypatch.setattr("lismore_da_mcp.tools.readiness._save", refuse)
        summary, pdf = ask(**CAFE)
        assert pdf.startswith(b"%PDF")
        assert summary["output_filename"] == "duty-planner-brief-cafe.pdf"
        assert "output_path" not in summary

    def test_whoever_reads_the_answer_is_told_to_give_out_this_page(self, public):
        """Asked for "a one-page PDF brief", Claude made a page of its own from the data."""
        summary, _ = ask(**CAFE)
        first, words_first = next((k, v) for k, v in summary.items() if k != "success")
        assert first == "do_this"
        assert summary["output_filename"] in words_first and "Do not make another PDF" in words_first

    def test_asking_for_a_page_leads_to_the_pdf_format(self):
        tool = registered()["prepare_prelodgement_brief"]
        for told in (tool.description, tool.schema["properties"]["format"]["description"], INSTRUCTIONS):
            told = " ".join(told.split())
            assert "as it is" in told and "PDF" in told and re.search(r"format ['\"]pdf|Use 'pdf'", told)

    def test_the_text_brief_says_where_the_page_is_without_printing_it(self):
        printed, note = asyncio.run(srv.call_tool("prepare_prelodgement_brief", {"proposed_use": "cafe"}))
        assert "format 'pdf'" in note.text
        assert "assistant, not part" not in printed.text

    def test_locally_it_is_saved_whole(self, monkeypatch, tmp_path):
        monkeypatch.setattr(config, "DOCS_DIR", tmp_path)
        summary, pdf = ask(**{**CAFE, "proposed_use": "../../café & bar"})
        assert pdf is None
        saved = Path(summary["output_path"])
        assert saved.parent == tmp_path / "output"
        assert [f.name for f in saved.parent.iterdir()] == ["duty-planner-brief-caf-bar.pdf"]
        assert "café & bar" in words(saved.read_bytes())

    def test_an_unusual_character_prints_and_stays_small(self):
        pdf = draw(Proposal(proposed_use="cafe 茶"))
        assert "茶" in words(pdf)
        assert len(pdf) < 200_000

    def test_text_too_long_to_print_is_refused_by_name(self, public):
        summary, pdf = ask(proposed_use="cafe " * 30)
        assert pdf is None
        assert "proposed_use may be 80 characters" in summary["error"]

    def test_an_unknown_format_is_refused(self, call):
        assert "Unknown format" in call("prepare_prelodgement_brief",
                                        {"proposed_use": "cafe", "format": "docx"})["error"]

    def test_text_is_still_the_default(self, call):
        assert call("prepare_prelodgement_brief", {"proposed_use": "cafe"}).startswith("PRE-LODGEMENT")
