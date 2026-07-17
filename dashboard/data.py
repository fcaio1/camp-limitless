"""Camada de dados do dashboard: carrega os parquet em cache e re-coleta.

Boundary de I/O do frontend. A leitura delega a `cache.read_dataframe`
(que ja trata OSError); a re-coleta reusa `collector.collect_recent` — nada
de computacao nova aqui.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from limitless import LimitlessClient, load_settings
from limitless.cache import read_dataframe
from limitless.collector import CollectFilters, CollectedData, collect_recent

# Os parquet vivem em notebooks/cache (onde o notebook os persiste), resolvido
# a partir deste arquivo pra independer do diretorio de onde o app roda.
DATA_DIR = Path(__file__).resolve().parent.parent / "notebooks" / "cache"

PARQUET_FILES = (
    "tournaments.parquet",
    "standings.parquet",
    "cards.parquet",
    "matches.parquet",
)

CLIENT_MIN_INTERVAL = 0.5  # throttle proativo, igual ao notebook


@dataclass
class DashboardData:
    """Os 4 DataFrames tidy que alimentam as analises (espelha CollectedData).

    version: token de dashboard.data.data_version — chave de cache barata
    usada pelos wrappers de dashboard.compute no lugar de hashear os frames.
    """

    tournaments_df: pd.DataFrame
    standings_df: pd.DataFrame
    cards_df: pd.DataFrame
    matches_df: pd.DataFrame
    version: str = ""


def data_version(data_dir: Path = DATA_DIR) -> str:
    """Token que muda quando qualquer parquet do diretorio muda (mtime+size)."""
    parts = []
    for name in PARQUET_FILES:
        path = data_dir / name
        try:
            stat = path.stat()
            parts.append(f"{name}:{stat.st_mtime_ns}:{stat.st_size}")
        except OSError:
            parts.append(f"{name}:absent")
    return "|".join(parts)


def load_cached_data(data_dir: Path = DATA_DIR) -> DashboardData | None:
    """Le os parquet em cache; None se faltarem os essenciais (cards/standings).

    tournaments/matches sao opcionais — se ausentes, viram DataFrame vazio
    (algumas analises nao dependem deles).
    """
    cards = read_dataframe(data_dir / "cards.parquet")
    standings = read_dataframe(data_dir / "standings.parquet")
    if cards is None or standings is None:
        return None

    tournaments = read_dataframe(data_dir / "tournaments.parquet")
    matches = read_dataframe(data_dir / "matches.parquet")
    return DashboardData(
        tournaments_df=tournaments if tournaments is not None else pd.DataFrame(),
        standings_df=standings,
        cards_df=cards,
        matches_df=matches if matches is not None else pd.DataFrame(),
        version=data_version(data_dir),
    )


def refresh_data(filters: CollectFilters) -> CollectedData:
    """Re-coleta da API no mesmo cache do notebook (um passe).

    Faz so uma passada: se vier `complete=False`, a UI avisa pra clicar de
    novo (retoma do cache). Reusa toda a orquestracao de `collect_recent`.
    """
    settings = load_settings()
    client = LimitlessClient(
        base_url=settings.base_url,
        min_interval=CLIENT_MIN_INTERVAL,
    )
    return collect_recent(client, filters, cache_dir=DATA_DIR)
