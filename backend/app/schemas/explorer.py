import re
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.schemas.applications import Name
from app.schemas.logs import Identifier, Level, Summary
from app.services.log_processing import redact

PositiveId = Annotated[int, Field(gt=0, le=9223372036854775807)]
Duration = Annotated[float, Field(ge=0, le=86400000)]
Sort = Literal["timestamp", "received_at", "level", "service", "status_code", "response_time_ms"]


def terms(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"[^\W_]+", text)))


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    application_id: PositiveId | None = None
    service: Name | None = None
    environment: Name | None = None
    level: Level | None = None
    q: str | None = Field(default=None, min_length=1, max_length=200)
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    minutes: int | None = Field(default=None, ge=1, le=525600)
    status_code: int | None = Field(default=None, ge=100, le=599)
    min_ms: Duration | None = None
    max_ms: Duration | None = None
    fingerprint: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    request_id: Identifier | None = None
    trace_id: Identifier | None = None
    sort: Sort = "timestamp"
    order: Literal["asc", "desc"] = "desc"

    @model_validator(mode="after")
    def valid(self) -> Self:
        if any(t and t.year < 1970 for t in (self.start, self.end)):
            raise ValueError("Start and end must be since 1970")
        if self.minutes and (self.start or self.end):
            raise ValueError("Choose either a relative or absolute time range")
        if self.start and self.end and self.start > self.end:
            raise ValueError("Inverted time range")
        if self.min_ms is not None and self.max_ms is not None and self.min_ms > self.max_ms:
            raise ValueError("Inverted latency range")
        if self.q and not 1 <= len(terms(self.q)) <= 12:
            raise ValueError("Use 1 to 12 search terms")
        return self


class Search(Filters):
    limit: int = Field(default=25, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=120)


class Export(Filters):
    format: Literal["csv", "json"] = "csv"


class Result(Summary):
    application_name: str
    environment: str
    status_code: int | None
    response_time_ms: float | None
    request_id: str | None
    trace_id: str | None


class Page(BaseModel):
    items: list[Result]
    next_cursor: str | None
    engine: Literal["fts5", "like"]
    keywords: list[str]


class Save(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)
    filters: Filters

    @model_validator(mode="after")
    def no_secrets(self) -> Self:
        for value in [self.name, *self.filters.model_dump().values()]:
            if isinstance(value, str) and redact(value) != value:
                raise ValueError("Do not save credentials")
        return self


class Saved(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    filters: Filters
