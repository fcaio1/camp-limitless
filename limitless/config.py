"""Configuracoes carregadas de variaveis de ambiente / arquivo .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

DEFAULT_BASE_URL = "https://play.limitlesstcg.com/api"
DEFAULT_CACHE_DIR = "cache"
DEFAULT_GAME = "PTCG"


@dataclass(frozen=True)
class Settings:
    """Configuracoes imutaveis do projeto."""

    base_url: str
    cache_dir: Path
    default_game: str


def load_settings() -> Settings:
    """Carrega configuracoes a partir do .env / variaveis de ambiente."""
    load_dotenv(find_dotenv(usecwd=True))

    base_url = os.getenv("LIMITLESS_BASE_URL", DEFAULT_BASE_URL)
    cache_dir = Path(os.getenv("LIMITLESS_CACHE_DIR", DEFAULT_CACHE_DIR))
    default_game = os.getenv("LIMITLESS_DEFAULT_GAME", DEFAULT_GAME)

    cache_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        base_url=base_url,
        cache_dir=cache_dir,
        default_game=default_game,
    )
