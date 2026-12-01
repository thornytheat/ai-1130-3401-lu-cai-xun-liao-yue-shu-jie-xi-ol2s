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


POLICY = "牌号和调质均须唯一，重复说出同一型号只计算一次。"
STAGE = "temper_alias"


class SpansValueItem(TypedDict):
    end: StrictInt
    kind: StrictStr
    raw: StrictStr
    start: StrictInt


class TemperAlias(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    spans: list[SpansValueItem]

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (all(hit["start"] < hit["end"] for hit in self.spans)):
            raise ValueError("检出位置必须包含字符")
        if not (all(s["kind"] in ("grade", "temper", "length") for s in self.spans)):
            raise ValueError("检出项应为牌号调质或尺寸")
        if not (all(s["start"] >= 0 for s in self.spans)):
            raise ValueError("检出原文位置不得小于零")
        if not (all(s["raw"].strip() for s in self.spans)):
            raise ValueError("须保留非空的材料原始字词")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> TemperAlias:
    try:
        return TemperAlias.model_validate(values)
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
    model = TemperAlias.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
