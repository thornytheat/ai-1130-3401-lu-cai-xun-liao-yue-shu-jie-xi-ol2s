from .contracts import QuoteIntake


def calculate(request: QuoteIntake) -> dict:
    designation = request.designation
    requested_mm = request.requested_mm
    length_state = request.length_state
    shape = request.shape
    delivery = request.delivery
    voided = []
    if designation != "identified" or length_state != "measured":
        decision = "clarify"
        reason = designation if designation != "identified" else length_state
        desk, chosen, source, deliver_day, wait_until = (
            "technical-intake",
            None,
            None,
            None,
            None,
        )
    else:
        withdrawn = {
            row["sku"]
            for row in request.inbound_screened
            if row["reason"] == "confirmation-withdrawn"
        }
        honored = None
        for quote in sorted(
            request.quoted, key=lambda item: (item["deliver_day"], item["sku"])
        ):
            if quote["cut_mm"] != requested_mm:
                continue
            if quote["sku"] in withdrawn:
                voided.append(
                    {"sku": quote["sku"], "reason": "confirmation-withdrawn"}
                )
                continue
            honored = quote
            break
        if honored is not None:
            decision, reason, desk = "quote", "prior-quote-honored", "quote-desk"
            chosen = {"sku": honored["sku"], "trim_mm": quoted_trim(request, honored)}
            source, deliver_day, wait_until = (
                honored["source"],
                honored["deliver_day"],
                None,
            )
        else:
            decision, reason, desk, chosen, source, deliver_day, wait_until = (
                commit_fresh(request, delivery)
            )
    handoff = {
        "desk": desk,
        "sku": chosen["sku"] if chosen else None,
        "cut_mm": requested_mm,
        "section": shape,
        "deliver_day": deliver_day,
        "source": source,
        "wait_until": wait_until,
    }
    return {
        "decision": decision,
        "reason": reason,
        "trim_mm": chosen["trim_mm"] if chosen else None,
        "voided": voided,
        "handoff": handoff,
    }


def quoted_trim(request: QuoteIntake, quote) -> int | None:
    for row in list(request.matches) + list(request.inbound_matches):
        if row["sku"] == quote["sku"]:
            return row["trim_mm"]
    return None


def commit_fresh(request: QuoteIntake, delivery):
    stock_open = delivery["now"] <= delivery["hold_until"]
    committable = [
        {
            "sku": row["sku"],
            "trim_mm": row["trim_mm"],
            "deliver_day": row["deliver_day"],
            "source": "inbound",
        }
        for row in request.inbound_matches
    ]
    if stock_open:
        committable += [
            {
                "sku": row["sku"],
                "trim_mm": row["trim_mm"],
                "deliver_day": delivery["day"],
                "source": "stock",
            }
            for row in request.matches
        ]
    best_trim = min((row["trim_mm"] for row in committable), default=None)
    hopeful = [
        row
        for row in request.inbound_pending
        if best_trim is None or row["trim_mm"] < best_trim
    ]
    if hopeful and delivery["now"] < delivery["wait_until"]:
        best = min(hopeful, key=lambda row: (row["trim_mm"], row["sku"]))
        return (
            "wait",
            "awaiting-arrival-confirmation",
            "quote-desk",
            {"sku": best["sku"], "trim_mm": best["trim_mm"]},
            "inbound",
            best["deliver_day"],
            delivery["wait_until"],
        )
    if committable:
        best = min(committable, key=lambda row: (row["trim_mm"], row["sku"]))
        return (
            "quote",
            "profile-confirmed",
            "quote-desk",
            {"sku": best["sku"], "trim_mm": best["trim_mm"]},
            best["source"],
            best["deliver_day"],
            None,
        )
    if hopeful:
        reason = "confirmation-missed-cutoff"
    elif request.matches:
        reason = "stock-hold-expired"
    else:
        reason = "mill-stock-unavailable"
    return "source", reason, "procurement", None, None, None, None


def make_quote_intake_receipt(request: QuoteIntake, output: dict) -> dict:
    if not (
        output["decision"] != "quote"
        or (output["handoff"]["sku"] and request.requested_mm is not None)
    ):
        raise ValueError("quote_intake 结果无法与业务输入对账")
    return {
        "allocation": output["handoff"]["desk"],
        "eligible": len(request.matches),
        "committable_inbound": len(request.inbound_matches),
        "pending_inbound": len(request.inbound_pending),
        "external_search": output["handoff"]["desk"] == "procurement",
        "unresolved_material": request.designation != "identified",
        "unresolved_length": request.length_state != "measured",
        "requisition_mm": output["handoff"]["cut_mm"],
        "unusable_trims": sum(
            r["trim_mm"]
            for r in list(request.matches) + list(request.inbound_matches)
            if r["sku"] != output["handoff"]["sku"]
        ),
        "issued_sku": output["handoff"]["sku"],
        "promised_day": output["handoff"]["deliver_day"],
        "awaiting_confirmation": output["decision"] == "wait",
        "honored_prior_quote": output["reason"] == "prior-quote-honored",
        "voided_skus": [row["sku"] for row in output["voided"]],
        "stock_hold_open": request.delivery["now"] <= request.delivery["hold_until"],
    }
