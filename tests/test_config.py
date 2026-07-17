"""Testes para limitless.config."""

from pathlib import Path

from limitless.config import Settings, load_settings


def test_settings_dataclass_has_expected_fields():
    """Settings expoe base_url, cache_dir e default_game."""
    settings = Settings(
        base_url="https://example.com/api",
        cache_dir=Path("cache"),
        default_game="PTCG",
    )

    assert settings.base_url == "https://example.com/api"
    assert settings.cache_dir == Path("cache")
    assert settings.default_game == "PTCG"


def test_load_settings_returns_defaults(monkeypatch, tmp_path):
    """Sem overrides no ambiente, load_settings retorna os defaults."""
    monkeypatch.chdir(tmp_path)

    settings = load_settings()

    assert settings.default_game == "PTCG"
    assert settings.base_url.startswith("https://")


def test_load_settings_overrides_base_url_and_cache_dir(monkeypatch, tmp_path):
    """Variaveis opcionais sobrescrevem defaults."""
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
    cache_path = tmp_path / "new_cache"
    monkeypatch.setenv("LIMITLESS_CACHE_DIR", str(cache_path))
    monkeypatch.chdir(tmp_path)

    settings = load_settings()

    assert settings.cache_dir.exists()
    assert settings.cache_dir.is_dir()
