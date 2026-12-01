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


POLICY = "只接受同牌号同调质同截面的库存，优先使用余料最少的料号。"
STAGE = "mill_lookup"


class MillStockValueItem(TypedDict):
    grade: StrictStr
    mm: StrictInt
    shape: StrictStr
    sku: StrictStr
    temper: StrictStr


class MillLookup(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    mill_stock: list[MillStockValueItem]
    shape: StrictStr
    alloy_grades: list[StrictStr]
    tempers: list[StrictStr]
    designation: StrictStr
    requested_mm: StrictInt

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (
            len({item["sku"] for item in self.mill_stock}) == len(self.mill_stock)
            and all(row["mm"] > 0 for row in self.mill_stock)
        ):
            raise ValueError("料号应唯一且库存料长为正")
        if not (self.designation in ("identified", "ambiguous", "incomplete")):
            raise ValueError("无法识别牌号确认状态")
        if not (bool(self.shape.strip())):
            raise ValueError("截面类型必须指定")
        if not (
            all(x["grade"].isdigit() and len(x["grade"]) == 4 for x in self.mill_stock)
        ):
            raise ValueError("库存铝材牌号应为四位数字")
        if not (self.requested_mm is None or self.requested_mm > 0):
            raise ValueError("备料查询只接受正长度")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> MillLookup:
    try:
        return MillLookup.model_validate(values)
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
    model = MillLookup.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
