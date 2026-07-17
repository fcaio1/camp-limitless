"""Testes para a camada de dados do dashboard (dashboard.data)."""

from unittest.mock import MagicMock, patch

import pandas as pd

from dashboard.data import (
    DATA_DIR,
    DashboardData,
    data_version,
    load_cached_data,
    refresh_data,
)
from limitless.collector import CollectFilters


def _write_parquets(directory, *, with_optional: bool = True) -> None:
    """Grava os parquet essenciais (e opcionais) num diretorio temporario."""
    pd.DataFrame(
        {
            "tournament_id": ["t1"],
            "player": ["p1"],
            "placing": [1],
            "deck_name": ["Charizard ex"],
            "card_name": ["Charizard ex"],
            "count": [4],
            "category": ["Pokemon"],
        }
    ).to_parquet(directory / "cards.parquet", index=False)
    pd.DataFrame(
        {
            "tournament_id": ["t1"],
            "player": ["p1"],
            "placing": [1],
            "drop": [0],
            "deck_name": ["Charizard ex"],
        }
    ).to_parquet(directory / "standings.parquet", index=False)
    if with_optional:
        pd.DataFrame({"id": ["t1"], "name": ["Tour 1"], "players": [100]}).to_parquet(
            directory / "tournaments.parquet", index=False
        )
        pd.DataFrame(
            {"tournament_id": ["t1"], "player1": ["p1"], "player2": ["p2"]}
        ).to_parquet(directory / "matches.parquet", index=False)


def test_load_cached_data_reads_four_parquet(tmp_path):
    """Le os 4 parquet e devolve os DataFrames no bundle."""
    _write_parquets(tmp_path)

    data = load_cached_data(tmp_path)

    assert isinstance(data, DashboardData)
    assert data.cards_df["card_name"].tolist() == ["Charizard ex"]
    assert data.standings_df["placing"].tolist() == [1]
    assert data.tournaments_df["id"].tolist() == ["t1"]
    assert data.matches_df["player1"].tolist() == ["p1"]


def test_load_cached_data_missing_optional_yields_empty(tmp_path):
    """Sem tournaments/matches, essenciais presentes -> bundle com DFs vazios."""
    _write_parquets(tmp_path, with_optional=False)

    data = load_cached_data(tmp_path)

    assert isinstance(data, DashboardData)
    assert data.tournaments_df.empty
    assert data.matches_df.empty


def test_load_cached_data_returns_none_when_essential_missing(tmp_path):
    """Faltando cards/standings, nao ha o que mostrar -> None."""
    assert load_cached_data(tmp_path) is None


def test_data_version_stable_when_unchanged(tmp_path):
    """Mesmos arquivos -> mesmo token (chave de cache estavel entre reruns)."""
    _write_parquets(tmp_path)

    assert data_version(tmp_path) == data_version(tmp_path)


def test_data_version_changes_when_parquet_changes(tmp_path):
    """Regravar um parquet com conteudo diferente muda o token."""
    _write_parquets(tmp_path)
    before = data_version(tmp_path)

    pd.DataFrame(
        {
            "tournament_id": ["t1", "t2"],
            "player": ["p1", "p2"],
            "placing": [1, 2],
            "drop": [0, 0],
            "deck_name": ["Charizard ex", "Dragapult ex"],
        }
    ).to_parquet(tmp_path / "standings.parquet", index=False)

    assert data_version(tmp_path) != before


def test_data_version_handles_missing_files(tmp_path):
    """Diretorio sem parquet nao levanta — retorna token mesmo assim."""
    token = data_version(tmp_path)

    assert isinstance(token, str)
    assert token != ""


def test_load_cached_data_sets_version(tmp_path):
    """O bundle carrega com o token dos parquet lidos."""
    _write_parquets(tmp_path)

    data = load_cached_data(tmp_path)

    assert data.version == data_version(tmp_path)
    assert data.version != ""


@patch("dashboard.data.collect_recent")
@patch("dashboard.data.LimitlessClient")
@patch("dashboard.data.load_settings")
def test_refresh_data_collects_into_data_dir(
    mock_load_settings, mock_client_cls, mock_collect
):
    """refresh_data chama collect_recent com os filtros e cache_dir=DATA_DIR."""
    mock_load_settings.return_value = MagicMock(base_url="http://api")
    sentinel = MagicMock()
    mock_collect.return_value = sentinel
    filters = CollectFilters(min_players=20)

    result = refresh_data(filters)

    assert result is sentinel
    args, kwargs = mock_collect.call_args
    assert args[0] is mock_client_cls.return_value
    assert args[1] is filters
    assert kwargs["cache_dir"] == DATA_DIR
