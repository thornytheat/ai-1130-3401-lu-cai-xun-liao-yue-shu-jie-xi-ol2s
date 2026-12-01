from copy import deepcopy

import pytest

from alloy_query.arrival_ledger.contracts import StageInputError
from alloy_query.arrival_ledger.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "inbound": [
        {
            "sku": "SQ-21",
            "grade": "6063",
            "temper": "T5",
            "shape": "square",
            "mm": 2550,
            "latest_arrival": 458,
            "events": [{"seq": 2, "state": "confirmed"}],
        },
        {
            "sku": "SQ-22",
            "grade": "6063",
            "temper": "T6",
            "shape": "square",
            "mm": 2600,
            "latest_arrival": 457,
            "events": [{"seq": 1, "state": "confirmed"}],
        },
    ],
    "delivery": {
        "day": 455,
        "now": 600,
        "hold_until": 720,
        "wait_until": 960,
        "due": 460,
    },
    "shape": "square",
    "alloy_grades": ["6063"],
    "tempers": ["T5"],
    "designation": "identified",
    "requested_mm": 2500,
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_arrival_ledger_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "inbound_matches.0.sku") == "SQ-21"
    assert value_at(data, "inbound_matches.0.trim_mm") == 50
    assert value_at(data, "inbound_matches.0.deliver_day") == 458
    assert value_at(data, "inbound_screened.0.reason") == "grade-temper-mismatch"
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_arrival_after_due_cannot_be_promised(inputs):
    inputs["inbound"][0]["latest_arrival"] = 461
    data = execute(inputs)
    assert value_at(data, "inbound_matches") == []
    assert value_at(data, "inbound_screened.0.sku") == "SQ-21"
    assert value_at(data, "inbound_screened.0.reason") == "arrival-misses-due"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["observations"]["missed_due_skus"] == ["SQ-21"]


def test_arrival_on_due_day_is_promisable(inputs):
    inputs["inbound"][0]["latest_arrival"] = 460
    data = execute(inputs)
    assert value_at(data, "inbound_matches.0.sku") == "SQ-21"
    assert value_at(data, "inbound_matches.0.deliver_day") == 460


def test_unconfirmed_batch_waits_for_confirmation(inputs):
    inputs["inbound"][0]["events"] = []
    data = execute(inputs)
    assert value_at(data, "inbound_matches") == []
    assert value_at(data, "inbound_pending.0.sku") == "SQ-21"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["observations"]["awaiting"] == 1


def test_withdrawn_confirmation_removes_commitment(inputs):
    inputs["inbound"][0]["events"] = [
        {"seq": 2, "state": "confirmed"},
        {"seq": 5, "state": "withdrawn"},
    ]
    data = execute(inputs)
    assert value_at(data, "inbound_matches") == []
    assert value_at(data, "inbound_pending") == []
    assert value_at(data, "inbound_screened.0.reason") == "confirmation-withdrawn"
    reviewed = inspect(inputs)
    assert reviewed["observations"]["withdrawn_skus"] == ["SQ-21"]


def test_late_old_confirmation_cannot_revive_a_withdrawal(inputs):
    inputs["inbound"][0]["events"] = [
        {"seq": 7, "state": "withdrawn"},
        {"seq": 3, "state": "confirmed"},
    ]
    data = execute(inputs)
    assert value_at(data, "inbound_matches") == []
    assert value_at(data, "inbound_screened.0.reason") == "confirmation-withdrawn"
    reviewed = inspect(inputs)
    assert reviewed["observations"]["stale_confirmations_ignored"] == 1


def test_fresh_confirmation_after_withdrawal_restores_commitment(inputs):
    inputs["inbound"][0]["events"] = [
        {"seq": 2, "state": "confirmed"},
        {"seq": 5, "state": "withdrawn"},
        {"seq": 9, "state": "confirmed"},
    ]
    data = execute(inputs)
    assert value_at(data, "inbound_matches.0.sku") == "SQ-21"


def test_unresolved_request_screens_every_batch(inputs):
    inputs.update({"designation": "ambiguous"})
    data = execute(inputs)
    assert value_at(data, "inbound_matches") == []
    assert value_at(data, "inbound_pending") == []
    assert {row["reason"] for row in data["inbound_screened"]} == {"unresolved-request"}


def test_short_inbound_batch_is_screened(inputs):
    inputs["inbound"][0]["mm"] = 2400
    data = execute(inputs)
    assert value_at(data, "inbound_screened.0.reason") == "insufficient-length"


def test_missing_inbound_is_a_contract_failure(inputs):
    inputs.pop("inbound")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "arrival_ledger"
    assert invalid.value.fields == [{"field": "inbound", "kind": "missing"}]
    assert "inbound" in schema()["required"]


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
