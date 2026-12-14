"""Application configuration with strict local-only LLM endpoint enforcement."""

from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
BACKEND_DIR = Path(__file__).resolve().parent.parent


def _validate_local_loopback_url(value: str, field_label: str) -> str:
    """Enforce the local-only inference constraint by rejecting non-loopback hosts."""
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"{field_label} must use http or https.")
    hostname = (parsed.hostname or "").lower()
    if hostname not in LOCAL_LOOPBACK_HOSTS:
        raise ValueError(
            f"Local-only constraint violated for {field_label}: host "
            f"'{hostname or 'unknown'}' is not permitted. Only local loopback hosts "
            f"{sorted(LOCAL_LOOPBACK_HOSTS)} are allowed."
        )
    return value.strip().rstrip("/")


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or backend/.env."""

    llm_provider: Literal["canonical", "ollama"] = Field(
        default="canonical",
        description="Local inference backend: 'canonical' (Ubuntu Inference Snap) or 'ollama'.",
    )
    canonical_base_url: str = Field(
        default="http://127.0.0.1:8337/v1",
        description="Local Canonical Inference Snap OpenAI-compatible base URL.",
    )
    canonical_model: str = Field(
        default="gemma4-e2b-qat",
        description="Active Canonical Inference Snap model name.",
    )
    ollama_base_url: str = Field(
        default="http://127.0.0.1:11434",
        description="Local Ollama endpoint URL (must resolve to localhost/loopback).",
    )
    ollama_model: str = Field(
        default="gemma4:e4b",
        description="Local Ollama model tag to use for philosophical dialogue.",
    )
    llm_timeout_seconds: float = Field(
        default=120.0,
        gt=0.0,
        le=600.0,
        description="Timeout in seconds for local LLM inference requests.",
    )
    database_path: str = Field(
        default="data/philosophy_chat.db",
        description="Path to the SQLite database file.",
    )
    max_context_turns: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of prior user+assistant turns sent to the local model.",
    )
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        description="Comma-separated list of allowed frontend CORS origins.",
    )

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("canonical_base_url")
    @classmethod
    def validate_local_canonical_url(cls, value: str) -> str:
        """Ensure Canonical Inference Snap URL points strictly to local loopback."""
        return _validate_local_loopback_url(value, "CANONICAL_BASE_URL")

    @field_validator("ollama_base_url")
    @classmethod
    def validate_local_ollama_url(cls, value: str) -> str:
        """Ensure Ollama URL points strictly to local loopback."""
        return _validate_local_loopback_url(value, "OLLAMA_BASE_URL")

    @property
    def active_base_url(self) -> str:
        """Return the base URL for the currently selected local provider."""
        if self.llm_provider == "canonical":
            return self.canonical_base_url
        return self.ollama_base_url

    @property
    def active_model(self) -> str:
        """Return the model identifier for the currently selected local provider."""
        if self.llm_provider == "canonical":
            return self.canonical_model
        return self.ollama_model

    @property
    def resolved_database_path(self) -> Path:
        """Return an absolute path for the SQLite database file."""
        db_path = Path(self.database_path)
        if db_path.is_absolute():
            return db_path
        return BACKEND_DIR / db_path

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
