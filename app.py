"""Dashboard Streamlit do meta de Pokémon TCG.

Roda com: streamlit run app.py
Lê os parquet em notebooks/cache e reusa as análises de `limitless`.
"""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from dashboard.data import DashboardData, load_cached_data, refresh_data
from dashboard.sections import (
    render_archetype,
    render_cards,
    render_overview,
    render_performance,
)
from dashboard.theme import apply_dark_theme
from limitless.collector import CollectFilters

st.set_page_config(page_title="Meta Pokémon TCG", page_icon="🃏", layout="wide")
apply_dark_theme()


@st.cache_data(show_spinner="Carregando dados em cache...")
def _load() -> DashboardData | None:
    """Carrega (e cacheia) os DataFrames em disco entre reruns."""
    return load_cached_data()


def _render_status(data: DashboardData) -> None:
    """Mostra período coberto e contagens na barra lateral."""
    if not data.tournaments_df.empty:
        periodo = data.tournaments_df["date"]
        st.caption(f"Período: {periodo.min()} → {periodo.max()}")
    c1, c2 = st.columns(2)
    c1.metric("Torneios", f"{len(data.tournaments_df):,}")
    c2.metric("Decks", f"{len(data.standings_df):,}")
    c3, c4 = st.columns(2)
    c3.metric("Linhas de cartas", f"{len(data.cards_df):,}")
    c4.metric("Partidas", f"{len(data.matches_df):,}")


def _render_refresh() -> None:
    """Expander com os filtros de coleta e o botão de re-coleta."""
    with st.expander("🔄 Atualizar dados"):
        days_back = st.number_input("Últimos N dias", 7, 120, 40)
        exclude_recent = st.number_input("Excluir últimos N dias", 0, 15, 5)
        min_players = st.number_input("Mín. jogadores", 0, 500, 20)
        fmt = st.text_input("Formato", "STANDARD")
        st.caption("Requer rede.")
        if st.button("Coletar agora", type="primary"):
            filters = CollectFilters(
                min_date=date.today() - timedelta(days=int(days_back)),
                max_date=date.today() - timedelta(days=int(exclude_recent)),
                min_players=int(min_players),
                formats=(fmt,) if fmt else (),
            )
            with st.spinner("Coletando da API Limitless..."):
                result = refresh_data(filters)
            st.cache_data.clear()
            if result.complete:
                msg = ("success", f"Completo: {len(result.tournaments_df)} torneios.")
            else:
                msg = (
                    "warning",
                    "Parcial — progresso salvo no cache; o dashboard só "
                    "atualiza quando a coleta completar. Clique de novo "
                    "para retomar.",
                )
            st.session_state["refresh_msg"] = msg
            st.rerun()


def main() -> None:
    """Monta a página: status + refresh na sidebar, análises nas tabs."""
    if "refresh_msg" in st.session_state:
        level, text = st.session_state.pop("refresh_msg")
        getattr(st, level)(text)

    st.title("🃏 Meta do Pokémon TCG")
    st.caption("Análise do metagame via API Limitless — dados em cache local.")

    data = _load()
    with st.sidebar:
        st.header("Dados")
        if data is not None:
            _render_status(data)
        _render_refresh()

    if data is None:
        st.warning(
            "Nenhum dado em cache. Use **🔄 Atualizar dados** na barra lateral "
            "para coletar, ou rode a coleta pelo notebook."
        )
        return

    tabs = st.tabs(
        [
            "📊 Visão geral",
            "🃏 Top cartas & techs",
            "🔍 Explorar arquétipo",
            "🏆 Performance & matchups",
        ]
    )
    with tabs[0]:
        render_overview(data)
    with tabs[1]:
        render_cards(data)
    with tabs[2]:
        render_archetype(data)
    with tabs[3]:
        render_performance(data)


main()
