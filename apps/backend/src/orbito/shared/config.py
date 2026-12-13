"""Runtime configuration loaded from environment variables per ADR-0003."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> Path:
    """Resolve an OS-appropriate local data directory when ORBITO_DATA_DIR is unset."""
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "Orbito"
    return Path.home() / ".local" / "share" / "orbito"


class Settings(BaseSettings):
    """Application settings supplied by Tauri (Managed Mode) or developer shell (Dev Mode)."""

    model_config = SettingsConfigDict(
        env_prefix="ORBITO_",
        extra="ignore",
    )

    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8765, ge=1, le=65535)
    auth_token: str | None = Field(
        default=None,
        description="Per-launch 256-bit local IPC token provided by Tauri in Managed Mode.",
    )
    data_dir: Path = Field(default_factory=_default_data_dir)
    dev_mode: bool = Field(
        default=False,
        description="When True, allows Vite dev origin and optional tokenless local development.",
    )
    parent_pid: int | None = Field(
        default=None,
        description="Optional parent Tauri PID monitored to prevent zombie backend processes.",
    )
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://tauri.localhost",
            "https://tauri.localhost",
            "tauri://localhost",
        ]
    )

    @property
    def orbito_db_path(self) -> Path:
        """Primary domain SQLite database path."""
        return self.data_dir / "orbito.db"

    @property
    def checkpoints_db_path(self) -> Path:
        """Dedicated LangGraph checkpointer SQLite path (isolated from orbito.db per ADR-0001)."""
        return self.data_dir / "agent_checkpoints.db"

    @property
    def database_url(self) -> str:
        """SQLAlchemy SQLite URL for orbito.db."""
        return f"sqlite:///{self.orbito_db_path.as_posix()}"

    @property
    def effective_cors_origins(self) -> list[str]:
        origins = list(self.cors_origins)
        if self.dev_mode:
            for dev_origin in ("http://localhost:1420", "http://127.0.0.1:1420"):
                if dev_origin not in origins:
                    origins.append(dev_origin)
        return origins


def get_settings() -> Settings:
    """Create a Settings instance from the current environment."""
    return Settings()
