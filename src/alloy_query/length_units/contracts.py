from collections.abc import Mapping
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)


from typing_extensions import TypedDict


POLICY = "以十进制量化毫米，仅当规范化后恰有一个长度才进入备料查询。"
STAGE = "length_units"


class SpansValueItem(TypedDict):
    end: StrictInt
    kind: StrictStr
    raw: StrictStr
    start: StrictInt


class LengthUnits(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    spans: list[SpansValueItem]
    min_mm: StrictInt

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (self.min_mm > 0):
            raise ValueError("最小可售长度应大于零")
        if not (
            all(
                s["end"] - s["start"] == len(s["raw"])
                for s in self.spans
                if s["kind"] == "length"
            )
        ):
            raise ValueError("长度原文的跨度须与字符数相同")
        if not (all(s["start"] >= 0 for s in self.spans if s["kind"] == "length")):
            raise ValueError("长度在询单中的偏移必须有效")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> LengthUnits:
    try:
        return LengthUnits.model_validate(values)
    except ValidationError as error:
        issues = [
            dict(
                field=".".join(map(str, item["loc"])) or "business_data",
                kind=item["type"],
            )
            for item in error.errors(
                include_input=False, include_context=False, include_url=False
            )
        ]
        for item, issue in zip(error.errors(include_input=False), issues, strict=True):
            if not item["loc"]:
                issue["detail"] = item["msg"]
        raise StageInputError(issues) from error


def inventory() -> dict:
    model = LengthUnits.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
