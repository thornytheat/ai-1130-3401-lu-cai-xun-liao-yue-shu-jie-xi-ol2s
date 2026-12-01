from pydantic import JsonValue

from .phrase_spans import service as phrase_spans
from .temper_alias import service as temper_alias
from .length_units import service as length_units
from .mill_lookup import service as mill_lookup
from .arrival_ledger import service as arrival_ledger
from .quote_intake import service as quote_intake
from .documents import read_scenario
from .receipt import seal

STAGES = {
    "phrase_spans": phrase_spans,
    "temper_alias": temper_alias,
    "length_units": length_units,
    "mill_lookup": mill_lookup,
    "arrival_ledger": arrival_ledger,
    "quote_intake": quote_intake,
}
CASE_FIELDS = set(
    ["mill_stock", "min_mm", "query", "shape", "inbound", "delivery", "quoted"]
)


class WorkflowError(ValueError):
    def __init__(self, code, stage=None, fields=None):
        super().__init__(code)
        self.payload = dict(code=code, stage=stage, fields=fields or [])
        self.code = code
        self.fields = self.payload["fields"]


def known_fields():
    return sorted(CASE_FIELDS)


def run(
    values: dict[str, JsonValue], *, stop_at: str | None = None, summary: bool = False
):
    if difference := sorted(CASE_FIELDS ^ values.keys()):
        raise WorkflowError(
            "INVALID_DOCUMENT",
            fields=[
                dict(field=k, kind="missing" if k in CASE_FIELDS else "unexpected")
                for k in difference
            ],
        )
    if stop_at is not None and stop_at not in STAGES:
        raise WorkflowError("UNKNOWN_STAGE", stop_at)
    records, document = [], values.copy()
    for stage in STAGES:
        record = probe(stage, document)
        records.append(record)
        document.update(record["data"])
        if stage == stop_at:
            break
    receipt = seal(values, records, record["data"], completed=stage == "quote_intake")
    return (
        {key: receipt[key] for key in ("result", "receipt_sha256", "completed")}
        if summary
        else receipt
    )


def probe(name, values=None):
    if name not in STAGES:
        raise WorkflowError("UNKNOWN_STAGE", name)
    if values is None:
        return run(read_scenario("regular"), stop_at=name)["stages"][-1]
    try:
        return STAGES[name].inspect(values)
    except ValueError as exc:
        raise WorkflowError(
            "STAGE_INPUT_REJECTED", name, getattr(exc, "fields", [])
        ) from exc
