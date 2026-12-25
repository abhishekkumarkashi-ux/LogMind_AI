import json
import math
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, field_validator

from app.schemas.applications import Name, Timestamp

Identifier = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_.:-]+$")]
Level = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


def check_metadata(value: JsonValue, depth: int = 0) -> None:
    if depth > 8:
        raise ValueError("Metadata nesting exceeds eight levels")
    if isinstance(value, dict):
        if len(value) > 100 or any(len(key) > 128 for key in value):
            raise ValueError("Too many or oversized metadata keys")
        for item in value.values():
            check_metadata(item, depth + 1)
    elif isinstance(value, list):
        if len(value) > 100:
            raise ValueError("Metadata array too large")
        for item in value:
            check_metadata(item, depth + 1)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite number")


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    event_id: Identifier
    timestamp: AwareDatetime
    level: Level
    message: str = Field(min_length=1, max_length=8192)
    service: Name | None = None
    environment: Name | None = None
    source: Name | None = None
    error_type: Name | None = None
    request_id: Identifier | None = None
    trace_id: Identifier | None = None
    span_id: Identifier | None = None
    response_time_ms: float | None = Field(default=None, ge=0, le=86400000, strict=True)
    status_code: int | None = Field(default=None, ge=100, le=599, strict=True)
    metadata: dict[str, JsonValue] = Field(default_factory=dict)
    stack_trace: str | None = Field(default=None, max_length=16384)

    @field_validator("timestamp", mode="before")
    @classmethod
    def iso_string(cls, value: object) -> str:
        if not isinstance(value, str) or "T" not in value:
            raise ValueError("Expected an ISO timestamp with timezone")
        return value

    @field_validator("timestamp")
    @classmethod
    def valid_time(cls, value: datetime) -> datetime:
        if value.year < 1970 or value > datetime.now(UTC) + timedelta(minutes=5):
            raise ValueError("Timestamp outside supported range")
        return value.astimezone(UTC)

    @field_validator("message")
    @classmethod
    def nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message must contain visible text")
        return value

    @field_validator("metadata")
    @classmethod
    def valid_metadata(cls, value: dict) -> dict:
        check_metadata(value)
        if len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()) > 16384:
            raise ValueError("Metadata exceeds 16 KiB")
        return value


Batch = Annotated[list[Event], Field(min_length=1, max_length=100)]


class Ingested(BaseModel):
    application_id: int
    inserted: int
    duplicates: int
    ids: list[int]


class Summary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int
    event_id: str
    timestamp: Timestamp
    received_at: Timestamp
    level: Level
    service: str | None
    message: str
    fingerprint: str | None


class Detail(Summary):
    service_id: int | None
    normalized_message: str | None
    error_type: str | None
    source: str | None
    environment: str
    request_id: str | None
    trace_id: str | None
    span_id: str | None
    response_time_ms: float | None
    status_code: int | None
    metadata: dict = Field(validation_alias="metadata_json")
    stack_trace: str | None
