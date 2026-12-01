from copy import deepcopy

import pytest

from alloy_query.phrase_spans.contracts import StageInputError
from alloy_query.phrase_spans.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {"query": "6063-T5 square 2.5m"}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_phrase_spans_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "spans.0.raw") == "6063"
    assert value_at(data, "spans.1.raw") == "T5"
    assert value_at(data, "spans.2.start") == 15
    assert value_at(data, "has_grade") == True
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_ignore_id_embedded_in_batch(inputs):
    change = {"query": "AB6063 F 40 cm"}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "has_grade") == False
    assert value_at(data, "spans.0.raw") == "F"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_captures_original_lowercase_temper(inputs):
    change = {"query": "6063-t6 300mm"}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "spans.1.raw") == "t6"
    assert value_at(data, "spans.2.raw") == "300mm"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_rejects_fraction_suffix_match(inputs):
    change = {"query": "6063 1.2.3m"}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "has_grade") == True
    assert value_at(data, "spans.0.raw") == "6063"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_query_is_a_contract_failure(inputs):
    inputs.pop("query")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "phrase_spans"
    assert invalid.value.fields == [{"field": "query", "kind": "missing"}]
    assert "query" in schema()["required"]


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
