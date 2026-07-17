"""Wrappers cacheados (st.cache_data) sobre as analises, pro dashboard.

Unica ponte entre Streamlit e `limitless.analysis` (que fica livre de
Streamlit). Os DataFrames entram com prefixo `_` — o Streamlit nao hasheia
esses argumentos — e a chave de cache vem do token `version`
(dashboard.data.data_version) + demais parametros. Sem isso, o st.tabs
re-executa as 4 tabs e recomputa toda analise a cada interacao de widget.
O botao de refresh invalida tudo via st.cache_data.clear().
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from limitless import analysis


@st.cache_data(show_spinner=False)
def deck_share(_cards_df: pd.DataFrame, version: str) -> pd.DataFrame:
    """Cache de analysis.deck_share, keyed por version."""
    return analysis.deck_share(_cards_df)


@st.cache_data(show_spinner=False)
def category_distribution(
    _cards_df: pd.DataFrame, version: str, by_deck: bool = False
) -> pd.DataFrame:
    """Cache de analysis.category_distribution, keyed por version+by_deck."""
    return analysis.category_distribution(_cards_df, by_deck=by_deck)


@st.cache_data(show_spinner=False)
def top_cards(_cards_df: pd.DataFrame, version: str, top_n: int = 30) -> pd.DataFrame:
    """Cache de analysis.top_cards, keyed por version+top_n."""
    return analysis.top_cards(_cards_df, top_n=top_n)


@st.cache_data(show_spinner=False)
def rare_cards(
    _cards_df: pd.DataFrame, version: str, max_decks: int = 3
) -> pd.DataFrame:
    """Cache de analysis.rare_cards, keyed por version+max_decks."""
    return analysis.rare_cards(_cards_df, max_decks=max_decks)


@st.cache_data(show_spinner=False)
def cards_by_archetype(
    _cards_df: pd.DataFrame, version: str, deck_name: str, top_n: int = 30
) -> pd.DataFrame:
    """Cache de analysis.cards_by_archetype, keyed por version+deck+top_n."""
    return analysis.cards_by_archetype(_cards_df, deck_name, top_n=top_n)


@st.cache_data(show_spinner=False)
def card_performance_by_archetype(
    _cards_df: pd.DataFrame,
    _standings_df: pd.DataFrame,
    version: str,
    deck_name: str,
) -> pd.DataFrame:
    """Cache de analysis.card_performance_by_archetype, keyed por version+deck."""
    return analysis.card_performance_by_archetype(_cards_df, _standings_df, deck_name)


@st.cache_data(show_spinner=False)
def co_occurring_cards(
    _cards_df: pd.DataFrame,
    version: str,
    deck_name: str,
    card_name: str,
    top_n: int = 30,
) -> pd.DataFrame:
    """Cache de analysis.co_occurring_cards, keyed por version+deck+carta."""
    return analysis.co_occurring_cards(_cards_df, deck_name, card_name, top_n=top_n)


@st.cache_data(show_spinner=False)
def deck_performance(
    _standings_df: pd.DataFrame, version: str, top_n: int = 3, min_decks: int = 5
) -> pd.DataFrame:
    """Cache de analysis.deck_performance, keyed por version+top_n+min_decks."""
    return analysis.deck_performance(_standings_df, top_n=top_n, min_decks=min_decks)


@st.cache_data(show_spinner=False)
def placement_distribution(
    _standings_df: pd.DataFrame, version: str, min_decks: int = 5
) -> pd.DataFrame:
    """Cache de analysis.placement_distribution, keyed por version+min_decks."""
    return analysis.placement_distribution(_standings_df, min_decks=min_decks)


@st.cache_data(show_spinner=False)
def matchup_matrix(
    _matches_df: pd.DataFrame, version: str, top_n: int = 12, min_games: int = 20
) -> pd.DataFrame:
    """Cache de analysis.matchup_matrix, keyed por version+top_n+min_games."""
    return analysis.matchup_matrix(_matches_df, top_n=top_n, min_games=min_games)
