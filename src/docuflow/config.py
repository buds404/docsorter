"""Application settings, loaded from environment variables or a local .env file.

Secrets (such as ANTHROPIC_API_KEY) are only ever read from the environment and are
never written to logs, the database or the web app.

Settings use the DOCUFLOW_ prefix. The DOCSORTER_ prefix from version 1 still works, so an
existing setup keeps running after the upgrade.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

VALID_PROVIDERS = {"ollama", "rules", "claude"}
LEGACY_PREFIX = "DOCSORTER_"
PREFIX = "DOCUFLOW_"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix=PREFIX, env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Storage
    data_dir: Path = Path("./data")
    inbox_dir: Path | None = None
    output_dir: Path | None = None
    database_url: str | None = Field(
        default=None,
        description="SQLAlchemy URL. Defaults to SQLite in the data folder. "
        "PostgreSQL works too: postgresql+psycopg://user:pass@host/db",
    )

    # Processing
    providers: str = Field(
        default="ollama,rules",
        description="Comma-separated classifier chain, tried in order. Rules is always the "
        "last fallback.",
    )
    confidence_threshold: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="Results below this are marked low confidence, and are never approved "
        "automatically.",
    )
    auto_approve: bool = Field(
        default=False,
        description="File high-confidence documents without a review. Off by default.",
    )
    keep_originals: bool = True
    redact_pii: bool = True
    max_file_mb: int = Field(default=20, ge=1, le=200)
    max_files_per_upload: int = Field(default=50, ge=1, le=500)
    max_pages: int = Field(default=50, ge=1, le=1000)
    max_chars_for_ai: int = Field(default=12000, ge=500, le=200000)
    ocr_enabled: bool = True
    workers: int = Field(default=2, ge=1, le=8)

    # Local AI (Ollama)
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout_s: float = 120.0

    # Optional cloud AI (Claude). Key is read from ANTHROPIC_API_KEY, without prefix.
    claude_model: str = "claude-opus-5-5"
    anthropic_api_key: SecretStr | None = Field(default=None, alias="ANTHROPIC_API_KEY")

    # Web server
    host: str = "127.0.0.1"
    port: int = 8000
    allowed_hosts: str = "localhost,127.0.0.1"
    api_token: SecretStr | None = None
    watch_interval_s: float = 3.0
    heartbeat_file: Path = Path("/tmp/docuflow-watcher.heartbeat")  # noqa: S108

    @field_validator("providers")
    @classmethod
    def _check_providers(cls, value: str) -> str:
        names = [p.strip().lower() for p in value.split(",") if p.strip()]
        unknown = set(names) - VALID_PROVIDERS
        if unknown:
            raise ValueError(f"Unknown providers: {sorted(unknown)}")
        return ",".join(names)

    @property
    def provider_list(self) -> list[str]:
        names = self.providers.split(",") if self.providers else []
        if "rules" not in names:
            names.append("rules")
        return names

    @property
    def inbox(self) -> Path:
        return (self.inbox_dir or self.data_dir / "inbox").resolve()

    @property
    def output(self) -> Path:
        return (self.output_dir or self.data_dir / "Documents").resolve()

    @property
    def staging(self) -> Path:
        """Private folder that holds documents until they are approved."""
        return (self.data_dir / "staging").resolve()

    @property
    def tmp(self) -> Path:
        return (self.data_dir / "tmp").resolve()

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'docuflow.db').resolve()}"

    @property
    def legacy_db_path(self) -> Path:
        return (self.data_dir / "docsorter.db").resolve()

    @property
    def max_file_bytes(self) -> int:
        return self.max_file_mb * 1024 * 1024

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.inbox, self.output, self.staging, self.tmp):
            Path(path).mkdir(parents=True, exist_ok=True)
        for private in (self.staging, self.tmp):
            private.chmod(0o700)


def _apply_legacy_env() -> None:
    """Accept DOCSORTER_* variables from version 1 when no DOCUFLOW_* value is set."""
    for key, value in list(os.environ.items()):
        if key.startswith(LEGACY_PREFIX):
            os.environ.setdefault(PREFIX + key[len(LEGACY_PREFIX) :], value)


@lru_cache
def get_settings() -> Settings:
    _apply_legacy_env()
    return Settings()
