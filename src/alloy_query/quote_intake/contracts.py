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


POLICY = "根据询单完整度和现货在途交付报价、等待、外采或澄清指令，保留余量、交期和用途；已报价批次重跑不换料号，撤回确认即作废。"
STAGE = "quote_intake"


class MatchesValueItem(TypedDict):
    sku: StrictStr
    trim_mm: StrictInt


class InboundMatchValueItem(TypedDict):
    sku: StrictStr
    trim_mm: StrictInt
    latest_arrival: StrictInt
    deliver_day: StrictInt


class InboundScreenedValueItem(TypedDict):
    sku: StrictStr
    reason: StrictStr


class QuotedValueItem(TypedDict):
    sku: StrictStr
    cut_mm: StrictInt
    deliver_day: StrictInt
    source: StrictStr


class DeliveryValueItem(TypedDict):
    day: StrictInt
    now: StrictInt
    hold_until: StrictInt
    wait_until: StrictInt
    due: StrictInt


class QuoteIntake(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    matches: list[MatchesValueItem]
    inbound_matches: list[InboundMatchValueItem]
    inbound_pending: list[InboundMatchValueItem]
    inbound_screened: list[InboundScreenedValueItem]
    quoted: list[QuotedValueItem]
    delivery: DeliveryValueItem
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
        offered = list(self.inbound_matches) + list(self.inbound_pending)
        if not (
            len({item["sku"] for item in offered}) == len(offered)
            and all(item["trim_mm"] >= 0 for item in offered)
        ):
            raise ValueError("在途批次只能归入一种报价状态且切余不得为负")
        if not (
            all(item["latest_arrival"] >= 0 and item["deliver_day"] >= 0 for item in offered)
        ):
            raise ValueError("在途到货与承诺交期应为非负业务日序")
        classified = offered + list(self.inbound_screened)
        if not (len({item["sku"] for item in classified}) == len(classified)):
            raise ValueError("同一在途批次不能重复归类")
        if not (len({item["sku"] for item in self.quoted}) == len(self.quoted)):
            raise ValueError("同一料号不能重复留存已报价记录")
        if not (
            all(
                item["cut_mm"] > 0 and item["deliver_day"] >= 0
                for item in self.quoted
            )
        ):
            raise ValueError("已报价记录的用料尺寸与承诺交期须有效")
        if not (all(item["source"] in ("stock", "inbound") for item in self.quoted)):
            raise ValueError("已报价记录来源应为现货或在途")
        delivery = self.delivery
        if not (delivery["day"] >= 0 and delivery["due"] >= 0):
            raise ValueError("业务日序应为非负整数")
        if not (0 <= delivery["now"] < 1440):
            raise ValueError("当前时间应为当日相对分钟")
        if not (0 <= delivery["hold_until"] <= delivery["wait_until"] < 1440):
            raise ValueError("现货保留与截单时间应为当日相对分钟且先后有序")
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
