from .contracts import MillLookup


def calculate(request: MillLookup) -> dict:
    mill_stock = request.mill_stock
    shape = request.shape
    alloy_grades = request.alloy_grades
    tempers = request.tempers
    designation = request.designation
    requested_mm = request.requested_mm
    matches, screened = [], []
    for row in mill_stock:
        if designation != "identified" or requested_mm is None:
            reason = "unresolved-request"
        elif row["grade"] not in alloy_grades or row["temper"] not in tempers:
            reason = "grade-temper-mismatch"
        elif row["shape"] != shape:
            reason = "profile-mismatch"
        elif row["mm"] < requested_mm:
            reason = "insufficient-length"
        else:
            matches.append({"sku": row["sku"], "trim_mm": row["mm"] - requested_mm})
            continue
        screened.append({"sku": row["sku"], "reason": reason})
    matches.sort(key=lambda row: (row["trim_mm"], row["sku"]))
    return {"matches": matches, "screened": screened}


def make_mill_lookup_receipt(request: MillLookup, output: dict) -> dict:
    if not (
        len(output["matches"]) + len(output["screened"]) == len(request.mill_stock)
    ):
        raise ValueError("mill_lookup 结果无法与业务输入对账")
    return {
        "rejected": len(output["screened"]),
        "quoted": len(output["matches"]),
        "trim_upper_mm": max(
            (item["trim_mm"] for item in output["matches"]), default=None
        ),
        "trim_lower_mm": min(
            (item["trim_mm"] for item in output["matches"]), default=None
        ),
        "ineligible_because_profile": [
            r["sku"] for r in output["screened"] if r["reason"] == "profile-mismatch"
        ],
        "mismatched_thermal_stock": [
            r["sku"]
            for r in output["screened"]
            if r["reason"] == "grade-temper-mismatch"
        ],
        "available_shapes": sorted({item["shape"] for item in request.mill_stock}),
        "stocked_grade_temper": sorted(
            {r["grade"] + "-" + r["temper"] for r in request.mill_stock}
        ),
    }
