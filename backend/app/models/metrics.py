from datetime import datetime, timezone
from typing import Annotated

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    StringConstraints,
    field_validator,
)

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_.:-]{1,128}$")]
TagValue = Annotated[str, StringConstraints(max_length=256, pattern=r"^[^\x00]*$")]


class Metric(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time: AwareDatetime
    service: Identifier
    instance_id: Identifier
    metric_name: Identifier
    value: FiniteFloat
    tags: dict[Identifier, TagValue] = Field(default_factory=dict, max_length=16)

    @field_validator("time")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        try:
            return value.astimezone(timezone.utc)
        except OverflowError as exc:
            raise ValueError("Timestamp is outside the UTC datetime range") from exc


class MetricBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metrics: list[Metric] = Field(min_length=1, max_length=256)
