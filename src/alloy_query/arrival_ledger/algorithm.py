from .contracts import ArrivalLedger


def effective_state(events) -> str:
    """按序号最新的事件确定确认状态，晚到的旧确认不能推翻撤回。"""
    if not events:
        return "pending"
    return max(events, key=lambda event: event["seq"])["state"]


def calculate(request: ArrivalLedger) -> dict:
    inbound = request.inbound
    shape = request.shape
    alloy_grades = request.alloy_grades
    tempers = request.tempers
    designation = request.designation
    requested_mm = request.requested_mm
    due = request.delivery["due"]
    matches, pending, screened = [], [], []
    for row in inbound:
        if designation != "identified" or requested_mm is None:
            reason = "unresolved-request"
        elif row["grade"] not in alloy_grades or row["temper"] not in tempers:
            reason = "grade-temper-mismatch"
        elif row["shape"] != shape:
            reason = "profile-mismatch"
        elif row["mm"] < requested_mm:
            reason = "insufficient-length"
        elif row["latest_arrival"] > due:
            reason = "arrival-misses-due"
        else:
            state = effective_state(row["events"])
            if state == "withdrawn":
                reason = "confirmation-withdrawn"
            else:
                offer = {
                    "sku": row["sku"],
                    "trim_mm": row["mm"] - requested_mm,
                    "latest_arrival": row["latest_arrival"],
                    "deliver_day": row["latest_arrival"],
                }
                (matches if state == "confirmed" else pending).append(offer)
                continue
        screened.append({"sku": row["sku"], "reason": reason})
    matches.sort(key=lambda row: (row["trim_mm"], row["sku"]))
    pending.sort(key=lambda row: (row["trim_mm"], row["sku"]))
    return {
        "inbound_matches": matches,
        "inbound_pending": pending,
        "inbound_screened": screened,
    }


def make_arrival_ledger_receipt(request: ArrivalLedger, output: dict) -> dict:
    if not (
        len(output["inbound_matches"])
        + len(output["inbound_pending"])
        + len(output["inbound_screened"])
        == len(request.inbound)
    ):
        raise ValueError("arrival_ledger 结果无法与业务输入对账")
    withdrawn = {
        row["sku"]
        for row in output["inbound_screened"]
        if row["reason"] == "confirmation-withdrawn"
    }
    stale_confirmations = 0
    for row in request.inbound:
        if row["sku"] in withdrawn and row["events"]:
            latest = max(event["seq"] for event in row["events"])
            stale_confirmations += sum(
                event["state"] == "confirmed" and event["seq"] < latest
                for event in row["events"]
            )
    return {
        "rejected": len(output["inbound_screened"]),
        "committable": len(output["inbound_matches"]),
        "awaiting": len(output["inbound_pending"]),
        "withdrawn_skus": sorted(withdrawn),
        "missed_due_skus": sorted(
            row["sku"]
            for row in output["inbound_screened"]
            if row["reason"] == "arrival-misses-due"
        ),
        "stale_confirmations_ignored": stale_confirmations,
        "earliest_promised_day": min(
            (row["deliver_day"] for row in output["inbound_matches"]), default=None
        ),
        "latest_promised_day": max(
            (row["deliver_day"] for row in output["inbound_matches"]), default=None
        ),
        "logged_events": sum(len(row["events"]) for row in request.inbound),
    }
