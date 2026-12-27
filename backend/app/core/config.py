import os
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
LOCAL = Path(os.getenv("LOCALAPPDATA", Path.home() / ".local/share"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LOGMIND_", env_file=ROOT / ".env")
    data_dir: Path = LOCAL / "LogMindAI/data"
    busy_timeout_ms: int = Field(default=3000, ge=100, le=10000)

    profile: Literal["standard", "low_memory"] = "standard"
    log_batch_size: int = Field(default=64, ge=1, le=100)
    sqlite_cache_kib: int = Field(default=2000, ge=256, le=8192)
    model_cache_entries: int = Field(default=4, ge=1, le=16)
    ml_training_enabled: bool = True

    @model_validator(mode="before")
    @classmethod
    def apply_profile(cls, values):
        if isinstance(values, dict) and values.get("profile") == "low_memory":
            return {
                "pending_log_limit": 500,
                "log_batch_size": 50,
                "sqlite_cache_kib": 1024,
                "model_cache_entries": 2,
                **values,
            }
        return values

    pending_log_limit: int = Field(default=4096, ge=100, le=100000)
    session_hours: int = Field(default=12, ge=1, le=168)
    secure_cookie: bool = False

    @field_validator("data_dir")
    @classmethod
    def local_only(cls, value: Path) -> Path:
        path = value.expanduser().resolve()
        if any(part.lower().startswith("onedrive") for part in path.parts):
            raise ValueError("Choose a local directory outside OneDrive")
        return path

    @property
    def database(self) -> Path:
        return self.data_dir / "logmind.sqlite3"
