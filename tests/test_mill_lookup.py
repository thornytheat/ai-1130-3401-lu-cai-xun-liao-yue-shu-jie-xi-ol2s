from copy import deepcopy

import pytest

from alloy_query.mill_lookup.contracts import StageInputError
from alloy_query.mill_lookup.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "mill_stock": [
        {
            "sku": "SQ-07",
            "grade": "6063",
            "temper": "T5",
            "shape": "square",
            "mm": 3000,
        },
        {
            "sku": "SQ-08",
            "grade": "6063",
            "temper": "T6",
            "shape": "square",
            "mm": 3200,
        },
    ],
    "shape": "square",
    "alloy_grades": ["6063"],
    "tempers": ["T5"],
    "designation": "identified",
    "requested_mm": 2500,
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_mill_lookup_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "matches.0.sku") == "SQ-07"
    assert value_at(data, "matches.0.trim_mm") == 500
    assert value_at(data, "screened.0.reason") == "grade-temper-mismatch"
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_hard_grade_mask_beats_longer_stock(inputs):
    change = {"tempers": ["T4"]}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "matches") == []
    assert value_at(data, "screened.0.reason") == "grade-temper-mismatch"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_equal_length_is_usable(inputs):
    change = {"requested_mm": 3000}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "matches.0.trim_mm") == 0
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_alternate_profile_is_unavailable(inputs):
    change = {"shape": "round"}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "matches") == []
    assert value_at(data, "screened.0.reason") == "profile-mismatch"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_mill_stock_is_a_contract_failure(inputs):
    inputs.pop("mill_stock")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "mill_lookup"
    assert invalid.value.fields == [{"field": "mill_stock", "kind": "missing"}]
    assert "mill_stock" in schema()["required"]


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
