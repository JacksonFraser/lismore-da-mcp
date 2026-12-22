"""Every input has a size limit, whether or not its schema says so. ROADMAP.md R1.

A 100KB `land_use` held the server for seconds and came back twice in the answer.
"""

import asyncio
import json
import time

import pytest

from lismore_da_mcp import registry
from lismore_da_mcp.transport import _BodyLimitMiddleware

LONG = "cafe " * 20_000


def _filled(tool, **extra):
    """The tool's required arguments, with something in each."""
    schema = tool.schema
    values = {"string": "cafe", "number": 1, "integer": 1, "boolean": True, "array": []}
    return {**{r: values[schema["properties"][r]["type"]] for r in schema.get("required", [])},
            **extra}


def _properties(kind):
    return [(name, prop) for name, tool in registry.registered().items()
            for prop, spec in tool.schema["properties"].items() if spec.get("type") == kind]


class TestNoArgumentIsUnbounded:
    @pytest.mark.parametrize("name,prop", _properties("string"))
    def test_strings(self, name, prop):
        args = _filled(registry.get(name), **{prop: "a" * 6_000})
        assert "too long" in registry.validate_arguments(name, args)["error"]

    @pytest.mark.parametrize("name,prop", _properties("array"))
    def test_arrays(self, name, prop):
        many = _filled(registry.get(name), **{prop: ["a"] * 101})
        long = _filled(registry.get(name), **{prop: ["a" * 6_000]})
        for args in (many, long):
            assert "too long" in registry.validate_arguments(name, args)["error"]

    @pytest.mark.parametrize("name,prop", _properties("number") + _properties("integer"))
    def test_numbers(self, name, prop):
        args = _filled(registry.get(name), **{prop: 10**11})
        assert "allowed range" in registry.validate_arguments(name, args)["error"]


class TestTheRefusal:
    @pytest.mark.parametrize("name,args", [
        ("check_permissibility", {"land_use": LONG, "zone_code": "E2"}),
        ("search_dcp", {"query": LONG}),
        ("get_definition", {LONG: "x"}),
        ("nothing_by_this_name", {"x": LONG}),
    ])
    def test_it_is_quick_and_short(self, call, name, args):
        started = time.perf_counter()
        result = call(name, args)
        assert time.perf_counter() - started < 1
        assert "error" in result
        assert len(json.dumps(result)) < 2_000

    def test_it_names_the_limit(self, call):
        result = call("get_definition", {"term": "a" * 501})
        assert "500 characters" in result["error"]
        assert "501" in result["error"]

    def test_the_longest_ordinary_value_passes(self):
        assert registry.validate_arguments("search_dcp", {"query": "a" * 500}) is None

    def test_no_answer_holds_infinity(self, call):
        result = call("calculate_da_fees", {"development_cost": 1e308})
        assert "allowed range" in result["error"]

    def test_a_description_of_the_works_may_be_long(self):
        spec = registry.get("fill_see_pdf").schema["properties"]["building_description"]
        assert spec["maxLength"] == 5000


class TestTheBody:
    @staticmethod
    def _send(chunks, headers=()):
        seen, sent = [], []

        async def app(_scope, receive, send):
            while True:
                message = await receive()
                seen.append(message.get("body", b""))
                if not message.get("more_body"):
                    break
            await send({"type": "http.response.start", "status": 200, "headers": []})

        queue = [{"type": "http.request", "body": c, "more_body": i < len(chunks) - 1}
                 for i, c in enumerate(chunks)]

        async def receive():
            return queue.pop(0)

        async def send(message):
            sent.append(message)

        scope = {"type": "http", "path": "/mcp", "headers": list(headers)}
        asyncio.run(_BodyLimitMiddleware(app, max_bytes=100)(scope, receive, send))
        return b"".join(seen), sent[0]["status"]

    def test_an_ordinary_body_arrives_whole(self):
        assert self._send([b"a" * 40, b"b" * 40]) == (b"a" * 40 + b"b" * 40, 200)

    def test_a_declared_length_is_refused_unread(self):
        assert self._send([b"a"], [(b"content-length", b"101")]) == (b"", 413)

    def test_an_undeclared_one_is_counted(self):
        assert self._send([b"a" * 60, b"a" * 60]) == (b"", 413)

    def test_the_public_app_uses_it(self):
        from lismore_da_mcp.transport import build_http_app

        assert isinstance(build_http_app().app, _BodyLimitMiddleware)
