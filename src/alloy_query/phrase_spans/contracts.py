from collections.abc import Mapping
from typing import Self

from pydantic import BaseModel, ConfigDict, StrictStr, ValidationError, model_validator


POLICY = "从原始短句采集牌号、调质及尺寸跨度，跨组保留可追溯下标。"
STAGE = "phrase_spans"


class PhraseSpans(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    query: StrictStr

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (0 < len(self.query.strip()) <= 180):
            raise ValueError("询料短句应为 1 到 180 个字符")
        if not (self.query.isprintable()):
            raise ValueError("询单不可混入换行控制字符")
        if not (all(len(word) <= 40 for word in self.query.split())):
            raise ValueError("牌号查询的单个词长不得超过四十字")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> PhraseSpans:
    try:
        return PhraseSpans.model_validate(values)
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
    model = PhraseSpans.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
