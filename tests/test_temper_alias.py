from copy import deepcopy

import pytest

from alloy_query.temper_alias.contracts import StageInputError
from alloy_query.temper_alias.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "spans": [
        {"kind": "grade", "raw": "6063", "start": 0, "end": 4},
        {"kind": "temper", "raw": "T5", "start": 5, "end": 7},
        {"kind": "length", "raw": "2.5m", "start": 15, "end": 19},
    ]
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_temper_alias_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "alloy_grades") == ["6063"]
    assert value_at(data, "tempers") == ["T5"]
    assert value_at(data, "designation") == "identified"
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_repeated_grade_is_one_designation(inputs):
    change = {
        "spans": [
            {"kind": "grade", "raw": "6063", "start": 0, "end": 4},
            {"kind": "grade", "raw": "6063", "start": 9, "end": 13},
            {"kind": "temper", "raw": "t5", "start": 15, "end": 17},
        ]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "designation") == "identified"
    assert value_at(data, "mentions.grade.6063") == [0, 9]
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_temper_conflict_blocks_identity(inputs):
    change = {
        "spans": [
            {"kind": "temper", "raw": "T5", "start": 0, "end": 2},
            {"kind": "temper", "raw": "T6", "start": 3, "end": 5},
        ]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "designation") == "ambiguous"
    assert value_at(data, "tempers") == ["T5", "T6"]
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_no_temper_stays_incomplete(inputs):
    change = {"spans": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "designation") == "incomplete"
    assert value_at(data, "tempers") == []
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_spans_is_a_contract_failure(inputs):
    inputs.pop("spans")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "temper_alias"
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
