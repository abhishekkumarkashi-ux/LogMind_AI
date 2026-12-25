from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.applications import Input, Timestamp

Severity = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
IncidentStatus = Literal["OPEN", "INVESTIGATING", "MITIGATED", "RESOLVED"]
EvidenceKind = Literal["log", "alert", "anomaly"]
TransitionAction = Literal["investigate", "mitigate", "resolve", "reopen"]
BoundedBigInt = int


class EvidenceInput(Input):
    kind: EvidenceKind
    ref_id: int = Field(gt=0, le=9223372036854775807)
    note: str = Field(default="", max_length=500)

    @field_validator("note")
    @classmethod
    def trim_note(cls, value: str) -> str:
        return value.strip()


class IncidentCreate(Input):
    application_id: int = Field(gt=0, le=9223372036854775807)
    service_id: int | None = Field(default=None, gt=0, le=9223372036854775807)
    title: str = Field(min_length=1, max_length=160)
    summary: str = Field(default="", max_length=2000)
    severity: Severity = "HIGH"
    evidence: list[EvidenceInput] = Field(default_factory=list, max_length=20)

    @field_validator("title", "summary")
    @classmethod
    def clean(cls, value: str) -> str:
        return value.strip()

    @field_validator("title")
    @classmethod
    def non_empty_title(cls, value: str) -> str:
        if not value:
            raise ValueError("Title cannot be empty.")
        return value


class IncidentUpdate(Input):
    service_id: int | None = Field(default=None, gt=0, le=9223372036854775807)
    title: str | None = Field(default=None, min_length=1, max_length=160)
    summary: str | None = Field(default=None, max_length=2000)
    severity: Severity | None = None
    root_cause: str | None = Field(default=None, max_length=2000)
    resolution: str | None = Field(default=None, max_length=2000)

    @field_validator("title", "summary", "root_cause", "resolution")
    @classmethod
    def clean(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("title")
    @classmethod
    def non_empty_title(cls, value: str | None) -> str | None:
        if value is not None and not value:
            raise ValueError("Title cannot be empty.")
        return value


class IncidentTransition(Input):
    action: TransitionAction
    root_cause: str | None = Field(default=None, max_length=2000)
    resolution: str | None = Field(default=None, max_length=2000)
    note: str = Field(default="", max_length=500)

    @field_validator("root_cause", "resolution")
    @classmethod
    def clean_opt(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str) -> str:
        return value.strip()


class VerifySolution(Input):
    root_cause: str | None = Field(default=None, max_length=2000)
    resolution: str | None = Field(default=None, max_length=2000)

    @field_validator("root_cause", "resolution")
    @classmethod
    def clean_opt(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class EvidenceView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    incident_id: int
    application_id: int
    kind: EvidenceKind
    ref_id: int
    snapshot: dict
    note: str
    added_by_id: int | None
    created_at: Timestamp


class IncidentEventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int
    incident_id: int
    kind: str
    severity: str
    message: str
    actor_id: int | None
    created_at: Timestamp


class IncidentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int
    service_id: int | None
    title: str
    summary: str
    severity: str
    status: str
    root_cause: str | None
    resolution: str | None
    solution_verified: bool
    verified_by_id: int | None
    verified_at: Timestamp | None
    created_by_id: int | None
    created_at: Timestamp
    updated_at: Timestamp
    resolved_at: Timestamp | None


class IncidentDetail(IncidentView):
    service_name: str | None = None
    verified_by_name: str | None = None
    evidence: list[EvidenceView] = Field(default_factory=list)
    events: list[IncidentEventView] = Field(default_factory=list)
