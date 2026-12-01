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


POLICY = "在途批次按序号最新的到货事件定确认状态，仅已确认且最晚到货日不晚于交期的批次可承诺交期。"
STAGE = "arrival_ledger"


class ArrivalEventValueItem(TypedDict):
    seq: StrictInt
    state: StrictStr


class InboundValueItem(TypedDict):
    sku: StrictStr
    grade: StrictStr
    temper: StrictStr
    shape: StrictStr
    mm: StrictInt
    latest_arrival: StrictInt
    events: list[ArrivalEventValueItem]


class DeliveryValueItem(TypedDict):
    day: StrictInt
    now: StrictInt
    hold_until: StrictInt
    wait_until: StrictInt
    due: StrictInt


class ArrivalLedger(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    inbound: list[InboundValueItem]
    delivery: DeliveryValueItem
    shape: StrictStr
    alloy_grades: list[StrictStr]
    tempers: list[StrictStr]
    designation: StrictStr
    requested_mm: StrictInt

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (
            len({item["sku"] for item in self.inbound}) == len(self.inbound)
            and all(row["mm"] > 0 for row in self.inbound)
        ):
            raise ValueError("在途料号应唯一且料长为正")
        if not (
            all(x["grade"].isdigit() and len(x["grade"]) == 4 for x in self.inbound)
        ):
            raise ValueError("在途铝材牌号应为四位数字")
        if not (all(row["latest_arrival"] >= 0 for row in self.inbound)):
            raise ValueError("最晚到货日应为非负业务日序")
        if not (
            all(
                len({event["seq"] for event in row["events"]}) == len(row["events"])
                and all(event["seq"] >= 0 for event in row["events"])
                for row in self.inbound
            )
        ):
            raise ValueError("同一批次的到货事件序号应唯一且非负")
        if not (
            all(
                event["state"] in ("confirmed", "withdrawn")
                for row in self.inbound
                for event in row["events"]
            )
        ):
            raise ValueError("到货事件应为确认或撤回")
        if not (self.designation in ("identified", "ambiguous", "incomplete")):
            raise ValueError("无法识别牌号确认状态")
        if not (bool(self.shape.strip())):
            raise ValueError("截面类型必须指定")
        if not (self.requested_mm is None or self.requested_mm > 0):
            raise ValueError("备料查询只接受正长度")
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


def decode(values: Mapping) -> ArrivalLedger:
    try:
        return ArrivalLedger.model_validate(values)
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
    model = ArrivalLedger.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
