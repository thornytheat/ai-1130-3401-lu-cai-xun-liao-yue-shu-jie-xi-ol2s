from .contracts import QuoteIntake


def calculate(request: QuoteIntake) -> dict:
    matches = request.matches
    designation = request.designation
    requested_mm = request.requested_mm
    length_state = request.length_state
    shape = request.shape
    if designation != "identified" or length_state != "measured":
        decision = "clarify"
        reason = designation if designation != "identified" else length_state
        desk, allocated = "technical-intake", None
    elif not matches:
        decision, reason, desk, allocated = (
            "source",
            "mill-stock-unavailable",
            "procurement",
            None,
        )
    else:
        decision, reason, desk, allocated = (
            "quote",
            "profile-confirmed",
            "quote-desk",
            min(matches, key=lambda item: (item["trim_mm"], item["sku"])),
        )
    handoff = {
        "desk": desk,
        "sku": allocated["sku"] if allocated else None,
        "cut_mm": requested_mm,
        "section": shape,
    }
    return {
        "decision": decision,
        "reason": reason,
        "trim_mm": allocated["trim_mm"] if allocated else None,
        "handoff": handoff,
    }


def make_quote_intake_receipt(request: QuoteIntake, output: dict) -> dict:
    if not (
        output["decision"] != "quote"
        or (output["handoff"]["sku"] and request.requested_mm is not None)
    ):
        raise ValueError("quote_intake 结果无法与业务输入对账")
    return {
        "allocation": output["handoff"]["desk"],
        "eligible": len(request.matches),
        "external_search": output["handoff"]["desk"] == "procurement",
        "unresolved_material": request.designation != "identified",
        "unresolved_length": request.length_state != "measured",
        "requisition_mm": output["handoff"]["cut_mm"],
        "unusable_trims": sum(
            r["trim_mm"]
            for r in request.matches
            if r["sku"] != output["handoff"]["sku"]
        ),
        "issued_sku": output["handoff"]["sku"],
    }
