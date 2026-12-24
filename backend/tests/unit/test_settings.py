"""Settings defaults and rules (task 1.4)."""

import pytest
from pydantic import ValidationError

from melio.infra.settings import BACKEND_DIR, Settings

ENV_VARS = [
    "MELIO_ENVIRONMENT",
    "MELIO_DATA_DIR",
    "MELIO_DATABASE_URL",
    "MELIO_PRIVACY_NOTICE_VERSION",
    "MELIO_LLM_PROVIDER",
    "MELIO_LLM_MODEL",
    "MELIO_IMAGE_PROVIDER",
    "MELIO_IMAGE_MODEL",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
]


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def make(**kwargs: object) -> Settings:
    return Settings(_env_file=None, **kwargs)  # type: ignore[call-arg]


def test_defaults_without_env_file(clean_env: None) -> None:
    s = make()
    assert s.environment == "local"
    assert s.llm_provider == "fake"
    assert s.image_provider == "fake"
    assert s.llm_model == "claude-opus-5-5"
    assert s.image_model == "gemini-nano-banana-3"
    assert s.data_dir == BACKEND_DIR / "data"
    assert s.resolved_database_url == f"sqlite+aiosqlite:///{BACKEND_DIR / 'data' / 'melio.db'}"
    assert s.anthropic_api_key is None


def test_environment_variables_override_defaults(
    clean_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MELIO_ENVIRONMENT", "test")
    monkeypatch.setenv("MELIO_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    s = make()
    assert s.environment == "test"
    assert s.resolved_database_url == "sqlite+aiosqlite:///:memory:"


def test_real_provider_needs_its_key(clean_env: None) -> None:
    with pytest.raises(ValidationError, match="ANTHROPIC_API_KEY"):
        make(llm_provider="anthropic")
    with pytest.raises(ValidationError, match="GEMINI_API_KEY"):
        make(image_provider="gemini")


def test_keys_are_hidden_when_printed(clean_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret-value")
    s = make(llm_provider="anthropic")
    assert "sk-ant-secret-value" not in repr(s)
    assert s.anthropic_api_key is not None
    assert s.anthropic_api_key.get_secret_value() == "sk-ant-secret-value"


def test_unknown_environment_is_rejected(clean_env: None) -> None:
    with pytest.raises(ValidationError):
        make(environment="staging")
