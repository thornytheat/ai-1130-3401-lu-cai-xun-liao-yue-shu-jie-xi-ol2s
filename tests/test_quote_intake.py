from copy import deepcopy

import pytest

from alloy_query.quote_intake.contracts import StageInputError
from alloy_query.quote_intake.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "matches": [{"sku": "SQ-07", "trim_mm": 500}],
    "designation": "identified",
    "requested_mm": 2500,
    "length_state": "measured",
    "shape": "square",
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_quote_intake_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "decision") == "quote"
    assert value_at(data, "handoff.sku") == "SQ-07"
    assert value_at(data, "trim_mm") == 500
    assert value_at(data, "handoff.desk") == "quote-desk"
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_clear_constraint_with_no_material_routes_to_sourcing(inputs):
    change = {"matches": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "decision") == "source"
    assert value_at(data, "handoff.desk") == "procurement"
    assert value_at(data, "handoff.sku") == None
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_unresolved_temperature_stops_material_quote(inputs):
    change = {"designation": "ambiguous"}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "decision") == "clarify"
    assert value_at(data, "handoff.sku") == None
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_report_prefers_least_trim(inputs):
    change = {
        "matches": [{"sku": "TH-8", "trim_mm": 125}, {"sku": "TH-9", "trim_mm": 110}]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "decision") == "quote"
    assert value_at(data, "handoff.sku") == "TH-9"
    assert value_at(data, "trim_mm") == 110
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_matches_is_a_contract_failure(inputs):
    inputs.pop("matches")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "quote_intake"
    assert invalid.value.fields == [{"field": "matches", "kind": "missing"}]
    assert "matches" in schema()["required"]


def test_reinspection_preserves_the_original_document(inputs):
    original = deepcopy(inputs)
    first = inspect(inputs)
    reordered = dict(reversed(tuple(inputs.items())))
    second = inspect({**reordered, "unrelated_document_reference": "R-extern"})
    assert first == second
    assert inputs == original
    assert len(first["input_sha256"]) == 64
    assert len(first["output_sha256"]) == 64


def test_result_edits_do_not_contaminate_a_second_review(inputs):
    prior = inspect(inputs)
    expected = deepcopy(prior)
    prior["data"].clear()
    prior["observations"].clear()
    assert inspect(inputs) == expected
    assert set(expected["inputs"]) == inputs.keys()
