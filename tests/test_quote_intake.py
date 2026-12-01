from copy import deepcopy

import pytest

from alloy_query.quote_intake.contracts import StageInputError
from alloy_query.quote_intake.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "matches": [{"sku": "SQ-07", "trim_mm": 500}],
    "inbound_matches": [],
    "inbound_pending": [],
    "inbound_screened": [],
    "quoted": [],
    "delivery": {
        "day": 455,
        "now": 600,
        "hold_until": 720,
        "wait_until": 960,
        "due": 460,
    },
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
    assert value_at(data, "handoff.deliver_day") == 455
    assert value_at(data, "handoff.source") == "stock"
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


def test_confirmed_inbound_quotes_with_promised_day(inputs):
    inputs["inbound_matches"] = [
        {"sku": "SQ-21", "trim_mm": 50, "latest_arrival": 458, "deliver_day": 458}
    ]
    data = execute(inputs)
    assert value_at(data, "decision") == "quote"
    assert value_at(data, "handoff.sku") == "SQ-21"
    assert value_at(data, "handoff.deliver_day") == 458
    assert value_at(data, "handoff.source") == "inbound"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["observations"]["committable_inbound"] == 1


def test_stock_hold_expires_after_noon(inputs):
    inputs["delivery"]["now"] = 721
    data = execute(inputs)
    assert value_at(data, "decision") == "source"
    assert value_at(data, "reason") == "stock-hold-expired"
    assert value_at(data, "handoff.desk") == "procurement"
    reviewed = inspect(inputs)
    assert reviewed["observations"]["stock_hold_open"] is False


def test_stock_hold_is_honored_at_the_deadline(inputs):
    inputs["delivery"]["now"] = 720
    data = execute(inputs)
    assert value_at(data, "decision") == "quote"
    assert value_at(data, "handoff.sku") == "SQ-07"


def test_pending_better_batch_waits_until_cutoff(inputs):
    inputs["inbound_pending"] = [
        {"sku": "SQ-21", "trim_mm": 50, "latest_arrival": 458, "deliver_day": 458}
    ]
    data = execute(inputs)
    assert value_at(data, "decision") == "wait"
    assert value_at(data, "reason") == "awaiting-arrival-confirmation"
    assert value_at(data, "handoff.sku") == "SQ-21"
    assert value_at(data, "handoff.wait_until") == 960
    assert value_at(data, "handoff.deliver_day") == 458
    reviewed = inspect(inputs)
    assert reviewed["observations"]["awaiting_confirmation"] is True


def test_pending_worse_batch_does_not_delay_stock_quote(inputs):
    inputs["inbound_pending"] = [
        {"sku": "SQ-21", "trim_mm": 900, "latest_arrival": 458, "deliver_day": 458}
    ]
    data = execute(inputs)
    assert value_at(data, "decision") == "quote"
    assert value_at(data, "handoff.sku") == "SQ-07"


def test_missed_cutoff_without_confirmation_routes_to_sourcing(inputs):
    inputs["delivery"]["now"] = 960
    inputs["inbound_pending"] = [
        {"sku": "SQ-21", "trim_mm": 50, "latest_arrival": 458, "deliver_day": 458}
    ]
    data = execute(inputs)
    assert value_at(data, "decision") == "source"
    assert value_at(data, "reason") == "confirmation-missed-cutoff"
    assert value_at(data, "handoff.desk") == "procurement"


def test_prior_quote_is_honored_over_a_better_fresh_option(inputs):
    inputs["quoted"] = [
        {"sku": "SQ-21", "cut_mm": 2500, "deliver_day": 458, "source": "inbound"}
    ]
    inputs["matches"] = [{"sku": "SQ-07", "trim_mm": 40}]
    data = execute(inputs)
    assert value_at(data, "decision") == "quote"
    assert value_at(data, "reason") == "prior-quote-honored"
    assert value_at(data, "handoff.sku") == "SQ-21"
    assert value_at(data, "handoff.deliver_day") == 458
    reviewed = inspect(inputs)
    assert reviewed["observations"]["honored_prior_quote"] is True


def test_prior_quote_survives_stock_hold_expiry(inputs):
    inputs["delivery"]["now"] = 800
    inputs["quoted"] = [
        {"sku": "SQ-07", "cut_mm": 2500, "deliver_day": 455, "source": "stock"}
    ]
    data = execute(inputs)
    assert value_at(data, "decision") == "quote"
    assert value_at(data, "handoff.sku") == "SQ-07"
    assert value_at(data, "trim_mm") == 500


def test_prior_quote_is_fulfilled_even_when_batch_left_the_feed(inputs):
    inputs["matches"] = []
    inputs["quoted"] = [
        {"sku": "SQ-99", "cut_mm": 2500, "deliver_day": 457, "source": "inbound"}
    ]
    data = execute(inputs)
    assert value_at(data, "decision") == "quote"
    assert value_at(data, "reason") == "prior-quote-honored"
    assert value_at(data, "handoff.sku") == "SQ-99"
    assert value_at(data, "handoff.deliver_day") == 457


def test_prior_quote_for_another_length_is_not_applied(inputs):
    inputs["quoted"] = [
        {"sku": "SQ-21", "cut_mm": 3000, "deliver_day": 458, "source": "inbound"}
    ]
    data = execute(inputs)
    assert value_at(data, "decision") == "quote"
    assert value_at(data, "reason") == "profile-confirmed"
    assert value_at(data, "handoff.sku") == "SQ-07"


def test_withdrawn_confirmation_voids_the_prior_quote(inputs):
    inputs["quoted"] = [
        {"sku": "SQ-21", "cut_mm": 2500, "deliver_day": 458, "source": "inbound"}
    ]
    inputs["inbound_screened"] = [
        {"sku": "SQ-21", "reason": "confirmation-withdrawn"}
    ]
    data = execute(inputs)
    assert value_at(data, "decision") == "quote"
    assert value_at(data, "reason") == "profile-confirmed"
    assert value_at(data, "handoff.sku") == "SQ-07"
    assert value_at(data, "voided") == [
        {"sku": "SQ-21", "reason": "confirmation-withdrawn"}
    ]
    reviewed = inspect(inputs)
    assert reviewed["observations"]["voided_skus"] == ["SQ-21"]


def test_voided_quote_without_fallback_routes_to_sourcing(inputs):
    inputs["matches"] = []
    inputs["quoted"] = [
        {"sku": "SQ-21", "cut_mm": 2500, "deliver_day": 458, "source": "inbound"}
    ]
    inputs["inbound_screened"] = [
        {"sku": "SQ-21", "reason": "confirmation-withdrawn"}
    ]
    data = execute(inputs)
    assert value_at(data, "decision") == "source"
    assert value_at(data, "voided.0.sku") == "SQ-21"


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
