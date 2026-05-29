"""Configuracoes carregadas de variaveis de ambiente / arquivo .env."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://play.limitlesstcg.com/api"
DEFAULT_CACHE_DIR = "cache"
DEFAULT_GAME = "PTCG"
PLACEHOLDER_KEYS = {"your_api_key_here", "your-api-key-here", "changeme"}


@dataclass(frozen=True)
class Settings:
    """Configuracoes imutaveis do projeto.

    api_key e opcional: a maioria dos endpoints publicos do Limitless
    funciona sem key (so /games/{id}/decks exige).
    """

    api_key: str | None
    base_url: str
    cache_dir: Path
    default_game: str


def load_settings() -> Settings:
    """Carrega configuracoes a partir do .env / variaveis de ambiente.

    A API key e opcional. Sem ela, o cliente funciona em modo anonimo
    (rate limits mais restritos; endpoint /games/{id}/decks indisponivel).
    """
    load_dotenv(find_dotenv(usecwd=True))

    raw_key = (os.getenv("LIMITLESS_API_KEY") or "").strip()
    api_key: str | None = (
        raw_key if raw_key and raw_key not in PLACEHOLDER_KEYS else None
    )
    if api_key is None:
        logger.warning(
            "Rodando sem API key (LIMITLESS_API_KEY nao definida). "
            "Rate limits serao mais restritos e /games/{id}/decks ficara indisponivel."
        )

    base_url = os.getenv("LIMITLESS_BASE_URL", DEFAULT_BASE_URL)
    cache_dir = Path(os.getenv("LIMITLESS_CACHE_DIR", DEFAULT_CACHE_DIR))
    default_game = os.getenv("LIMITLESS_DEFAULT_GAME", DEFAULT_GAME)

    cache_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        api_key=api_key,
        base_url=base_url,
        cache_dir=cache_dir,
        default_game=default_game,
    )
