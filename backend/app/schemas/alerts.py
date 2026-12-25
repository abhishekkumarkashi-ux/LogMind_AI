from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.applications import Input, Name, Timestamp


class RuleInput(Input):
    application_id: int = Field(gt=0, le=9223372036854775807)
    rule_name: Name
    metric: Literal[
        "anomaly_count",
        "error_count",
        "error_rate",
        "critical_count",
        "average_ms",
        "cpu_percent",
        "memory_percent",
        "heartbeat_age",
    ]
    operator: Literal[">", ">="] = ">"
    threshold: float = Field(ge=0, le=86400000, allow_inf_nan=False)
    time_window_seconds: int = Field(default=300, ge=0, le=86400)
    cooldown_seconds: int = Field(default=300, ge=0, le=604800)
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "HIGH"
    enabled: bool = True

    @model_validator(mode="after")
    def valid(self):
        if self.metric in ("cpu_percent", "memory_percent", "error_rate") and self.threshold > 100:
            raise ValueError("Percentage must be within 0–100")
        if self.metric == "heartbeat_age":
            if self.threshold < 1:
                raise ValueError("Enter heartbeat age in seconds")
            self.time_window_seconds = 0
        elif self.metric not in ("cpu_percent", "memory_percent") and self.time_window_seconds < 5:
            raise ValueError("Use at least five seconds")
        return self


class RuleView(RuleInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: Timestamp
    last_triggered_at: Timestamp | None
    in_breach: bool


class EventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int
    alert_id: int
    kind: str
    message: str
    severity: str
    created_at: Timestamp


class AlertView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int
    rule_id: int
    message: str
    severity: str
    status: str
    triggered_at: Timestamp
    acknowledged_at: Timestamp | None
    resolved_at: Timestamp | None
