"""A tool that fails still answers, and writes nothing the caller sent to the log. ROADMAP.md R4."""

import asyncio
import dataclasses
import json
import logging

import mcp.types as types
import pytest

from lismore_da_mcp import fees, registry, server

ADDRESS = "99 Private Lane, Lismore"


@pytest.fixture
def broken(monkeypatch):
    """`get_zone_info`, raising with the caller's argument in the message."""
    def handler(arguments):
        raise RuntimeError(f"cannot read {arguments['zone_code']}")

    monkeypatch.setitem(registry._REGISTRY, "get_zone_info",
                        dataclasses.replace(registry.get("get_zone_info"), handler=handler))


def _sdk(name, arguments):
    return asyncio.run(server._on_call_tool(
        None, types.CallToolRequestParams(name=name, arguments=arguments)))


class TestTheCallerGetsAnAnswer:
    def test_it_names_the_tool_and_what_to_do(self, broken):
        result = _sdk("get_zone_info", {"zone_code": "E2"})
        payload = json.loads(result.content[0].text)
        assert result.is_error
        assert payload["error"].startswith("get_zone_info failed")
        assert "Do not read it as a no" in payload["what_this_means"]
        assert "Duty Planner" in payload["do_this"]

    def test_the_exception_is_not_in_it(self, broken):
        assert ADDRESS not in _sdk("get_zone_info", {"zone_code": ADDRESS}).content[0].text


class TestTheLog:
    def test_what_and_where_but_never_the_message(self, broken, caplog):
        with caplog.at_level(logging.DEBUG):
            _sdk("get_zone_info", {"zone_code": ADDRESS})
        assert "error_type=RuntimeError" in caplog.text
        assert ADDRESS not in caplog.text
        assert "cannot read" not in caplog.text

    def test_the_line_in_this_package(self, monkeypatch, caplog):
        monkeypatch.setattr(fees, "calculate_da_fee", lambda *a, **k: 1 / 0)
        with caplog.at_level(logging.DEBUG):
            assert _sdk("calculate_da_fees", {"development_cost": 50_000}).is_error
        assert "error_type=ZeroDivisionError" in caplog.text
        assert "error_at=" in caplog.text
        assert ".py:" in caplog.text


class TestWhatCountsAsAnError:
    @pytest.mark.parametrize("name,arguments", [
        ("get_zone_info", {}), ("get_zone_info", {"colour": "red"}), ("no_such_tool", {})])
    def test_a_refused_call(self, name, arguments):
        assert _sdk(name, arguments).is_error

    @pytest.mark.parametrize("name,arguments", [
        ("get_zone_info", {"zone_code": "E2"}),
        ("get_definition", {"term": "zzzz"}),
    ])
    def test_an_answer_even_when_it_is_that_we_do_not_know(self, name, arguments):
        assert not _sdk(name, arguments).is_error
