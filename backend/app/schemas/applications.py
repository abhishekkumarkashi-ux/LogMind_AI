from datetime import UTC, datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    model_validator,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]
Timestamp = Annotated[
    datetime, PlainSerializer(lambda dt: dt.replace(tzinfo=UTC), return_type=datetime)
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ApplicationCreate(Input):
    name: Name
    environment: Name = "development"
    description: str = Field(default="", max_length=500)
    language: Label = ""
    framework: Label = ""


class Changes(Input):
    @model_validator(mode="after")
    def nonempty(self):
        if not self.model_fields_set or any(
            getattr(self, k) is None for k in self.model_fields_set
        ):
            raise ValueError("Supply at least one non-null field")
        return self


class ApplicationPatch(Changes):
    name: Name | None = None
    environment: Name | None = None
    description: str | None = Field(default=None, max_length=500)
    language: Label | None = None
    framework: Label | None = None


class ServiceCreate(Input):
    service_name: Name
    service_type: Name = "backend"
    version: Label = ""


class ServicePatch(Changes):
    service_name: Name | None = None
    service_type: Name | None = None
    version: Label | None = None


class MonitoredView(BaseModel):
    id: int
    created_at: Timestamp
    last_seen_at: Timestamp | None
    status: str


class AppView(MonitoredView):
    name: str
    environment: str
    description: str
    language: str
    framework: str
    updated_at: Timestamp


class ServiceView(MonitoredView):
    application_id: int
    service_name: str
    service_type: str
    version: str


class Lifetime(Input):
    expires_in_days: int = Field(default=90, ge=1, le=365, strict=True)


class KeyCreate(Lifetime):
    key_name: Name


class KeyView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int
    key_name: str
    key_prefix: str
    created_at: Timestamp
    expires_at: Timestamp
    last_used_at: Timestamp | None
    revoked_at: Timestamp | None
    status: str


class KeyIssued(KeyView):
    api_key: str


class Heartbeat(Input):
    service: Name | None = None


class Receipt(BaseModel):
    application_id: int
    service_id: int | None
    received_at: Timestamp
