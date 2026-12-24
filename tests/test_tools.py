"""Tool surface: schemas, validation, and one valid call per tool.

The point of the smoke pass is that the structural refactor in IMPROVEMENT_PLAN
Phase 2 has something to move against — every tool reachable, returning parseable
output, with schema and handler in agreement.
"""

import json

import pytest

from lismore_da_mcp.registry import read_sent_as_text, registered
from lismore_da_mcp.server import TOOL_SCHEMAS, TOOLS, ZONES, validate_arguments

TOOL_NAMES = sorted(t.name for t in TOOLS)

# The zones that have a land use table in Lismore LEP 2012, read off the LEP text
# (documents/lep/lep-2012-nsw-full.txt). This is the authoritative set for this LGA.
LISMORE_ZONES = [
    "RU1", "RU2", "RU3", "RU5",
    "R1", "R2", "R3", "R5",
    "E1", "E2", "E3", "E4", "MU1",
    "SP2", "RE1", "RE2",
    "C1", "C2", "C3",
    "W1", "W2",
]

# One valid argument set per tool. Kept explicit rather than generated, so that a
# renamed argument breaks a test instead of being silently accommodated.
VALID_ARGS = {
    "get_parking_rates": {"development_type": "restaurant"},
    "get_zone_info": {"zone_code": "R2"},
    "calculate_da_fees": {"development_cost": 250000},
    "get_flood_requirements": {"development_type": "residential"},
    "get_heritage_requirements": {"heritage_status": "conservation_area", "works": ["new sign"]},
    "get_village_requirements": {"village": "Nimbin", "precinct": "commercial"},
    "get_commercial_requirements": {"precinct": "cbd", "work_type": "new_building"},
    "get_waste_requirements": {"development_type": "cafe", "floor_area_m2": 80},
    "get_contact_info": {},
    "search_dcp": {"query": "setback", "chapter": "chapter-1"},
    "read_dcp_section": {"chapter": "chapter-7-off-street-carparking.pdf", "start_page": 1, "end_page": 1},
    "list_documents": {},
    "get_da_checklist": {"development_type": "dwelling"},
    "list_parking_types": {},
    "get_signage_requirements": {"sign_type": "wall_sign"},
    "list_signage_types": {},
    "get_other_approvals": {"proposed_use": "cafe"},
    "list_other_approvals": {},
    "get_assessment_timeline": {},
    "check_da_readiness": {"proposed_use": "cafe", "development_type": "change of use"},
    "prepare_prelodgement_brief": {"proposed_use": "cafe", "development_type": "change of use"},
    "list_zones": {},
    "get_definition": {"term": "dwelling house"},
    "check_permissibility": {"zone_code": "R2", "land_use": "dwelling houses"},
    # Answered from the canned upstream responses in conftest, not the network.
    "lookup_zone_by_address": {"address": "12 Keen Street, Lismore"},
    "lookup_site_constraints": {"address": "12 Keen Street, Lismore"},
    "find_precedents": {"proposed_use": "cafe"},
    "what_could_open_here": {"address": "12 Keen Street, Lismore"},
    "site_history": {"address": "133 Keen Street, Lismore"},
    "get_setback_requirements": {"setback_type": "front"},
    "check_referrals": {"development_characteristics": ["bushfire"]},
    "get_see_template": {"section": "site_description"},
    "get_residential_standards": {"standard_type": "site_coverage"},
    "list_definitions": {},
    "generate_see_draft": {
        "property_address": "12 Keen Street, Lismore NSW 2480",
        "zone_code": "R2",
        "proposed_use": "dwelling house",
        "development_type": "dwelling",
        "floor_area_sqm": 180,
    },
    "preview_see_form": {
        "applicant_name": "A Person",
        "minor_development_type": "dwelling_single_storey",
        "property_address": "12 Keen Street, Lismore NSW 2480",
        "lot_dp": "Lot 12 DP 758651",
        "zone_code": "R2",
        "proposed_use": "dwelling house",
        "development_type": "dwelling",
        "floor_area_sqm": 180,
    },
    # fill_see_pdf writes a file; covered separately so it can clean up after itself.
}


class TestRegistry:
    def test_every_tool_has_a_schema(self):
        assert set(TOOL_SCHEMAS) == set(TOOL_NAMES)

    def test_no_duplicate_tool_names(self):
        names = [t.name for t in TOOLS]
        assert len(names) == len(set(names))

    def test_every_tool_has_a_description(self):
        assert [t.name for t in TOOLS if not (t.description or "").strip()] == []

    def test_required_arguments_are_declared_properties(self):
        for tool in TOOLS:
            props = set(tool.input_schema.get("properties", {}))
            required = set(tool.input_schema.get("required", []))
            assert required <= props, f"{tool.name}: {required - props} required but not declared"

    def test_smoke_coverage_is_complete(self):
        """Fails when a tool is added without a smoke case."""
        uncovered = set(TOOL_NAMES) - set(VALID_ARGS) - {"fill_see_pdf"}
        assert uncovered == set()


class TestValidation:
    def test_unknown_tool_rejected(self):
        error = validate_arguments("no_such_tool", {})
        assert error and "Unknown tool" in error["error"]

    def test_unknown_argument_rejected(self):
        error = validate_arguments("get_zone_info", {"zone": "R2"})
        assert error and "Unrecognised" in error["error"]
        assert "zone_code" in error["accepted_arguments"]

    def test_missing_required_rejected(self):
        error = validate_arguments("get_zone_info", {})
        assert error and "Missing" in error["error"]

    def test_empty_string_treated_as_missing(self):
        """A blank land_use once produced 'permitted without consent'."""
        error = validate_arguments("check_permissibility", {"zone_code": "R2", "land_use": "   "})
        assert error is not None

    def test_valid_arguments_accepted(self):
        assert validate_arguments("get_zone_info", {"zone_code": "R2"}) is None


class TestTypeValidation:
    """Types are checked here because nothing else checks them.

    The SDK dispatches whatever arrives without measuring it against the tool's
    schema, so a string where a number belonged reached `float()` and came back
    to the caller as a raw MCPError reading "could not convert string to float"
    — an internal traceback string standing in for an answer.
    """

    @pytest.mark.parametrize("value,received", [
        ("lots", "str"),
        ([1, 2], "list"),
        ({"a": 1}, "dict"),
    ])
    def test_wrong_type_refused(self, value, received):
        error = validate_arguments("calculate_da_fees", {"development_cost": value})
        assert error and "wrong type" in error["error"]
        assert f"expects number, received {received}" in error["error"]

    def test_boolean_is_not_a_number(self):
        """True == 1 in Python, so bool passes an isinstance check for int."""
        error = validate_arguments("calculate_da_fees", {"development_cost": True})
        assert error and "received boolean" in error["error"]

    @pytest.mark.parametrize("value", [250000, 250000.50])
    def test_int_and_float_both_satisfy_number(self, value):
        assert validate_arguments("calculate_da_fees", {"development_cost": value}) is None

    def test_string_argument_refuses_a_number(self):
        error = validate_arguments("get_zone_info", {"zone_code": 123})
        assert error and "expects string, received int" in error["error"]

    def test_integer_argument_refuses_a_string(self):
        error = validate_arguments("read_dcp_section", {
            "chapter": "chapter-7-off-street-carparking.pdf",
            "start_page": "x",
            "end_page": 1,
        })
        assert error and "start_page expects integer" in error["error"]

    @pytest.mark.parametrize("sent,held", [
        ("800", 800), (" 800 ", 800), ("62.5", 62.5), ("0", 0), ("-5", -5)])
    def test_a_number_sent_as_text_is_the_number(self, sent, held):
        """What a client sends for an argument its copy of the tool list does not have."""
        got = read_sent_as_text("prepare_prelodgement_brief", {"weekly_rent": sent})["weekly_rent"]
        assert got == held and not isinstance(got, str)

    @pytest.mark.parametrize("sent", ["$800", "1,000", "1e5", "800 a week", "", "nan", "Infinity", "8" * 30, "٨٠٠"])
    def test_anything_that_has_to_be_read_is_still_refused(self, call, sent):
        assert read_sent_as_text("prepare_prelodgement_brief", {"weekly_rent": sent})["weekly_rent"] == sent
        assert "wrong type" in call("prepare_prelodgement_brief", {"proposed_use": "cafe", "weekly_rent": sent})["error"]

    def test_a_part_number_is_not_a_whole_one(self):
        assert read_sent_as_text("check_da_readiness", {"seats": "2.5"})["seats"] == "2.5"

    def test_yes_no_and_lists_too_and_words_are_left_alone(self):
        got = read_sent_as_text("check_da_readiness", {
            "contravenes_development_standard": "false", "documents_prepared": '["site plan", "SEE"]',
            "proposed_use": "800"})
        assert got == {"contravenes_development_standard": False, "documents_prepared": ["site plan", "SEE"],
                       "proposed_use": "800"}
        assert read_sent_as_text("check_da_readiness", {"documents_prepared": "[site plan"}) == {
            "documents_prepared": "[site plan"}

    def test_the_same_answer_either_way_and_the_same_limits(self, call):
        as_text, as_number = (call("prepare_prelodgement_brief", {"proposed_use": "cafe", "weekly_rent": rent})
                              for rent in ("800", 800))
        assert "$800 a week" in as_text and as_text == as_number
        assert "at least 1" in call("prepare_prelodgement_brief", {"proposed_use": "cafe", "weekly_rent": "-5"})["error"]

    def test_array_argument_accepts_a_list(self):
        assert validate_arguments(
            "check_referrals", {"development_characteristics": ["bushfire"]}
        ) is None

    def test_every_declared_type_is_one_this_checker_knows(self):
        """A schema type with no entry in _JSON_TYPES is silently unchecked."""
        from lismore_da_mcp.registry import _JSON_TYPES

        unknown = {
            f"{name}.{argument}={spec['type']}"
            for name, tool in registered().items()
            for argument, spec in tool.schema.get("properties", {}).items()
            if isinstance(spec.get("type"), str) and spec["type"] not in _JSON_TYPES
        }
        assert unknown == set()

    def test_array_elements_are_checked_against_items(self):
        """`items` was declared on all five array arguments and enforced on none,
        so a list of the wrong thing read as validated. Each is a list of phrases
        the handler calls string methods on, and a stray int surfaced as an
        uncaught AttributeError."""
        error = validate_arguments(
            "check_da_readiness",
            {"proposed_use": "cafe", "documents_prepared": ["site plan", 5, None]},
        )
        assert error and "documents_prepared[1] expects string, received int" in error["error"]


class TestDomainValidation:
    """ROADMAP.md S2. A type check alone accepts values with no meaning.

    `gross_floor_area_m2: -80` returned a budget of $420 where `+80` returned
    $16,501 — a sign flip silently deleting the largest charge in the answer,
    while the total went on reading like a total. That is worse than a refused
    call, because nothing about it looks wrong.
    """

    @pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
    def test_non_finite_numbers_are_refused(self, value):
        """`json.loads` accepts Infinity and NaN, so these arrive over the wire.
        `inf` raised an uncaught OverflowError out of fees.py and `nan` an
        UnboundLocalError, since every bracket comparison against NaN is false."""
        error = validate_arguments("calculate_da_fees", {"development_cost": value})
        assert error and "not a finite number" in error["error"]

    def test_a_negative_cost_is_refused(self):
        error = validate_arguments("calculate_da_fees", {"development_cost": -5000})
        assert error and "must be at least 0" in error["error"]

    def test_the_sign_flip_that_deleted_a_contribution(self):
        """The case S2 measured, at the gate rather than in the answer."""
        error = validate_arguments("calculate_da_fees", {
            "development_cost": 50000,
            "development_type": "cafe",
            "gross_floor_area_m2": -80,
            "catchment": "urban",
        })
        assert error and "gross_floor_area_m2 must be at least 0" in error["error"]

    def test_a_page_number_below_one_is_refused(self):
        error = validate_arguments("read_dcp_section", {
            "chapter": "chapter-7-off-street-carparking.pdf", "start_page": 0,
        })
        assert error and "start_page must be at least 1" in error["error"]

    def test_zero_is_still_accepted_where_it_means_something(self):
        """`development_cost: 0` is the documented way to say 'change of use, no
        works', so the bound is 'at least 0' and not 'above 0'."""
        assert validate_arguments("calculate_da_fees", {"development_cost": 0}) is None

    def test_every_numeric_argument_declares_a_minimum(self):
        """The same shape as the `_JSON_TYPES` test above, and for the same
        reason: an unbounded number is one this gate cannot refuse, and every
        one of them feeds a fee, an area or a count where a negative is
        meaningless."""
        unbounded = {
            f"{name}.{argument}"
            for name, tool in registered().items()
            for argument, spec in tool.schema.get("properties", {}).items()
            if spec.get("type") in ("number", "integer") and "minimum" not in spec
        }
        assert unbounded == set()

    def test_no_schema_declares_a_constraint_that_is_not_enforced(self):
        """The generalisation of the two tests above, and the one that matters
        most going forward.

        A declared-but-unchecked keyword is worse than an absent one: it
        documents itself to the caller as a constraint and is worth nothing.
        This is how `items` sat on five array arguments enforcing nothing. To
        add a keyword to a schema, teach `validate_arguments` to honour it
        first, then add it here.
        """
        from lismore_da_mcp.registry import _ENFORCED_KEYWORDS

        unenforced = {
            f"{name}.{argument}.{keyword}"
            for name, tool in registered().items()
            for argument, spec in tool.schema.get("properties", {}).items()
            for keyword in spec
            if keyword not in _ENFORCED_KEYWORDS
        }
        assert unenforced == set()


class TestSmoke:
    @pytest.mark.parametrize("name", sorted(VALID_ARGS))
    def test_tool_returns_without_raising(self, call, name):
        result = call(name, VALID_ARGS[name])
        assert result not in (None, "", {})

    @pytest.mark.parametrize("name", sorted(VALID_ARGS))
    def test_tool_reports_no_error_for_valid_input(self, call, name):
        result = call(name, VALID_ARGS[name])
        if isinstance(result, dict):
            assert "error" not in result, f"{name}: {result.get('error')}"

    @pytest.mark.parametrize("name", sorted(VALID_ARGS))
    def test_output_is_json_serialisable(self, call, name):
        json.dumps(call(name, VALID_ARGS[name]))


class TestZoneData:
    def test_listed_zones_all_resolve(self, call):
        listed = call("list_zones")
        codes = listed["zones"] if isinstance(listed, dict) and "zones" in listed else listed
        codes = [z["zone_code"] if isinstance(z, dict) else z for z in codes]
        for code in codes:
            assert call("get_zone_info", {"zone_code": code}), code

    def test_retired_codes_redirect_rather_than_fail(self, call):
        result = call("get_zone_info", {"zone_code": "B3"})
        assert result.get("redirect_to") == "E2"

    def test_retired_codes_are_not_offered_as_choices(self, call):
        """They exist to redirect a code someone already has, not to be picked.

        The not-found branch used to list all of ZONES, so failing to find a
        zone advertised B1/B2/B3/B4/IN1/IN2 as available — codes that have not
        existed since 2023.
        """
        offered = call("get_zone_info", {"zone_code": "ZZ9"})["available_zones"]
        assert not [z for z in offered if z in ("B1", "B2", "B3", "B4", "IN1", "IN2")]
        assert "E2" in offered

    def test_schema_does_not_teach_retired_codes(self):
        """The examples in the schema are what an LLM caller copies."""
        description = TOOL_SCHEMAS["get_zone_info"]["properties"]["zone_code"]["description"]
        for retired in ("'B2'", "'B3'", "'IN1'"):
            assert retired not in description

    def test_case_insensitive(self, call):
        assert call("get_zone_info", {"zone_code": "r2"})["zone_code"] == "R2"

    @pytest.mark.parametrize("zone", LISMORE_ZONES)
    def test_every_lismore_zone_present(self, zone):
        """The 21 zones with a land use table in Lismore LEP 2012.

        Derived from the LEP text itself, not from the Standard Instrument: RU4,
        RU6, R4, E5, C4 and SP1 exist in the Standard Instrument and are
        name-checked in passing by LEP clauses, but have no land use table here
        and do not apply in this LGA. Do not add them.
        """
        assert zone in ZONES

    @pytest.mark.parametrize("zone", LISMORE_ZONES)
    def test_every_zone_has_a_land_use_table(self, zone):
        entry = ZONES[zone]
        assert entry.get("name")
        assert entry.get("permitted_with_consent") or entry.get("permitted_without_consent")
        assert entry.get("prohibited"), f"{zone} has no prohibition, not even the catch-all"

    def test_no_zones_beyond_lismore_and_legacy_redirects(self):
        """Guards against re-adding Standard Instrument zones that Lismore doesn't use."""
        unexpected = {
            code for code in ZONES
            if code not in LISMORE_ZONES and not ZONES[code].get("redirect_to")
        }
        assert unexpected == set()


class TestKnownGaps:
    """Pinned as xfail so Phase 1 and 3 have executable targets."""

    def test_checklist_refuses_nonsense(self, call):
        result = call("get_da_checklist", {"development_type": "nuclear reactor"})
        assert "error" in result
        # The key changed when the tool moved from substring matching to the
        # shared resolver (PLAN.md 1.1); the behaviour did not.
        assert result["available_checklists"]
        assert result["documents_required_for_every_da"]
        # Still tells the caller what every DA needs, rather than refusing outright.
        assert result["documents_required_for_every_da"]

    @pytest.mark.parametrize("dev_type", ["dwelling", "commercial", "subdivision", "change_of_use"])
    def test_checklist_still_answers_known_types(self, call, dev_type):
        result = call("get_da_checklist", {"development_type": dev_type})
        assert "error" not in result
        assert result["additional_for_type"]

    @pytest.mark.parametrize("term,expected", [
        ("coffee shop", "cafe"),                  # synonym
        ("child care centre", "childcare_centre"),  # word-boundary difference
        ("takeaway", "take_away"),                # squashed
        ("granny flat", "secondary_dwelling"),    # applicant's word for a planning term
        ("doctors surgery", "medical_centre"),
        ("Restaurant", "restaurant"),             # case only
    ])
    def test_parking_accepts_common_phrasing(self, call, term, expected):
        result = call("get_parking_rates", {"development_type": term})
        assert "error" not in result, result.get("error")
        assert result["development_type"] == expected

    def test_parking_says_when_it_reinterpreted(self, call):
        """A silent swap would hide that the rate is for a different use."""
        result = call("get_parking_rates", {"development_type": "coffee shop"})
        assert "coffee shop" in result["interpreted_as"]

    def test_parking_exact_match_carries_no_note(self, call):
        assert "interpreted_as" not in call("get_parking_rates", {"development_type": "cafe"})

    def test_see_template_accepts_spaces(self, call):
        assert "error" not in call("get_see_template", {"section": "site description"})

    def test_catchall_prohibition_mentions_sepps(self, call):
        """A use missing from the LEP table may still have a SEPP pathway; the
        answer must not read as a settled refusal. IMPROVEMENT_PLAN 1.3."""
        result = call("check_permissibility", {"zone_code": "R2", "land_use": "secondary dwelling"})
        assert "sepp" in json.dumps(result).lower()
        assert "secondary dwelling" in result["scope_of_this_answer"].lower()

    def test_permitted_answers_carry_no_sepp_caveat(self, call):
        """The caveat belongs on refusals only — adding it everywhere would dilute it."""
        result = call("check_permissibility", {"zone_code": "R2", "land_use": "dwelling houses"})
        assert "scope_of_this_answer" not in result

    def test_preview_see_form_always_reports_success(self, call):
        """Same tool, same key on both paths — it previously returned
        success=False when it refused and omitted the key when it worked."""
        assert call("preview_see_form", VALID_ARGS["preview_see_form"])["success"] is True

    def test_preview_see_form_reports_failure_the_same_way(self, call):
        out_of_scope = {**VALID_ARGS["preview_see_form"], "minor_development_type": "shopping centre"}
        assert call("preview_see_form", out_of_scope)["success"] is False


class TestSetbackRequirements:
    """DCP Chapter 1's front setback depends on the **zone** — 6m in R1/R2/R3/RU5,
    15m in RU1/R5/E3, 28m on an RMS road.

    This class previously pinned `storeys` and `lot_configuration` driving side
    and rear setbacks, with figures like "Minimum 3m for single storey" and a
    battle-axe "5m from access handle boundary". None of those appear anywhere in
    Chapter 1 — the data was invented, and these tests were holding the
    invention in place rather than catching it. See PLAN.md item 0.6. The
    chapter sets no side or rear setback for an ordinary lot at all.
    """

    @pytest.mark.parametrize("zone,expected", [
        ("R1", "6m"), ("R2", "6m"), ("R3", "6m"), ("RU5", "6m"),
        ("RU1", "15m"), ("R5", "15m"), ("E3", "15m"),
    ])
    def test_front_setback_comes_from_the_zone(self, call, zone, expected):
        result = call("get_setback_requirements", {"setback_type": "front", "zone": zone})
        assert result["front"]["applicable"] == expected

    def test_rms_road_frontage_raises_it(self, call):
        result = call("get_setback_requirements", {
            "setback_type": "front", "zone": "RU1", "fronts_rms_road": True,
        })
        assert result["front"]["applicable"] == "28m"

    def test_corner_allotment_gets_the_secondary_road_figure(self, call):
        result = call("get_setback_requirements", {
            "setback_type": "front", "zone": "R1", "lot_configuration": "corner",
        })
        assert "3m" in result["front"]["applicable"]
        assert "A1.2" in result["front"]["acceptable_solution"]

    def test_without_a_zone_no_front_setback_is_picked(self, call):
        """Nine metres separates the two cases, so a default would be a guess
        with real consequences."""
        result = call("get_setback_requirements", {"setback_type": "front"})
        assert result["front"]["applicable"] is None
        assert result["front"]["by_zone"]

    def test_side_and_rear_report_that_the_chapter_sets_none(self, call):
        result = call("get_setback_requirements", {"setback_type": "all"})
        for kind in ("side", "rear"):
            assert result[kind]["the_dcp_sets_no_figure"] is True
            assert "A4.2" in result[kind]["performance_criterion"]

    def test_the_only_numeric_side_setback_is_scoped_to_small_lots(self, call):
        result = call("get_setback_requirements", {"setback_type": "side"})
        small_lot = result["side"]["small_lot_housing"]
        assert "0.9 metres" in small_lot["A26.3"]
        assert "400" in small_lot["applies_to"]

    def test_scope_is_stated(self, call):
        """Chapter 1 applies to residential development by use, not by zone, so a
        caller asking about a shopfront needs telling these are the wrong
        controls — except A1.4, which does reach E3."""
        result = call("get_setback_requirements", {"setback_type": "all"})
        assert "Chapter 2" in result["applies_to"] and "Chapter 3" in result["applies_to"]

    @pytest.mark.parametrize("legacy", [
        {"storeys": 2},
        {"development_type": "single_storey"},
        {"development_type": "corner_lot"},
    ])
    def test_legacy_arguments_are_accepted_and_explained(self, call, legacy):
        """They are published tool arguments, so they must not error — but they
        determine nothing, and saying so beats silently ignoring them."""
        result = call("get_setback_requirements", {"setback_type": "all", **legacy})
        assert "about_the_arguments_you_passed" in result
        assert "not in the chapter" in result["about_the_arguments_you_passed"]

    def test_unknown_setback_type_refused(self, call):
        assert "error" in call("get_setback_requirements", {"setback_type": "diagonal"})


class TestSeeMinimalCall:
    """The SEE tools declare 34-35 properties, which reads as a heavy surface.
    Only eight are required: the address and lot/DP components are parsed out of
    property_address and lot_dp, and the rest refine the answer.

    Nothing guarded that before, and the schema actively steered callers the
    other way — property_address said "prefer the separate unit/street_number/
    street/suburb fields". These tests pin the derivation so the composites stay
    a complete call.
    """

    MINIMAL = {
        "applicant_name": "A Person",
        "minor_development_type": "shed",
        "property_address": "Shop 3, 88 Keen Street, Lismore NSW 2480",
        "lot_dp": "Lot 12 Section 3 DP 758651",
        "zone_code": "R2",
        "proposed_use": "dwelling house",
        "development_type": "dwelling",
        "floor_area_sqm": 40,
    }

    def test_required_arguments_alone_produce_a_form(self, call):
        assert call("preview_see_form", self.MINIMAL)["success"] is True

    @pytest.mark.parametrize("field,expected", [
        ("address_number", "Shop 3 88"),   # one box on the form for tenancy + number
        ("street_name", "Keen Street"),
        ("suburb", "Lismore"),
        ("lot", "12"),
        ("dp", "758651"),
        ("section", "3"),
    ])
    def test_components_are_derived_from_the_composites(self, call, field, expected):
        fields = call("preview_see_form", self.MINIMAL)["text_fields"]
        assert fields[field] == expected

    def test_explicit_components_still_override(self, call):
        """The granular fields remain the correction path when a parse is wrong."""
        fields = call("preview_see_form", {
            **self.MINIMAL, "street": "Molesworth Street", "suburb": "Goonellabah",
        })["text_fields"]
        assert fields["street_name"] == "Molesworth Street"
        assert fields["suburb"] == "Goonellabah"

    def test_schema_marks_derived_fields_as_overrides(self):
        """A caller reading the schema must be able to tell which of the 34 are
        needed and which merely refine."""
        import lismore_da_mcp.server  # noqa: F401  (registers tools)
        from lismore_da_mcp.registry import get

        properties = get("preview_see_form").schema["properties"]
        derived = ("unit", "street_number", "street", "suburb",
                   "lot", "plan_type", "plan_number", "section")
        unmarked = [f for f in derived if "Optional override" not in properties[f]["description"]]
        assert unmarked == []

    def test_composite_descriptions_do_not_push_callers_to_the_components(self):
        import lismore_da_mcp.server  # noqa: F401
        from lismore_da_mcp.registry import get

        properties = get("preview_see_form").schema["properties"]
        for field in ("property_address", "lot_dp"):
            assert "Prefer the separate" not in properties[field]["description"]
            assert "normally all that is needed" in properties[field]["description"]
