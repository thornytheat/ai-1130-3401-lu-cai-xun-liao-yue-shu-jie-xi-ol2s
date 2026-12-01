import pytest

from alloy_query.workflow import STAGES

from conftest import value_at


def test_service_routes_expose_every_business_contract(client):
    document = client.get("/openapi.json")
    assert document.status_code == 200
    paths = document.json()["paths"]
    assert "/api/run" in paths
    for stage in STAGES:
        assert f"/api/{stage}/inspect" in paths
        response = client.get(f"/api/{stage}/schema")
        assert response.status_code == 200
        schema = response.json()
        assert schema["stage"] == stage
        assert schema["required"]
        assert set(schema["required"]) == schema["fields"].keys()


@pytest.mark.parametrize("stage", STAGES)
def test_stage_endpoint_agrees_with_the_full_run(client, case, stage):
    inspection = client.post(f"/api/{stage}/inspect", json={})
    assert inspection.status_code == 200
    full_response = client.post("/api/run", json=case)
    assert full_response.status_code == 200
    expected = next(
        entry for entry in full_response.json()["stages"] if entry["stage"] == stage
    )
    assert inspection.json() == expected


def test_regular_case_yields_the_expected_business_decision(client):
    case_response = client.get("/api/scenarios/regular")
    assert case_response.status_code == 200
    response = client.post("/api/run", json=case_response.json()["values"])
    assert response.status_code == 200
    result = response.json()
    assert result["completed"] is True
    assert result["stage_count"] == 6
    for field, expected in {
        "decision": "quote",
        "handoff.sku": "SQ-07",
        "trim_mm": 500,
        "handoff.desk": "quote-desk",
        "handoff.deliver_day": 455,
        "handoff.source": "stock",
    }.items():
        assert value_at(result["result"], field) == expected


def test_inbound_case_quotes_confirmed_batch_with_promised_day(client, inbound_case):
    response = client.post("/api/run", json=inbound_case)
    assert response.status_code == 200
    result = response.json()
    assert result["completed"] is True
    for field, expected in {
        "decision": "quote",
        "handoff.sku": "SQ-21",
        "trim_mm": 50,
        "handoff.deliver_day": 458,
        "handoff.source": "inbound",
    }.items():
        assert value_at(result["result"], field) == expected
    ledger = next(
        entry for entry in result["stages"] if entry["stage"] == "arrival_ledger"
    )
    assert ledger["data"]["inbound_matches"][0]["sku"] == "SQ-21"


def test_rerun_keeps_the_quoted_sku(client, inbound_case):
    first = client.post("/api/run", json=inbound_case).json()
    assert first["result"]["handoff"]["sku"] == "SQ-21"
    rerun = deepcopy(inbound_case)
    rerun["quoted"] = [
        {"sku": "SQ-21", "cut_mm": 2500, "deliver_day": 458, "source": "inbound"}
    ]
    rerun["mill_stock"].append(
        {
            "sku": "SQ-31",
            "grade": "6063",
            "temper": "T5",
            "shape": "square",
            "mm": 2510,
        }
    )
    second = client.post("/api/run", json=rerun).json()
    assert second["result"]["decision"] == "quote"
    assert second["result"]["reason"] == "prior-quote-honored"
    assert second["result"]["handoff"]["sku"] == "SQ-21"
    assert second["result"]["handoff"]["deliver_day"] == 458


def test_withdrawal_voids_prior_quote_and_stale_confirmation_cannot_revive(
    client, inbound_case
):
    rerun = deepcopy(inbound_case)
    rerun["quoted"] = [
        {"sku": "SQ-21", "cut_mm": 2500, "deliver_day": 458, "source": "inbound"}
    ]
    rerun["inbound"][0]["events"] = [
        {"seq": 6, "state": "withdrawn"},
        {"seq": 2, "state": "confirmed"},
    ]
    result = client.post("/api/run", json=rerun).json()
    assert result["result"]["handoff"]["sku"] == "SQ-07"
    assert result["result"]["voided"] == [
        {"sku": "SQ-21", "reason": "confirmation-withdrawn"}
    ]
    ledger = next(
        entry for entry in result["stages"] if entry["stage"] == "arrival_ledger"
    )
    assert ledger["data"]["inbound_screened"] == [
        {"sku": "SQ-21", "reason": "confirmation-withdrawn"}
    ]
    assert ledger["observations"]["stale_confirmations_ignored"] == 1


def test_unconfirmed_better_batch_waits_until_cutoff(client, inbound_case):
    inbound_case["inbound"][0]["events"] = []
    result = client.post("/api/run", json=inbound_case).json()
    assert result["result"]["decision"] == "wait"
    assert result["result"]["handoff"]["sku"] == "SQ-21"
    assert result["result"]["handoff"]["wait_until"] == 960
    inbound_case["delivery"]["now"] = 960
    late = client.post("/api/run", json=inbound_case).json()
    assert late["result"]["decision"] == "source"
    assert late["result"]["reason"] == "confirmation-missed-cutoff"


def test_exception_example_is_a_valid_document_with_a_distinct_decision(
    client, exception_case, case
):
    baseline = client.post("/api/run", json=case).json()["result"]
    response = client.post("/api/run", json=exception_case)
    assert response.status_code == 200
    reply = response.json()
    assert reply["completed"] is True
    assert reply["result"]["decision"] != baseline["decision"]


def test_an_incomplete_case_returns_machine_readable_field_error(client, case):
    first = "mill_stock"
    del case[first]
    response = client.post("/api/run", json=case)
    assert response.status_code == 422
    assert response.json()["detail"] == {
        "code": "INVALID_DOCUMENT",
        "stage": None,
        "fields": [{"field": first, "kind": "missing"}],
    }


def test_stage_payload_failures_identify_the_module(client):
    name = "phrase_spans"
    response = client.post(f"/api/{name}/inspect", json={"values": {}})
    assert response.status_code == 422
    problem = response.json()["detail"]
    assert problem["stage"] == name
    assert problem["code"] == "STAGE_INPUT_REJECTED"
    assert problem["fields"]


def test_caller_can_request_a_prefix_and_validate_its_receipt(client, case):
    run = client.post("/api/run", json=case, params={"stop_at": "phrase_spans"}).json()
    assert run["completed"] is False
    assert run["stage_count"] == 1
    confirm = client.post("/api/verify", json={"receipt": run, "source": case})
    assert confirm.status_code == 200
    assert confirm.json()["valid"] is True
    assert confirm.json()["source_checked"] is True


def test_unknown_stage_does_not_start_processing(client, case):
    response = client.post("/api/run", json=case, params={"stop_at": "obsolete"})
    assert response.status_code == 404
    assert response.json()["detail"]["stage"] == "obsolete"


from copy import deepcopy

import pytest

from alloy_query.receipt import digest, verify
from alloy_query.workflow import STAGES, WorkflowError, known_fields, probe, run


def test_decision_is_deterministic_under_key_reordering(case):
    permuted = dict(reversed(list(case.items())))
    initial = deepcopy(case)
    first = run(case)
    second = run(permuted)
    assert case == initial
    assert first["receipt_sha256"] == second["receipt_sha256"]
    assert first["source_sha256"] == digest(initial)
    assert first["result"] == second["result"]
    assert list(STAGES) == [record["stage"] for record in first["stages"]]


def test_mutated_stage_result_is_identified_when_rechecking(case):
    sealed = run(case)
    sealed["stages"][0]["data"]["forged_fact"] = True
    explanation = verify(sealed, case)
    assert explanation["valid"] is False
    assert explanation["receipt_match"] is False
    assert explanation["source_match"] is True
    assert explanation["damaged_stages"] == ["phrase_spans"]


def test_verification_distinguishes_source_amendment_from_receipt_damage(case):
    sealed = run(case)
    replacement = {**case, "new_fact": "recorded elsewhere"}
    status = verify(sealed, replacement)
    assert status["valid"] is False
    assert status["receipt_match"] is True
    assert status["source_checked"] is True
    assert status["source_match"] is False
    assert status["damaged_stages"] == []


def test_undeclared_fields_cannot_replace_a_stage_result(case):
    accidental = {**case, "decision": "signed-off"}
    with pytest.raises(WorkflowError) as problem:
        run(accidental)
    assert problem.value.code == "INVALID_DOCUMENT"
    assert problem.value.fields == [{"field": "decision", "kind": "unexpected"}]
    assert sorted(case) == known_fields()


def test_workflow_stage_output_matches_independent_probe(case):
    stage = "quote_intake"
    result = run(case)
    derived = probe(stage, None)
    assert derived["data"] == result["result"]
    assert derived["output_sha256"] == result["stages"][-1]["output_sha256"]
    assert result["completed"] is True


def test_amendment_replays_both_independently_and_identifies_the_first_change(
    client, case, exception_case
):
    comparison = client.post(
        "/api/compare", json={"original": case, "amendment": exception_case}
    )
    assert comparison.status_code == 200
    report = comparison.json()
    before, after = run(case), run(exception_case)
    assert report["decisions_differ"] is True
    assert report["before"] == before["result"]
    assert report["after"] == after["result"]
    assert report["first_changed_stage"] == report["changes"][0]["stage"]
    assert report["changes"][-1]["stage"] == "quote_intake"


def test_equivalent_documents_do_not_create_an_amendment(client, case):
    comparison = client.post(
        "/api/compare",
        json={"original": case, "amendment": dict(reversed(tuple(case.items())))},
    )
    assert comparison.status_code == 200
    assert comparison.json()["changes"] == []
    assert comparison.json()["first_changed_stage"] is None
    assert comparison.json()["decisions_differ"] is False
