"""Application settings, loaded from environment variables or a local .env file.

Secrets (such as ANTHROPIC_API_KEY) are only ever read from the environment and are
never written to logs, the database or the dashboard.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

VALID_PROVIDERS = {"ollama", "rules", "claude"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DOCSORTER_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Folders
    data_dir: Path = Path("./data")
    inbox_dir: Path | None = None
    output_dir: Path | None = None
    review_dir_name: str = "Needs_Review"

    # Processing
    providers: str = Field(
        default="ollama,rules",
        description="Comma-separated classifier chain, tried in order. Rules is always the last "
        "fallback.",
    )
    confidence_threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    keep_originals: bool = True
    redact_pii: bool = True
    max_file_mb: int = Field(default=20, ge=1, le=200)
    max_pages: int = Field(default=50, ge=1, le=1000)
    max_chars_for_ai: int = Field(default=12000, ge=500, le=200000)
    ocr_enabled: bool = True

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
        return (self.output_dir or self.data_dir / "organized").resolve()

    @property
    def db_path(self) -> Path:
        return (self.data_dir / "docsorter.db").resolve()

    @property
    def max_file_bytes(self) -> int:
        return self.max_file_mb * 1024 * 1024

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.inbox, self.output, self.output / self.review_dir_name):
            Path(path).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
