from copy import deepcopy

import pytest

from alloy_query.length_units.contracts import StageInputError
from alloy_query.length_units.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "spans": [
        {"kind": "grade", "raw": "6063", "start": 0, "end": 4},
        {"kind": "temper", "raw": "T5", "start": 5, "end": 7},
        {"kind": "length", "raw": "2.5m", "start": 15, "end": 19},
    ],
    "min_mm": 2500,
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_length_units_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "requested_mm") == 2500
    assert value_at(data, "length_state") == "measured"
    assert value_at(data, "length_choices") == [2500]
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_equivalent_units_share_length(inputs):
    change = {
        "spans": [
            {"kind": "length", "raw": "250cm", "start": 0, "end": 5},
            {"kind": "length", "raw": "2.5m", "start": 6, "end": 10},
        ]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "length_choices") == [2500]
    assert value_at(data, "requested_mm") == 2500
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_fractional_mm_cannot_undercut_length(inputs):
    change = {"spans": [{"kind": "length", "raw": "2500.01mm", "start": 0, "end": 9}]}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "requested_mm") == 2501
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_distinct_lengths_require_clarification(inputs):
    change = {
        "spans": [
            {"kind": "length", "raw": "2.5m", "start": 0, "end": 4},
            {"kind": "length", "raw": "2.7m", "start": 5, "end": 9},
        ]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "requested_mm") == None
    assert value_at(data, "length_state") == "multiple"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_spans_is_a_contract_failure(inputs):
    inputs.pop("spans")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "length_units"
    assert invalid.value.fields == [{"field": "spans", "kind": "missing"}]
    assert "spans" in schema()["required"]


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
