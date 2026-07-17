"""Testes para os wrappers cacheados do dashboard (dashboard.compute).

Exigem streamlit (extra [app]); sem ele o modulo inteiro e pulado.
"""

import pandas as pd
import pytest

pytest.importorskip("streamlit")

from dashboard import compute  # noqa: E402
from limitless import analysis  # noqa: E402


@pytest.fixture
def cards_df() -> pd.DataFrame:
    """Fixture minima: 2 decks em 1 torneio."""
    rows = [
        ("t1", "p1", 1, "Charizard ex", "Charizard ex", 2, "Pokemon"),
        ("t1", "p1", 1, "Charizard ex", "Iono", 4, "Trainer"),
        ("t1", "p2", 2, "Dragapult ex", "Dragapult ex", 3, "Pokemon"),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "tournament_id",
            "player",
            "placing",
            "deck_name",
            "card_name",
            "count",
            "category",
        ],
    )


@pytest.fixture
def standings_df() -> pd.DataFrame:
    """Fixture minima de standings (com sentinela drop=0)."""
    rows = [
        ("t1", "p1", 1, "Charizard ex", 0),
        ("t1", "p2", 2, "Dragapult ex", 0),
    ]
    return pd.DataFrame(
        rows,
        columns=["tournament_id", "player", "placing", "deck_name", "drop"],
    )


def test_wrappers_are_cached():
    """Todos os wrappers sao decorados com st.cache_data (expoem .clear)."""
    for name in (
        "deck_share",
        "category_distribution",
        "top_cards",
        "rare_cards",
        "cards_by_archetype",
        "card_performance_by_archetype",
        "co_occurring_cards",
        "deck_performance",
        "placement_distribution",
        "matchup_matrix",
    ):
        assert hasattr(getattr(compute, name), "clear"), name


def test_deck_share_matches_analysis(cards_df):
    """Wrapper delega sem alterar o resultado."""
    result = compute.deck_share(cards_df, "v-share")

    pd.testing.assert_frame_equal(result, analysis.deck_share(cards_df))


def test_top_cards_matches_analysis(cards_df):
    """Parametros extras (top_n) chegam na funcao de analise."""
    result = compute.top_cards(cards_df, "v-top", top_n=2)

    pd.testing.assert_frame_equal(result, analysis.top_cards(cards_df, top_n=2))


def test_deck_performance_matches_analysis(standings_df):
    """Wrapper de performance delega com top_n/min_decks."""
    result = compute.deck_performance(standings_df, "v-perf", top_n=1, min_decks=1)

    pd.testing.assert_frame_equal(
        result, analysis.deck_performance(standings_df, top_n=1, min_decks=1)
    )
