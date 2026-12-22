"""The website says what the app says, and carries nothing it does not need."""

import re
import sys
from html import unescape
from pathlib import Path

import fitz
import pytest
from starlette.testclient import TestClient

from lismore_da_mcp import brief
from lismore_da_mcp.readiness import open_questions
from lismore_da_mcp.registry import registered
from lismore_da_mcp.tools.readiness import _proposal
from lismore_da_mcp.transport import SITE_FILES, build_http_app

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "scripts"))

import build_site  # noqa: E402

PAGE = (SITE / "index.html").read_text(encoding="utf-8")
WORDS = " ".join(unescape(re.sub(r"<style>.*?</style>|<[^>]+>", " ", PAGE, flags=re.S)).split())


@pytest.fixture
def client():
    return TestClient(build_http_app())


class TestTheSamples:
    def test_the_page_is_what_the_tools_say_today(self):
        assert build_site.build() == PAGE, "Run: PYTHONPATH=src python scripts/build_site.py"

    def test_words_the_tool_did_not_say_are_refused(self):
        answer = build_site.Answer("check_permissibility", land_use="cafe", zone_code="E4")
        assert answer.quote(answer.data["detail"])
        with pytest.raises(ValueError, match="not something the tool said"):
            answer.quote("A cafe is fine here.")

    def test_a_sample_the_tool_refuses_is_not_published(self):
        with pytest.raises(ValueError, match="refused the sample"):
            build_site.Answer("check_permissibility", land_use="cafe")

    def test_the_drawing_agrees_with_the_answers(self):
        """The labels on the picture are typed, so they are checked here."""
        parking = build_site._parking()
        assert f"{parking.figures[0][0]} or {parking.figures[1][0]}, by area" in WORDS
        cafe = build_site.Answer("check_permissibility", land_use="cafe", zone_code="E2")
        assert cafe.data["permissibility"] == "permitted_with_consent"
        sign = build_site.Answer("get_signage_requirements", sign_type="under awning")
        assert sign.data["do_you_need_an_application"]["pathway"] == "exempt"

    def test_the_sample_brief_asks_what_the_app_asks_today(self):
        """The PDF is a copy of a live answer, so nothing else would notice it going out of date."""
        with fitz.open(SITE / "sample-brief.pdf") as doc:
            printed = " ".join(" ".join(page.get_text() for page in doc).split())
        proposal, _ = _proposal({"proposed_use": "cafe", "property_address": "135 Keen Street, Lismore",
                                 "zone_code": "E2"})
        sheet = brief.sheet(proposal, open_questions(proposal))
        assert len(sheet["questions"]) == brief.QUESTIONS_IN_THE_SESSION
        for text in [q["ask"] for q in sheet["questions"]] + sheet["also"] + [v for _, v in sheet["charges_known"]]:
            assert text.replace("²", "2") in printed.replace("²", "2")


class TestWhatIsOnThePage:
    def test_whose_it_is(self):
        assert "An independent tool, not Lismore City Council's." in WORDS
        assert "did not make, review or endorse it" in WORDS

    def test_no_tool_or_argument_names(self):
        """They mean nothing to somebody opening a shop."""
        assert not [name for name in registered() if name in WORDS]
        assert not re.findall(r"\b[a-z]+_[a-z_]+\b", WORDS)
        assert "repository" not in WORDS

    def test_nothing_runs_and_nothing_is_sent(self):
        assert not re.search(r"<(script|form|iframe)\b", PAGE)
        # The one control is the dark switch, which is only styling.
        assert re.findall(r"<input[^>]*>", PAGE) == ['<input type="checkbox" id="dark" autocomplete="off">']
        # What the page loads by itself, as against what a person may follow.
        loaded = re.findall(r'(?:src=|url\(|<link[^>]*href=)"?([^")\s>]+)', PAGE)
        assert loaded
        assert all(source.startswith("data:") or f"/{source}" in SITE_FILES for source in loaded)

    def test_links_on_the_page_land_somewhere(self):
        ids = set(re.findall(r'id="([^"]+)"', PAGE))
        for link in re.findall(r'<a[^>]*href="([^"]+)"', PAGE):
            assert link.startswith("https://") or link[1:] in ids or f"/{link}" in SITE_FILES


class TestLightByDefault:
    def test_the_device_does_not_choose(self):
        assert "prefers-color-scheme" not in PAGE
        assert ":root{color-scheme:light;" in PAGE

    def test_the_switch_changes_every_colour_but_the_shared_ones(self):
        light, dark = (set(re.findall(r"(--[a-z0-9-]+):", block)) for block in (
            re.search(r":root\{(.*?)\}", PAGE, re.S).group(1),
            re.search(r":root:has\(#dark:checked\)\{(.*?)\}", PAGE, re.S).group(1)))
        assert dark < light
        assert light - dark == {"--on-deep"}


class TestServingIt:
    @pytest.mark.parametrize("path,kind", [
        ("/", "text/html"), ("/sample-brief.pdf", "application/pdf"), ("/sample-brief.png", "image/png")])
    def test_each_file(self, client, path, kind):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith(kind)
        assert "default-src 'none'" in response.headers["content-security-policy"]

    @pytest.mark.parametrize("path", ["/template.html", "/index.html", "/..%2fpyproject.toml", "/README.md"])
    def test_nothing_else_in_the_folder(self, client, path):
        assert client.get(path).status_code == 404

    def test_the_app_is_still_where_it_was(self, client):
        assert client.get("/health").text == "ok"
        assert "commit" in client.get("/version").json()
