"""Render de cada tab do dashboard.

Cada funcao recebe o `DashboardData`, expoe os controles da secao e delega a
computacao aos wrappers cacheados de `dashboard.compute` (os `analysis.plot_*`
seguem diretos, alimentados pelos frames ja cacheados). Sem logica nova.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import streamlit as st

from dashboard import compute
from dashboard.data import DashboardData
from limitless import analysis


def _show_axes(ax) -> None:
    """Renderiza um Axes matplotlib e fecha a figura (evita leak entre reruns)."""
    fig = ax.get_figure()
    st.pyplot(fig)
    plt.close(fig)


def _column_axes(height: float = 3.6):
    """Axes dimensionado pra meia-coluna.

    st.pyplot encolhe o PNG ate a largura da coluna; uma figura larga demais
    chega a ~0.5 de escala e o texto vira metade do tamanho real.
    """
    _, ax = plt.subplots(figsize=(5.5, height))
    return ax


def render_overview(data: DashboardData) -> None:
    """Visao geral: participacao dos arquetipos + split por categoria."""
    st.subheader("Participação dos arquétipos no meta")
    share = compute.deck_share(data.cards_df, data.version)
    n_decks = st.slider("Arquétipos no gráfico", 5, 20, 10, key="ov_decks")
    chart, table = st.columns(2)
    with chart:
        _show_axes(
            analysis.plot_deck_share(
                share, n=n_decks, ax=_column_axes(max(3.6, n_decks * 0.28))
            )
        )
    with table:
        st.dataframe(share, width="stretch", hide_index=True)

    st.divider()
    st.subheader("Distribuição por categoria (Pokémon / Treinador / Energia)")
    global_cat = compute.category_distribution(data.cards_df, data.version)
    for col, (_, row) in zip(st.columns(len(global_cat)), global_cat.iterrows()):
        col.metric(row["category"], f"{row['share_pct']:.1f}%")

    by_deck = compute.category_distribution(data.cards_df, data.version, by_deck=True)
    n_cat = st.slider("Arquétipos no split", 5, 20, 10, key="ov_cat")
    _show_axes(analysis.plot_category_split(by_deck, top_decks=n_cat))


def render_cards(data: DashboardData) -> None:
    """Top cartas mais jogadas + cartas raras (tech choices)."""
    st.subheader("Top cartas mais jogadas")
    top_n = st.slider("Quantas cartas", 10, 50, 30, key="cards_topn")
    top = compute.top_cards(data.cards_df, data.version, top_n=top_n)
    chart, table = st.columns(2)
    with chart:
        n_bars = min(top_n, 20)
        _show_axes(
            analysis.plot_top_cards(
                top, n=n_bars, ax=_column_axes(max(3.6, n_bars * 0.28))
            )
        )
    with table:
        st.dataframe(top, width="stretch", hide_index=True)

    st.divider()
    st.subheader("Cartas raras / tech choices")
    max_decks = st.slider("Aparece em no máximo N decks", 1, 5, 2, key="cards_rare")
    rare = compute.rare_cards(data.cards_df, data.version, max_decks=max_decks)
    st.caption(f"{len(rare)} cartas em ≤ {max_decks} decks")
    st.dataframe(rare, width="stretch", hide_index=True)


def render_archetype(data: DashboardData) -> None:
    """Drill-down num arquetipo: cartas + performance + combos."""
    st.subheader("Explorar arquétipo")
    share = compute.deck_share(data.cards_df, data.version)
    deck_names = share["deck_name"].tolist()  # ja ordenado por share desc
    if not deck_names:
        st.info("Sem dados de arquétipos.")
        return

    deck = st.selectbox("Arquétipo", deck_names, key="arch_deck")
    top_n = st.slider("Quantas cartas", 10, 50, 30, key="arch_topn")

    archetype = compute.cards_by_archetype(
        data.cards_df, data.version, deck, top_n=top_n
    )
    perf = compute.card_performance_by_archetype(
        data.cards_df, data.standings_df, data.version, deck
    )
    table = archetype.merge(perf, on="card_name", how="left")
    st.markdown(
        f"**Cartas mais usadas em {deck}** — com a performance dos decks que as jogam"
    )
    st.dataframe(table, width="stretch", hide_index=True)

    st.divider()
    st.subheader("Combos — cartas que andam juntas")
    card_options = archetype["card_name"].tolist()
    if not card_options:
        return
    anchor = st.selectbox("Carta-âncora", card_options, key="arch_anchor")
    combos = compute.co_occurring_cards(
        data.cards_df, data.version, deck, anchor, top_n=top_n
    )
    chart, table = st.columns(2)
    with chart:
        if not combos.empty:
            n_bars = min(top_n, 20)
            _show_axes(
                analysis.plot_co_occurring_cards(
                    combos, n=n_bars, ax=_column_axes(max(3.6, n_bars * 0.28))
                )
            )
    with table:
        st.dataframe(combos, width="stretch", hide_index=True)


def render_performance(data: DashboardData) -> None:
    """Performance dos arquetipos + distribuicao + matriz de matchup."""
    st.subheader("Performance dos arquétipos")
    c1, c2 = st.columns(2)
    min_decks = c1.slider("Mín. aparições (anti-ruído)", 1, 30, 5, key="perf_min")
    win_top = c2.slider("Top N conta como vitória", 1, 8, 3, key="perf_win")

    perf = compute.deck_performance(
        data.standings_df, data.version, top_n=win_top, min_decks=min_decks
    )
    chart, table = st.columns(2)
    with chart:
        _show_axes(
            analysis.plot_deck_performance(perf, top_n=win_top, ax=_column_axes())
        )
    with table:
        st.dataframe(
            perf.sort_values("n_decks", ascending=False),
            width="stretch",
            hide_index=True,
        )

    st.divider()
    st.subheader("Distribuição das classificações (mediana + quartis)")
    n_dist = st.slider("Arquétipos no boxplot", 5, 20, 10, key="perf_dist")
    _show_axes(
        analysis.plot_placement_distribution(
            data.standings_df, top_n_decks=n_dist, min_decks=min_decks
        )
    )
    dist = compute.placement_distribution(
        data.standings_df, data.version, min_decks=min_decks
    )
    st.dataframe(dist, width="stretch", hide_index=True)

    st.divider()
    st.subheader("Matriz de matchup (winrate deck-vs-deck)")
    if data.matches_df.empty:
        st.info("Sem partidas coletadas — use 'Atualizar dados' pra baixar pairings.")
        return
    m1, m2 = st.columns(2)
    n_arch = m1.slider("Arquétipos na matriz", 5, 20, 12, key="mm_topn")
    min_games = m2.slider("Mín. partidas por célula", 1, 50, 20, key="mm_games")
    matrix = compute.matchup_matrix(
        data.matches_df, data.version, top_n=n_arch, min_games=min_games
    )
    if matrix.empty:
        st.warning("Nenhum par com partidas suficientes — diminua o mínimo.")
        return
    _show_axes(analysis.plot_matchup_heatmap(matrix))
    st.dataframe(matrix.round(1), width="stretch")
