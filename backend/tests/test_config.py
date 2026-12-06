"""Configuration must fail fast and never leak secrets."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Environment, Settings


def test_blank_secrets_are_treated_as_unset() -> None:
    settings = Settings(_env_file=None, gemini_api_key="   ", qdrant_api_key="")

    assert settings.gemini_api_key is None
    assert settings.llm_configured is False


def test_configured_key_enables_llm_flag() -> None:
    settings = Settings(_env_file=None, gemini_api_key="example-key")

    assert settings.llm_configured is True


def test_secret_is_not_exposed_in_repr() -> None:
    settings = Settings(_env_file=None, gemini_api_key="super-secret-value")

    assert "super-secret-value" not in repr(settings)
    assert "super-secret-value" not in str(settings.model_dump())


def test_cors_origins_accept_json_array() -> None:
    settings = Settings(_env_file=None, cors_origins='["https://app.example.com"]')

    assert settings.cors_origins == ["https://app.example.com"]


def test_cors_origins_accept_comma_separated_list() -> None:
    settings = Settings(_env_file=None, cors_origins="http://a.test, http://b.test")

    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_unknown_environment_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="not-a-real-env")


def test_database_url_requires_async_driver() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql://user:pass@localhost/db")


def test_sql_row_limit_is_bounded() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, sql_max_rows=0)


def test_cache_produces_single_settings_instance() -> None:
    from app.core.config import get_settings

    get_settings.cache_clear()
    assert get_settings() is get_settings()
    get_settings.cache_clear()


def test_environment_defaults_to_development() -> None:
    settings = Settings(_env_file=None)

    assert settings.environment is Environment.development
