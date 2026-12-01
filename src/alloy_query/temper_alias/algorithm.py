from .contracts import TemperAlias


def calculate(request: TemperAlias) -> dict:
    spans = request.spans
    buckets = {"grade": {}, "temper": {}}
    for span in spans:
        kind = span["kind"]
        if kind not in buckets:
            continue
        key = span["raw"].upper().strip()
        buckets[kind].setdefault(key, []).append(span["start"])
    alloy_grades = sorted(buckets["grade"])
    tempers = sorted(buckets["temper"])
    state = (
        "identified"
        if len(alloy_grades) == len(tempers) == 1
        else "ambiguous"
        if max(len(alloy_grades), len(tempers)) > 1
        else "incomplete"
    )
    return {
        "alloy_grades": alloy_grades,
        "tempers": tempers,
        "designation": state,
        "mentions": buckets,
    }


def make_temper_alias_receipt(request: TemperAlias, output: dict) -> dict:
    if not (len(output["alloy_grades"]) <= len(request.spans)):
        raise ValueError("temper_alias 结果无法与业务输入对账")
    return {
        "alloy_count": len(output["alloy_grades"]),
        "temper_count": len(output["tempers"]),
        "ambiguous_grade": len(output["alloy_grades"]) > 1,
        "ambiguous_temper": len(output["tempers"]) > 1,
        "material_mentions": sum(
            len(points) for points in output["mentions"]["grade"].values()
        ),
        "controls_mentions": sum(
            len(points) for points in output["mentions"]["temper"].values()
        ),
        "grade_offsets": [
            point for points in output["mentions"]["grade"].values() for point in points
        ],
        "temper_offsets": [
            point
            for points in output["mentions"]["temper"].values()
            for point in points
        ],
    }
