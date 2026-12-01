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


POLICY = "根据询单完整度和库存交付报价、外采或澄清指令，并保留余量和用途。"
STAGE = "quote_intake"


class MatchesValueItem(TypedDict):
    sku: StrictStr
    trim_mm: StrictInt


class QuoteIntake(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    matches: list[MatchesValueItem]
    designation: StrictStr
    requested_mm: StrictInt
    length_state: StrictStr
    shape: StrictStr

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (all(item["trim_mm"] >= 0 for item in self.matches)):
            raise ValueError("切余不得为负")
        if not (self.requested_mm is None or self.requested_mm > 0):
            raise ValueError("备料毫米数须为正")
        if not (self.length_state in ("multiple", "measured", "missing", "short")):
            raise ValueError("未知尺寸测量状态")
        if not (len({x["sku"] for x in self.matches}) == len(self.matches)):
            raise ValueError("同一料号不能重复报价")
        if not (not self.matches or self.requested_mm is not None):
            raise ValueError("已匹配铝材必须有可下发的用料尺寸")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> QuoteIntake:
    try:
        return QuoteIntake.model_validate(values)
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
    model = QuoteIntake.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
