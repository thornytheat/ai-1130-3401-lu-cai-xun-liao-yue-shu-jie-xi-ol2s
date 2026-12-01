from .contracts import LengthUnits
from decimal import Decimal, ROUND_CEILING
import re


def calculate(request: LengthUnits) -> dict:
    spans = request.spans
    min_mm = request.min_mm
    measurements = {}
    for span in spans:
        if span["kind"] != "length":
            continue
        matched = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(mm|cm|m)", span["raw"], re.I)
        if not matched:
            continue
        amount, unit = matched.groups()
        factor = {"mm": 1, "cm": 10, "m": 1000}[unit.lower()]
        size = int((Decimal(amount) * factor).to_integral_value(rounding=ROUND_CEILING))
        measurements.setdefault(size, []).append(span["start"])
    length_choices = sorted(measurements)
    length_state = (
        "missing"
        if not length_choices
        else "multiple"
        if len(length_choices) > 1
        else "short"
        if length_choices[0] < min_mm
        else "measured"
    )
    return {
        "requested_mm": length_choices[0] if length_state == "measured" else None,
        "length_choices": length_choices,
        "length_state": length_state,
    }


def make_length_units_receipt(request: LengthUnits, output: dict) -> dict:
    if not (output["requested_mm"] is None or output["requested_mm"] >= request.min_mm):
        raise ValueError("length_units 结果无法与业务输入对账")
    return {
        "normalized": output["length_choices"],
        "rejected": output["length_state"] != "measured",
        "lower_acceptable_mm": request.min_mm,
        "deficient_choices": [
            length for length in output["length_choices"] if length < request.min_mm
        ],
        "earliest_mm": min(output["length_choices"], default=None),
        "greatest_mm": max(output["length_choices"], default=None),
        "source_measurements": [
            item["raw"] for item in request.spans if item["kind"] == "length"
        ],
        "choice_count": len(output["length_choices"]),
    }
