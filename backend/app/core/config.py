import os
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
LOCAL = Path(os.getenv("LOCALAPPDATA", Path.home() / ".local/share"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LOGMIND_", env_file=ROOT / ".env")
    data_dir: Path = LOCAL / "LogMindAI/data"
    busy_timeout_ms: int = Field(default=3000, ge=100, le=10000)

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
