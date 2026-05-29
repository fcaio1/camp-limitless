"""Testes para limitless.config."""

import logging
from pathlib import Path

from limitless.config import Settings, load_settings


def test_settings_dataclass_has_expected_fields():
    """Settings expoe api_key, base_url, cache_dir e default_game."""
    settings = Settings(
        api_key="abc",
        base_url="https://example.com/api",
        cache_dir=Path("cache"),
        default_game="PTCG",
    )

    assert settings.api_key == "abc"
    assert settings.base_url == "https://example.com/api"
    assert settings.cache_dir == Path("cache")
    assert settings.default_game == "PTCG"


def test_settings_accepts_none_api_key():
    """Sem API key, Settings ainda e valido (uso anonimo)."""
    settings = Settings(
        api_key=None,
        base_url="https://example.com/api",
        cache_dir=Path("cache"),
        default_game="PTCG",
    )

    assert settings.api_key is None


def test_load_settings_reads_env_var(monkeypatch, tmp_path):
    """load_settings le LIMITLESS_API_KEY do ambiente."""
    monkeypatch.setenv("LIMITLESS_API_KEY", "test_key_123")
    monkeypatch.chdir(tmp_path)

    settings = load_settings()

    assert settings.api_key == "test_key_123"
    assert settings.default_game == "PTCG"
    assert settings.base_url.startswith("https://")


def test_load_settings_returns_none_when_key_missing(monkeypatch, tmp_path, caplog):
    """Sem LIMITLESS_API_KEY, retorna Settings com api_key=None + warning."""
    monkeypatch.delenv("LIMITLESS_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)

    with caplog.at_level(logging.WARNING, logger="limitless.config"):
        settings = load_settings()

    assert settings.api_key is None
    assert any("sem api key" in rec.message.lower() for rec in caplog.records)


def test_load_settings_empty_key_treated_as_missing(monkeypatch, tmp_path):
    """LIMITLESS_API_KEY=<vazio> conta como ausente."""
    monkeypatch.setenv("LIMITLESS_API_KEY", "")
    monkeypatch.chdir(tmp_path)

    settings = load_settings()

    assert settings.api_key is None


def test_load_settings_placeholder_treated_as_missing(monkeypatch, tmp_path):
    """Placeholder do .env.example nao deve ser usado como key real."""
    monkeypatch.setenv("LIMITLESS_API_KEY", "your_api_key_here")
    monkeypatch.chdir(tmp_path)

    settings = load_settings()

    assert settings.api_key is None


def test_load_settings_overrides_base_url_and_cache_dir(monkeypatch, tmp_path):
    """Variaveis opcionais sobrescrevem defaults."""
    monkeypatch.setenv("LIMITLESS_API_KEY", "key")
    monkeypatch.setenv("LIMITLESS_BASE_URL", "https://other.example/api")
    monkeypatch.setenv("LIMITLESS_CACHE_DIR", str(tmp_path / "mycache"))
    monkeypatch.setenv("LIMITLESS_DEFAULT_GAME", "VGC")
    monkeypatch.chdir(tmp_path)

    settings = load_settings()

    assert settings.base_url == "https://other.example/api"
    assert settings.cache_dir == tmp_path / "mycache"
    assert settings.default_game == "VGC"


def test_load_settings_creates_cache_dir(monkeypatch, tmp_path):
    """cache_dir e criado se nao existir."""
    monkeypatch.setenv("LIMITLESS_API_KEY", "key")
    cache_path = tmp_path / "new_cache"
    monkeypatch.setenv("LIMITLESS_CACHE_DIR", str(cache_path))
    monkeypatch.chdir(tmp_path)

    settings = load_settings()

    assert settings.cache_dir.exists()
    assert settings.cache_dir.is_dir()
