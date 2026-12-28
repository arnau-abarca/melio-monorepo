"""Application settings (task 1.4).

Every value can be set through an environment variable or `backend/.env`.
Defaults are safe for local work: SQLite in `backend/data/` and the free test
providers, so the application runs without API keys and at no cost.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MELIO_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["local", "test", "production"] = "local"
    data_dir: Path = BACKEND_DIR / "data"
    database_url: str | None = None  # None means a SQLite file in data_dir
    privacy_notice_version: str = "v1"

    llm_provider: Literal["fake", "anthropic"] = "fake"
    llm_model: str = "claude-opus-5-5"
    # Only to compare versions of the agent instructions. None means the current one.
    agent_instructions: str | None = None
    image_provider: Literal["fake", "gemini"] = "fake"
    image_model: str = "gemini-nano-banana-3"
    # False only if `melio-worker` runs on its own: two workers would make the same images.
    worker_in_api: bool = True

    # Standard variable names, without the MELIO_ prefix.
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    gemini_api_key: SecretStr | None = Field(default=None, validation_alias="GEMINI_API_KEY")

    @model_validator(mode="after")
    def _keys_for_real_providers(self) -> Self:
        if self.llm_provider == "anthropic" and not self.anthropic_api_key:
            raise ValueError("MELIO_LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY")
        if self.image_provider == "gemini" and not self.gemini_api_key:
            raise ValueError("MELIO_IMAGE_PROVIDER=gemini needs GEMINI_API_KEY")
        return self

    @property
    def resolved_database_url(self) -> str:
        return self.database_url or f"sqlite+aiosqlite:///{self.data_dir / 'melio.db'}"


@lru_cache
def get_settings() -> Settings:
    """The settings for this process, read once."""
    return Settings()
