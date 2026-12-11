"""Configuration defaults and safety clamps."""

from __future__ import annotations

from pathlib import Path

from portfolio_ai.config import Settings, public_host


def test_defaults_are_local_first() -> None:
    settings = Settings(_env_file=None)
    assert settings.ai_provider == "ollama"
    assert settings.base_url == "http://127.0.0.1:11434"
    assert settings.model == "llama3.2"
    assert settings.provider_is_local is True
    assert settings.ai_temperature == 0.35
    assert settings.ai_max_tokens == 700
    assert (
        settings.content_file == Path(__file__).resolve().parents[1] / "content" / "portfolio.json"
    )


def test_openai_defaults() -> None:
    settings = Settings(_env_file=None, ai_provider="openai")
    assert settings.base_url == "https://api.openai.com/v1"
    assert settings.model == "gpt-4.1-mini"
    assert settings.provider_is_local is False


def test_ipv6_loopback_is_local() -> None:
    settings = Settings(_env_file=None, ai_base_url="http://[::1]:11434")
    assert settings.provider_is_local is True
    assert settings.public_provider_host() == "http://[::1]:11434"


def test_numeric_settings_are_clamped() -> None:
    settings = Settings(_env_file=None, ai_temperature=7, ai_max_tokens=999_999)
    assert settings.ai_temperature == 1.0
    assert settings.ai_max_tokens == 2000

    settings = Settings(_env_file=None, ai_temperature=-3, ai_max_tokens=0)
    assert settings.ai_temperature == 0.0
    assert settings.ai_max_tokens == 1


def test_blank_secrets_become_none() -> None:
    settings = Settings(
        _env_file=None,
        ai_api_key="   ",
        service_token="  ",
        content_source_url=" ",
    )
    assert settings.ai_api_key is None
    assert settings.service_token is None
    assert settings.content_source_url is None


def test_cors_origins_are_split_and_normalized() -> None:
    settings = Settings(
        _env_file=None,
        cors_origins="http://localhost:3000/, https://example.com ",
    )
    assert settings.cors_origin_list == ["http://localhost:3000", "https://example.com"]


def test_public_host_hides_invalid_input() -> None:
    assert public_host("not a url") == "configured endpoint"
    assert public_host("https://api.example.com/v1/") == "https://api.example.com/v1"


def test_public_host_strips_credentials_and_query() -> None:
    assert (
        public_host("https://user:secret@api.example.com/v1?api-version=2026")
        == "https://api.example.com/v1"
    )
    assert "secret" not in public_host("https://user:secret@api.example.com/v1")
