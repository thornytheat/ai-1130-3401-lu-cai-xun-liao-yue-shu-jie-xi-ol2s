from .workflow import run


def compare(original: dict, amendment: dict) -> dict:
    baseline, revised = run(original), run(amendment)
    entries = []
    for prior, update in zip(baseline["stages"], revised["stages"], strict=True):
        if prior["output_sha256"] != update["output_sha256"]:
            entries.append(
                {
                    "stage": prior["stage"],
                    "before": prior["data"],
                    "after": update["data"],
                }
            )
    before, after = baseline["result"], revised["result"]
    return dict(
        before=before,
        after=after,
        changes=entries,
        first_changed_stage=entries[0]["stage"] if entries else None,
        decisions_differ=before["decision"] != after["decision"],
        action=business_action(before, after),
    )


def business_action(before, after):
    prior, current = before["handoff"], after["handoff"]
    release = None
    if prior["sku"] and (prior["sku"], prior["cut_mm"]) != (
        current["sku"],
        current["cut_mm"],
    ):
        release = {"sku": prior["sku"], "cut_mm": prior["cut_mm"]}
    return {
        "task": {
            "quote": "prepare-cut-list",
            "source": "request-external-stock",
            "clarify": "confirm-specification",
            "wait": "await-arrival-confirmation",
        }[after["decision"]],
        "desk": current["desk"],
        "undo_pick": release,
        "material": current["sku"],
        "length_mm": current["cut_mm"],
        "profile": current["section"],
    }
