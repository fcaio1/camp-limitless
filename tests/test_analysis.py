"""Testes para limitless.analysis."""

from datetime import date

import pandas as pd
import pytest

import matplotlib

matplotlib.use("Agg")  # backend nao-interativo para CI/headless

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import to_hex  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from limitless.analysis import (  # noqa: E402
    CATEGORY_COLORS,
    avg_placement,
    card_performance_by_archetype,
    cards_by_archetype,
    category_distribution,
    co_occurring_cards,
    deck_performance,
    deck_share,
    deck_share_by_size,
    drop_rate,
    grinder_performance_by_deck,
    matchup_matrix,
    matchup_table,
    meta_diversity_by_week,
    mirror_rate,
    performance_by_experience,
    placement_distribution,
    plot_category_split,
    plot_co_occurring_cards,
    plot_deck_performance,
    plot_deck_share,
    plot_matchup_heatmap,
    plot_meta_diversity,
    plot_placement_distribution,
    plot_top_cards,
    plot_winrate_by_phase,
    rare_cards,
    tie_rate,
    top_cards,
    winrate,
    winrate_by_phase,
)


@pytest.fixture
def cards_df() -> pd.DataFrame:
    """Fixture: 2 torneios, 3 decks, varias cartas."""
    rows = [
        # Torneio 1 - jogador 1 (Charizard ex)
        ("t1", "p1", 1, "Charizard ex", "Charizard ex", 2, "Pokemon"),
        ("t1", "p1", 1, "Charizard ex", "Iono", 4, "Trainer"),
        ("t1", "p1", 1, "Charizard ex", "Fire Energy", 8, "Energy"),
        # Torneio 1 - jogador 2 (Charizard ex, mesma lista quase)
        ("t1", "p2", 2, "Charizard ex", "Charizard ex", 3, "Pokemon"),
        ("t1", "p2", 2, "Charizard ex", "Iono", 4, "Trainer"),
        ("t1", "p2", 2, "Charizard ex", "Boss's Orders", 2, "Trainer"),
        # Torneio 1 - jogador 3 (Dragapult ex)
        ("t1", "p3", 3, "Dragapult ex", "Dragapult ex", 3, "Pokemon"),
        ("t1", "p3", 3, "Dragapult ex", "Iono", 4, "Trainer"),
        ("t1", "p3", 3, "Dragapult ex", "Psychic Energy", 6, "Energy"),
        # Torneio 2 - jogador 4 (Dragapult ex)
        ("t2", "p4", 1, "Dragapult ex", "Dragapult ex", 4, "Pokemon"),
        ("t2", "p4", 1, "Dragapult ex", "Iono", 3, "Trainer"),
        ("t2", "p4", 1, "Dragapult ex", "Buddy-Buddy Poffin", 1, "Trainer"),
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


def test_top_cards_ranks_by_total_copies(cards_df):
    """Top cartas: maior total de copias primeiro."""
    result = top_cards(cards_df, top_n=10)

    assert result.iloc[0]["card_name"] == "Iono"
    assert result.iloc[0]["total_copies"] == 15
    assert {"card_name", "total_copies", "decks_with_card", "inclusion_pct"}.issubset(
        result.columns
    )


def test_top_cards_inclusion_pct(cards_df):
    """inclusion_pct = decks_com_carta / total_decks."""
    result = top_cards(cards_df, top_n=10)
    iono = result[result["card_name"] == "Iono"].iloc[0]

    assert iono["decks_with_card"] == 4
    assert iono["inclusion_pct"] == pytest.approx(100.0)


def test_top_cards_respects_top_n(cards_df):
    result = top_cards(cards_df, top_n=3)
    assert len(result) == 3


def test_cards_by_archetype_filters_correctly(cards_df):
    """cards_by_archetype filtra por nome do deck."""
    result = cards_by_archetype(cards_df, "Charizard ex")

    names = set(result["card_name"])
    assert "Charizard ex" in names
    assert "Boss's Orders" in names
    assert "Dragapult ex" not in names


def test_cards_by_archetype_unknown_deck_returns_empty(cards_df):
    result = cards_by_archetype(cards_df, "Nonexistent Deck")
    assert result.empty


def test_cards_by_archetype_avg_copies(cards_df):
    """avg_copies media de copias por deck que inclui a carta."""
    result = cards_by_archetype(cards_df, "Charizard ex")
    charizard = result[result["card_name"] == "Charizard ex"].iloc[0]

    assert charizard["avg_copies"] == pytest.approx(2.5)
    assert charizard["inclusion_pct"] == pytest.approx(100.0)


def test_category_distribution_global(cards_df):
    """Soma de copias por categoria no meta inteiro."""
    result = category_distribution(cards_df)

    assert set(result["category"]) == {"Pokemon", "Trainer", "Energy"}
    pokemon = result[result["category"] == "Pokemon"].iloc[0]
    assert pokemon["total_copies"] == 12  # 2+3+3+4


def test_category_distribution_by_deck(cards_df):
    """by_deck=True quebra por arquetipo."""
    result = category_distribution(cards_df, by_deck=True)

    assert "deck_name" in result.columns
    decks = set(result["deck_name"])
    assert decks == {"Charizard ex", "Dragapult ex"}


def test_rare_cards_filters_by_max_decks(cards_df):
    """rare_cards traz cartas em <= max_decks."""
    result = rare_cards(cards_df, max_decks=1)

    names = set(result["card_name"])
    assert "Boss's Orders" in names  # so em p2
    assert "Buddy-Buddy Poffin" in names  # so em p4
    assert "Iono" not in names  # esta em todos os decks


def test_cards_by_archetype_same_player_in_multiple_tournaments():
    """Mesmo nome de jogador em 2 torneios = 2 decks, nao 1.

    Bug: usar player.nunique() colapsa os dois e gera avg_copies > 4.
    """
    rows = [
        ("t1", "fcaio", 1, "Charizard ex", "Iono", 4, "Trainer"),
        ("t2", "fcaio", 1, "Charizard ex", "Iono", 4, "Trainer"),
    ]
    df = pd.DataFrame(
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

    result = cards_by_archetype(df, "Charizard ex")
    iono = result[result["card_name"] == "Iono"].iloc[0]

    assert iono["decks_with_card"] == 2  # nao 1
    assert iono["avg_copies"] == pytest.approx(4.0)  # nao 8.0
    assert iono["inclusion_pct"] == pytest.approx(100.0)


def test_top_cards_same_player_in_multiple_tournaments():
    """Mesma checagem para top_cards: contagem de decks deve usar (torneio, jogador)."""
    rows = [
        ("t1", "fcaio", 1, "Charizard ex", "Iono", 4, "Trainer"),
        ("t2", "fcaio", 1, "Charizard ex", "Iono", 4, "Trainer"),
    ]
    df = pd.DataFrame(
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

    result = top_cards(df, top_n=10)
    iono = result[result["card_name"] == "Iono"].iloc[0]

    assert iono["decks_with_card"] == 2
    assert iono["inclusion_pct"] == pytest.approx(100.0)


def test_deck_share_counts_unique_players(cards_df):
    """deck_share: % de jogadores por arquetipo."""
    result = deck_share(cards_df)

    assert {"deck_name", "n_players", "share_pct"}.issubset(result.columns)
    assert result["n_players"].sum() == 4  # p1, p2, p3, p4
    char = result[result["deck_name"] == "Charizard ex"].iloc[0]
    assert char["n_players"] == 2
    assert char["share_pct"] == pytest.approx(50.0)


def test_plot_deck_share_desenha_barras(cards_df):
    """Share vira barras horizontais — uma por arquetipo, nao fatias de pizza."""
    share = deck_share(cards_df)

    ax = plot_deck_share(share, n=10)

    assert {t.get_text() for t in ax.get_yticklabels()} == {
        "Charizard ex",
        "Dragapult ex",
    }
    assert all(isinstance(patch, Rectangle) for patch in ax.patches)


def test_plot_deck_share_agrupa_a_cauda(cards_df):
    """A cauda alem de n vira uma barra propria com a soma do share.

    O rotulo nao pode ser "Other": esse ja e um arquetipo real da Limitless.
    """
    share = deck_share(cards_df)

    ax = plot_deck_share(share, n=1)

    larguras = {
        label.get_text(): patch.get_width()
        for label, patch in zip(ax.get_yticklabels(), ax.patches)
    }
    assert larguras["Demais arquetipos"] == pytest.approx(50.0)


def test_plot_deck_share_aceita_ax(cards_df):
    """Passar um ax pronto deixa o dashboard dimensionar a figura."""
    _, ax = plt.subplots(figsize=(5.5, 3.6))

    assert plot_deck_share(deck_share(cards_df), n=10, ax=ax) is ax


def test_plot_top_cards_smoke(cards_df):
    """Smoke test: top cards desenha barras no ax recebido."""
    ax = plot_top_cards(top_cards(cards_df, top_n=5), n=5)

    assert ax.patches


def test_category_distribution_by_deck_traz_n_decks(cards_df):
    """by_deck=True inclui n_decks — a participacao do arquetipo no meta.

    share_pct ali e share DENTRO do deck (soma 100 por arquetipo), entao nao
    serve pra ranquear arquetipo nenhum.
    """
    result = category_distribution(cards_df, by_deck=True)

    char = result[result["deck_name"] == "Charizard ex"].iloc[0]
    assert char["n_decks"] == 2  # p1 e p2


@pytest.fixture
def cards_df_participacao_desigual() -> pd.DataFrame:
    """3 arquetipos com 3, 2 e 1 deck — ordem alfabetica != participacao."""
    rows = [
        ("t1", "p1", 1, "Beta", "Iono", 4, "Trainer"),
        ("t1", "p2", 2, "Beta", "Iono", 4, "Trainer"),
        ("t1", "p3", 3, "Beta", "Iono", 4, "Trainer"),
        ("t1", "p4", 4, "Gamma", "Iono", 4, "Trainer"),
        ("t1", "p5", 5, "Gamma", "Iono", 4, "Trainer"),
        ("t1", "p6", 6, "Alpha", "Iono", 4, "Trainer"),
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


def test_plot_category_split_ordena_por_participacao(cards_df_participacao_desigual):
    """Maior participacao no meta em cima, menor embaixo."""
    by_deck = category_distribution(cards_df_participacao_desigual, by_deck=True)

    ax = plot_category_split(by_deck, top_decks=3)

    # get_yticklabels vem de baixo pra cima; invertido = de cima pra baixo.
    de_cima_pra_baixo = [t.get_text() for t in ax.get_yticklabels()][::-1]
    assert de_cima_pra_baixo == ["Beta", "Gamma", "Alpha"]


def test_plot_category_split_respeita_top_decks(cards_df_participacao_desigual):
    """top_decks corta a cauda pelos menos participativos."""
    by_deck = category_distribution(cards_df_participacao_desigual, by_deck=True)

    ax = plot_category_split(by_deck, top_decks=2)

    assert {t.get_text() for t in ax.get_yticklabels()} == {"Beta", "Gamma"}


def test_plot_category_split_cor_segue_a_categoria(cards_df):
    """Cor mapeia pelo nome da categoria, nao pela posicao da coluna.

    Sem Pokemon no recorte, Energy vira a primeira coluna do pivot — se a cor
    saisse da posicao, Energy herdaria o azul que e de Pokemon.
    """
    by_deck = category_distribution(cards_df, by_deck=True)
    sem_pokemon = by_deck[by_deck["category"] != "Pokemon"]

    ax = plot_category_split(sem_pokemon, top_decks=2)

    handles, labels = ax.get_legend_handles_labels()
    cores = {
        label: to_hex(handle.patches[0].get_facecolor())
        for handle, label in zip(handles, labels)
    }
    assert cores["Energy"] == CATEGORY_COLORS["Energy"]
    assert cores["Trainer"] == CATEGORY_COLORS["Trainer"]


@pytest.fixture
def standings_df() -> pd.DataFrame:
    """Fixture: 3 arquetipos com tamanhos de amostra diferentes p/ testar min_decks.

    - Charizard ex: 6 decks, placings [1,3,5,7,4,7] -> avg=4.5, top3=2 (33.3%).
    - Dragapult ex: 5 decks, placings [2,1,3,4,3]   -> avg=2.6, top3=4 (80%).
    - Lugia VSTAR: 2 decks (abaixo de min_decks=5).
    """
    rows = [
        ("t1", "p1", 1, "Charizard ex"),
        ("t1", "p2", 3, "Charizard ex"),
        ("t1", "p3", 5, "Charizard ex"),
        ("t2", "p4", 7, "Charizard ex"),
        ("t2", "p5", 4, "Charizard ex"),
        ("t2", "p6", 7, "Charizard ex"),
        ("t1", "p7", 2, "Dragapult ex"),
        ("t1", "p8", 1, "Dragapult ex"),
        ("t2", "p9", 3, "Dragapult ex"),
        ("t2", "p10", 4, "Dragapult ex"),
        ("t2", "p11", 3, "Dragapult ex"),
        ("t1", "p12", 1, "Lugia VSTAR"),
        ("t2", "p13", 1, "Lugia VSTAR"),
    ]
    df = pd.DataFrame(rows, columns=["tournament_id", "player", "placing", "deck_name"])
    df["drop"] = 0  # todos foram ate o fim (sentinela: 0 = nao dropou)
    return df


def test_avg_placement_basic(standings_df):
    """Media de placing (absoluto + normalizado) por arquetipo."""
    result = avg_placement(standings_df)

    char = result[result["deck_name"] == "Charizard ex"].iloc[0]
    drag = result[result["deck_name"] == "Dragapult ex"].iloc[0]
    assert char["avg_placing"] == pytest.approx(4.5)
    assert char["n_decks"] == 6
    assert drag["avg_placing"] == pytest.approx(2.6)
    assert drag["n_decks"] == 5


def test_avg_placement_pct_normalizes_by_tournament_size(standings_df):
    """avg_placing_pct = placing / tamanho_torneio * 100.

    Fixture: t1 tem 6 jogadores, t2 tem 7. Dragapult ex placings:
    t1=[2,1] -> 33.33%, 16.67%; t2=[3,4,3] -> 42.86%, 57.14%, 42.86%.
    Media = (33.33+16.67+42.86+57.14+42.86)/5 = 38.57%.
    """
    result = avg_placement(standings_df)
    drag = result[result["deck_name"] == "Dragapult ex"].iloc[0]
    assert drag["avg_placing_pct"] == pytest.approx(38.5714, rel=1e-3)


def test_avg_placement_filters_min_decks(standings_df):
    """Arquetipos com menos de min_decks aparicoes sao filtrados."""
    result = avg_placement(standings_df, min_decks=5)
    assert "Lugia VSTAR" not in set(result["deck_name"])

    permissive = avg_placement(standings_df, min_decks=1)
    assert "Lugia VSTAR" in set(permissive["deck_name"])


def test_avg_placement_sorted_best_first(standings_df):
    """Resultado ordenado por avg_placing (menor = melhor) primeiro."""
    result = avg_placement(standings_df)
    assert result.iloc[0]["deck_name"] == "Dragapult ex"


def test_avg_placement_empty():
    """DataFrame vazio retorna DataFrame com as colunas certas."""
    empty = pd.DataFrame(columns=["tournament_id", "player", "placing", "deck_name"])
    result = avg_placement(empty)
    assert result.empty
    assert list(result.columns) == [
        "deck_name",
        "n_decks",
        "avg_placing",
        "avg_placing_pct",
    ]


def test_avg_placement_excludes_dropped_players():
    """Jogadores que dropparam (drop>0) saem da media; o denominador mantem
    o campo completo (placing>0 inclui o dropado)."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck A", 0),
        ("t1", "p3", 3, "Deck A", 0),
        ("t1", "p4", 4, "Deck A", 2),  # dropou na rodada 2
    ]
    df = pd.DataFrame(
        rows, columns=["tournament_id", "player", "placing", "deck_name", "drop"]
    )

    result = avg_placement(df, min_decks=1)
    deck = result[result["deck_name"] == "Deck A"].iloc[0]

    assert deck["n_decks"] == 3  # dropado fora da agregacao
    assert deck["avg_placing"] == pytest.approx(2.0)  # mean(1,2,3), sem o 4
    # Denominador = 4 (campo completo): pct = mean(25,50,75) = 50.
    # Se normalizasse so por finishers (3): mean(33.3,66.7,100) = 66.7.
    assert deck["avg_placing_pct"] == pytest.approx(50.0)


def test_winrate_top_3_default(standings_df):
    """Win = placing <= 3. Dragapult: 4/5 = 80%, Charizard: 2/6 = 33.3%."""
    result = winrate(standings_df)

    drag = result[result["deck_name"] == "Dragapult ex"].iloc[0]
    char = result[result["deck_name"] == "Charizard ex"].iloc[0]
    assert drag["wins"] == 4
    assert drag["winrate_pct"] == pytest.approx(80.0)
    assert char["wins"] == 2
    assert char["winrate_pct"] == pytest.approx(2 / 6 * 100)


def test_winrate_custom_top_n(standings_df):
    """top_n=8 muda o calculo: Charizard ex passa para 100% (todos <= 8)."""
    result = winrate(standings_df, top_n=8)
    char = result[result["deck_name"] == "Charizard ex"].iloc[0]
    assert char["wins"] == 6
    assert char["winrate_pct"] == pytest.approx(100.0)


def test_winrate_filters_min_decks(standings_df):
    """Arquetipos abaixo de min_decks sao filtrados."""
    result = winrate(standings_df, min_decks=5)
    assert "Lugia VSTAR" not in set(result["deck_name"])


def test_winrate_empty():
    """DataFrame vazio retorna DataFrame com as colunas certas."""
    empty = pd.DataFrame(columns=["tournament_id", "player", "placing", "deck_name"])
    result = winrate(empty)
    assert result.empty
    assert list(result.columns) == ["deck_name", "n_decks", "wins", "winrate_pct"]


def test_winrate_excludes_dropped_players():
    """Dropado com placing em top_n nao conta como vitoria nem como deck."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),  # win
        ("t1", "p2", 2, "Deck A", 3),  # dropou; placing 2 (top3) NAO conta
        ("t1", "p3", 5, "Deck A", 0),  # nao-win
    ]
    df = pd.DataFrame(
        rows, columns=["tournament_id", "player", "placing", "deck_name", "drop"]
    )

    result = winrate(df, min_decks=1)
    deck = result[result["deck_name"] == "Deck A"].iloc[0]

    assert deck["n_decks"] == 2  # so p1 e p3
    assert deck["wins"] == 1  # so p1
    assert deck["winrate_pct"] == pytest.approx(50.0)


def test_deck_performance_merges_avg_and_winrate(standings_df):
    """deck_performance = avg_placement + colunas de winrate, num merge so."""
    result = deck_performance(standings_df)

    expected = avg_placement(standings_df).merge(
        winrate(standings_df)[["deck_name", "wins", "winrate_pct"]],
        on="deck_name",
    )
    pd.testing.assert_frame_equal(result, expected)
    assert list(result.columns) == [
        "deck_name",
        "n_decks",
        "avg_placing",
        "avg_placing_pct",
        "wins",
        "winrate_pct",
    ]


def test_deck_performance_forwards_top_n_and_min_decks(standings_df):
    """top_n e min_decks chegam em winrate/avg_placement."""
    result = deck_performance(standings_df, top_n=8, min_decks=1)

    assert "Lugia VSTAR" in set(result["deck_name"])
    char = result[result["deck_name"] == "Charizard ex"].iloc[0]
    assert char["winrate_pct"] == pytest.approx(100.0)  # todos placings <= 8


def test_deck_performance_empty():
    """DataFrame vazio retorna DataFrame vazio com as colunas certas."""
    empty = pd.DataFrame(columns=["tournament_id", "player", "placing", "deck_name"])
    result = deck_performance(empty)

    assert result.empty
    assert list(result.columns) == [
        "deck_name",
        "n_decks",
        "avg_placing",
        "avg_placing_pct",
        "wins",
        "winrate_pct",
    ]


def test_plot_deck_performance_smoke(standings_df):
    """Smoke test: scatter recebe o frame pronto de deck_performance."""
    perf = deck_performance(standings_df, top_n=3, min_decks=2)

    ax = plot_deck_performance(perf, top_n=3)

    assert ax is not None
    # Eixo X invertido (esquerda = melhor).
    xlim = ax.get_xlim()
    assert xlim[0] > xlim[1]


def test_placement_distribution_median_basic(standings_df):
    """Mediana e quartis (Q1, Q3) absolutos por arquetipo.

    Charizard ex placings [1,3,5,7,4,7] -> sorted [1,3,4,5,7,7]:
      mediana=4.5, Q1=3.25, Q3=6.5 (interpolacao linear do pandas).
    Dragapult ex placings [2,1,3,4,3] -> sorted [1,2,3,3,4]:
      mediana=3.0, Q1=2.0, Q3=3.0.
    """
    result = placement_distribution(standings_df)

    char = result[result["deck_name"] == "Charizard ex"].iloc[0]
    drag = result[result["deck_name"] == "Dragapult ex"].iloc[0]

    assert char["median_placing"] == pytest.approx(4.5)
    assert char["q1_placing"] == pytest.approx(3.25)
    assert char["q3_placing"] == pytest.approx(6.5)
    assert char["n_decks"] == 6

    assert drag["median_placing"] == pytest.approx(3.0)
    assert drag["q1_placing"] == pytest.approx(2.0)
    assert drag["q3_placing"] == pytest.approx(3.0)
    assert drag["n_decks"] == 5


def test_placement_distribution_pct_present(standings_df):
    """Versoes _pct existem e refletem a normalizacao por tamanho de torneio."""
    result = placement_distribution(standings_df)
    drag = result[result["deck_name"] == "Dragapult ex"].iloc[0]

    expected_pct_cols = {"median_placing_pct", "q1_placing_pct", "q3_placing_pct"}
    assert expected_pct_cols.issubset(result.columns)

    # _pct e diferente do absoluto (torneio tem >1 jogador).
    assert drag["median_placing_pct"] != drag["median_placing"]
    # Q1 <= mediana <= Q3 (invariante de quartis).
    assert drag["q1_placing_pct"] <= drag["median_placing_pct"]
    assert drag["median_placing_pct"] <= drag["q3_placing_pct"]


def test_placement_distribution_filters_min_decks(standings_df):
    """Arquetipos abaixo de min_decks sao filtrados."""
    result = placement_distribution(standings_df, min_decks=5)
    assert "Lugia VSTAR" not in set(result["deck_name"])

    permissive = placement_distribution(standings_df, min_decks=1)
    assert "Lugia VSTAR" in set(permissive["deck_name"])


def test_placement_distribution_sorted_best_first(standings_df):
    """Ordenado por median_placing_pct ascendente (menor = melhor)."""
    result = placement_distribution(standings_df)
    assert result.iloc[0]["deck_name"] == "Dragapult ex"


def test_placement_distribution_empty():
    """DataFrame vazio retorna DataFrame com as colunas corretas em ordem."""
    empty = pd.DataFrame(columns=["tournament_id", "player", "placing", "deck_name"])
    result = placement_distribution(empty)
    assert result.empty
    assert list(result.columns) == [
        "deck_name",
        "n_decks",
        "median_placing",
        "q1_placing",
        "q3_placing",
        "median_placing_pct",
        "q1_placing_pct",
        "q3_placing_pct",
    ]


def test_placement_distribution_excludes_dropped_players():
    """Dropados saem da distribuicao (n_decks e quartis nao contam o drop)."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 3, "Deck A", 0),
        ("t1", "p3", 5, "Deck A", 0),
        ("t1", "p4", 9, "Deck A", 4),  # dropou; nao deve puxar a mediana
    ]
    df = pd.DataFrame(
        rows, columns=["tournament_id", "player", "placing", "deck_name", "drop"]
    )

    result = placement_distribution(df, min_decks=1)
    deck = result[result["deck_name"] == "Deck A"].iloc[0]

    assert deck["n_decks"] == 3  # dropado fora
    assert deck["median_placing"] == pytest.approx(3.0)  # mediana de [1,3,5]


@pytest.fixture
def cards_and_standings() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fixture combinada: cards_df e standings_df ligados por (torneio, jogador).

    Charizard ex em 2 torneios (t1 com 10 standings, t2 com 10):
      - t1/p1 placing=1 → joga Iono + CardX
      - t1/p2 placing=3 → joga so Iono
      - t2/p3 placing=1 → joga Iono + CardX
      - t2/p4 placing=5 → joga Iono + CardX
      - t2/p5 placing=7 → joga so Iono

    Iono aparece em 5/5 decks. CardX em 3/5.
    Outros arquetipos (Dragapult, Other) preenchem o torneio para tamanho=10.
    """
    cards_rows = [
        ("t1", "p1", 1, "Charizard ex", "Iono", 4, "Trainer"),
        ("t1", "p1", 1, "Charizard ex", "CardX", 2, "Pokemon"),
        ("t1", "p2", 3, "Charizard ex", "Iono", 4, "Trainer"),
        ("t2", "p3", 1, "Charizard ex", "Iono", 4, "Trainer"),
        ("t2", "p3", 1, "Charizard ex", "CardX", 3, "Pokemon"),
        ("t2", "p4", 5, "Charizard ex", "Iono", 4, "Trainer"),
        ("t2", "p4", 5, "Charizard ex", "CardX", 2, "Pokemon"),
        ("t2", "p5", 7, "Charizard ex", "Iono", 4, "Trainer"),
    ]
    cards = pd.DataFrame(
        cards_rows,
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

    standings_rows = [
        ("t1", "p1", 1, "Charizard ex"),
        ("t1", "p6", 2, "Dragapult ex"),
        ("t1", "p2", 3, "Charizard ex"),
        ("t1", "f1", 4, "Other"),
        ("t1", "f2", 5, "Other"),
        ("t1", "f3", 6, "Other"),
        ("t1", "f4", 7, "Other"),
        ("t1", "f5", 8, "Other"),
        ("t1", "f6", 9, "Other"),
        ("t1", "f7", 10, "Other"),
        ("t2", "p3", 1, "Charizard ex"),
        ("t2", "g1", 2, "Other"),
        ("t2", "g2", 3, "Other"),
        ("t2", "g3", 4, "Other"),
        ("t2", "p4", 5, "Charizard ex"),
        ("t2", "g4", 6, "Other"),
        ("t2", "p5", 7, "Charizard ex"),
        ("t2", "g5", 8, "Other"),
        ("t2", "g6", 9, "Other"),
        ("t2", "g7", 10, "Other"),
    ]
    standings = pd.DataFrame(
        standings_rows,
        columns=["tournament_id", "player", "placing", "deck_name"],
    )
    standings["drop"] = 0  # ninguem dropou (sentinela: 0 = foi ate o fim)
    return cards, standings


def test_card_performance_by_archetype_basic(cards_and_standings):
    """avg_placing e winrate refletem placings dos decks que jogam a carta."""
    cards, standings = cards_and_standings
    result = card_performance_by_archetype(cards, standings, "Charizard ex")

    iono = result[result["card_name"] == "Iono"].iloc[0]
    # Iono em 5 decks, placings [1, 3, 1, 5, 7] -> media 3.4, top3=3 (60%)
    assert iono["n_decks_with_card"] == 5
    assert iono["avg_placing"] == pytest.approx(3.4)
    assert iono["winrate_pct"] == pytest.approx(60.0)

    cardx = result[result["card_name"] == "CardX"].iloc[0]
    # CardX em 3 decks, placings [1, 1, 5] -> media 7/3, top3=2 (66.67%)
    assert cardx["n_decks_with_card"] == 3
    assert cardx["avg_placing"] == pytest.approx(7 / 3)
    assert cardx["winrate_pct"] == pytest.approx(2 / 3 * 100)


def test_card_performance_by_archetype_normalizes_by_tournament_size(
    cards_and_standings,
):
    """avg_placing_pct = media de (placing / tamanho_torneio * 100)."""
    cards, standings = cards_and_standings
    result = card_performance_by_archetype(cards, standings, "Charizard ex")

    # t1 e t2 ambos com 10 standings.
    # Iono placings_pct = [10, 30, 10, 50, 70] -> media 34.0.
    iono = result[result["card_name"] == "Iono"].iloc[0]
    assert iono["avg_placing_pct"] == pytest.approx(34.0)


def test_card_performance_by_archetype_uses_full_tournament_size(
    cards_and_standings,
):
    """Tamanho do torneio vem do standings_df inteiro (todos arquetipos),
    nao so do arquetipo filtrado. Se usasse so Charizard ex (2 em t1, 3 em t2)
    o avg_placing_pct seria muito maior."""
    cards, standings = cards_and_standings
    result = card_performance_by_archetype(cards, standings, "Charizard ex")
    iono = result[result["card_name"] == "Iono"].iloc[0]

    # Com tamanho cheio (10): 34.0. Com so Charizard (2/3): muito maior (>100).
    assert iono["avg_placing_pct"] < 50


def test_card_performance_by_archetype_excludes_invalid_placings():
    """Decks com placing=0 (invalido / _safe_int sentinela) sao ignorados."""
    cards = pd.DataFrame(
        [
            ("t1", "p1", 1, "Charizard ex", "Iono", 4, "Trainer"),
            ("t1", "p2", 0, "Charizard ex", "Iono", 4, "Trainer"),
        ],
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
    standings = pd.DataFrame(
        [
            ("t1", "p1", 1, "Charizard ex"),
            ("t1", "p2", 0, "Charizard ex"),
        ],
        columns=["tournament_id", "player", "placing", "deck_name"],
    )
    standings["drop"] = 0
    result = card_performance_by_archetype(cards, standings, "Charizard ex")

    iono = result[result["card_name"] == "Iono"].iloc[0]
    # Apenas p1 (placing=1) deve contar.
    assert iono["n_decks_with_card"] == 1
    assert iono["avg_placing"] == pytest.approx(1.0)


def test_card_performance_by_archetype_excludes_dropped_players():
    """Deck cujo piloto dropou (drop>0) nao entra na performance por-carta."""
    cards = pd.DataFrame(
        [
            ("t1", "p1", 1, "Charizard ex", "Iono", 4, "Trainer"),
            ("t1", "p2", 8, "Charizard ex", "Iono", 4, "Trainer"),  # dropado
        ],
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
    standings = pd.DataFrame(
        [
            ("t1", "p1", 1, "Charizard ex", 0),
            ("t1", "p2", 8, "Charizard ex", 2),  # dropou na rodada 2
        ],
        columns=["tournament_id", "player", "placing", "deck_name", "drop"],
    )

    result = card_performance_by_archetype(cards, standings, "Charizard ex")
    iono = result[result["card_name"] == "Iono"].iloc[0]

    assert iono["n_decks_with_card"] == 1  # so p1 (p2 dropou)
    assert iono["avg_placing"] == pytest.approx(1.0)


def test_card_performance_by_archetype_custom_win_top_n(cards_and_standings):
    """win_top_n=1: so 1o lugar conta como vitoria.

    Iono placings [1, 3, 1, 5, 7] -> 2 vitorias (placing=1) = 40%.
    """
    cards, standings = cards_and_standings
    result = card_performance_by_archetype(
        cards, standings, "Charizard ex", win_top_n=1
    )
    iono = result[result["card_name"] == "Iono"].iloc[0]
    assert iono["winrate_pct"] == pytest.approx(40.0)


def test_card_performance_by_archetype_unknown_deck_returns_empty(
    cards_and_standings,
):
    """Arquetipo inexistente retorna DataFrame vazio com colunas corretas."""
    cards, standings = cards_and_standings
    result = card_performance_by_archetype(cards, standings, "Nonexistent")

    assert result.empty
    assert list(result.columns) == [
        "card_name",
        "n_decks_with_card",
        "avg_placing",
        "avg_placing_pct",
        "winrate_pct",
    ]


def test_card_performance_by_archetype_empty_inputs():
    """cards_df e/ou standings_df vazios → DataFrame vazio."""
    empty_cards = pd.DataFrame(
        columns=[
            "tournament_id",
            "player",
            "placing",
            "deck_name",
            "card_name",
            "count",
            "category",
        ]
    )
    empty_standings = pd.DataFrame(
        columns=["tournament_id", "player", "placing", "deck_name"]
    )

    result = card_performance_by_archetype(empty_cards, empty_standings, "Charizard ex")
    assert result.empty
    assert list(result.columns) == [
        "card_name",
        "n_decks_with_card",
        "avg_placing",
        "avg_placing_pct",
        "winrate_pct",
    ]


def test_plot_placement_distribution_smoke(standings_df):
    """Smoke test: boxplot executa sem erro em ambos os modos."""
    ax_norm = plot_placement_distribution(standings_df, min_decks=2, normalized=True)
    ax_abs = plot_placement_distribution(standings_df, min_decks=2, normalized=False)

    assert ax_norm is not None
    assert ax_abs is not None
    # Eixo X invertido (esquerda = melhor) em ambos os modos.
    xlim_norm = ax_norm.get_xlim()
    assert xlim_norm[0] > xlim_norm[1]


CO_OCCUR_COLS = [
    "card_name",
    "category",
    "decks_with_both",
    "co_occurrence_pct",
    "avg_copies",
]


def test_co_occurring_cards_basic(cards_df):
    """Co-ocorrencia com Iono nos decks Charizard ex (p1 e p2 jogam ambos).

    Charizard ex aparece nos 2 decks-ancora (copias 2 e 3 -> avg 2.5, 100%).
    Fire Energy so em p1 (1 deck, 50%); Boss's Orders so em p2 (1 deck, 50%).
    """
    result = co_occurring_cards(cards_df, "Charizard ex", "Iono")

    assert set(CO_OCCUR_COLS).issubset(result.columns)
    char = result[result["card_name"] == "Charizard ex"].iloc[0]
    assert char["decks_with_both"] == 2
    assert char["co_occurrence_pct"] == pytest.approx(100.0)
    assert char["avg_copies"] == pytest.approx(2.5)

    fire = result[result["card_name"] == "Fire Energy"].iloc[0]
    assert fire["decks_with_both"] == 1
    assert fire["co_occurrence_pct"] == pytest.approx(50.0)


def test_co_occurring_cards_excludes_anchor(cards_df):
    """A propria carta-ancora nao aparece no resultado."""
    result = co_occurring_cards(cards_df, "Charizard ex", "Iono")
    assert "Iono" not in set(result["card_name"])


def test_co_occurring_cards_isolates_archetype(cards_df):
    """So conta decks do arquetipo selecionado (nao vaza de Dragapult ex)."""
    result = co_occurring_cards(cards_df, "Charizard ex", "Iono")
    names = set(result["card_name"])
    assert "Dragapult ex" not in names
    assert "Psychic Energy" not in names


def test_co_occurring_cards_sorted_by_co_occurrence_desc(cards_df):
    """Ordenado por co_occurrence_pct desc (carta em todos os decks no topo)."""
    result = co_occurring_cards(cards_df, "Charizard ex", "Iono")
    assert result.iloc[0]["card_name"] == "Charizard ex"


def test_co_occurring_cards_card_absent_returns_empty(cards_df):
    """Carta ausente no arquetipo -> vazio com colunas corretas."""
    result = co_occurring_cards(cards_df, "Charizard ex", "Psychic Energy")
    assert result.empty
    assert list(result.columns) == CO_OCCUR_COLS


def test_co_occurring_cards_unknown_deck_returns_empty(cards_df):
    """Arquetipo inexistente -> vazio com colunas corretas."""
    result = co_occurring_cards(cards_df, "Nonexistent Deck", "Iono")
    assert result.empty
    assert list(result.columns) == CO_OCCUR_COLS


def test_co_occurring_cards_empty_df():
    """cards_df vazio -> vazio com colunas na ordem certa."""
    empty = pd.DataFrame(
        columns=[
            "tournament_id",
            "player",
            "placing",
            "deck_name",
            "card_name",
            "count",
            "category",
        ]
    )
    result = co_occurring_cards(empty, "Charizard ex", "Iono")
    assert result.empty
    assert list(result.columns) == CO_OCCUR_COLS


def test_co_occurring_cards_respects_top_n(cards_df):
    """top_n limita o numero de linhas retornadas."""
    result = co_occurring_cards(cards_df, "Charizard ex", "Iono", top_n=1)
    assert len(result) == 1


def test_co_occurring_cards_same_player_in_multiple_tournaments():
    """Mesmo jogador em 2 torneios = 2 decks-ancora, nao 1 (invariante deck-uid).

    Sem o deck-uid, colapsar por player contaria 1 deck e inflaria avg_copies.
    """
    rows = [
        ("t1", "fcaio", 1, "Charizard ex", "Iono", 4, "Trainer"),
        ("t1", "fcaio", 1, "Charizard ex", "Pidgeot ex", 2, "Pokemon"),
        ("t2", "fcaio", 1, "Charizard ex", "Iono", 4, "Trainer"),
        ("t2", "fcaio", 1, "Charizard ex", "Pidgeot ex", 2, "Pokemon"),
    ]
    df = pd.DataFrame(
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

    result = co_occurring_cards(df, "Charizard ex", "Iono")
    pidgeot = result[result["card_name"] == "Pidgeot ex"].iloc[0]
    assert pidgeot["decks_with_both"] == 2  # nao 1
    assert pidgeot["co_occurrence_pct"] == pytest.approx(100.0)
    assert pidgeot["avg_copies"] == pytest.approx(2.0)  # nao 4.0


def test_plot_co_occurring_cards_smoke(cards_df):
    """Smoke test: barh executa sem erro sobre um resultado real."""
    result = co_occurring_cards(cards_df, "Charizard ex", "Iono")
    ax = plot_co_occurring_cards(result, n=10)
    assert ax is not None


MATCHES_COLS = ["deck_a", "deck_b", "wins", "losses", "games", "winrate_pct"]


@pytest.fixture
def matches_df() -> pd.DataFrame:
    """Partidas com resultados conhecidos: A>B 2x, B>A 1x, A=C 1-1, mirror A."""
    rows = [
        # A vs B: A vence 2, B vence 1
        ("t1", 1, "a1", "b1", "A", "B", "a1"),
        ("t1", 2, "a2", "b2", "A", "B", "a2"),
        ("t1", 3, "a3", "b3", "A", "B", "b3"),
        # A vs C: 1-1
        ("t1", 4, "a1", "c1", "A", "C", "c1"),
        ("t1", 5, "a2", "c2", "A", "C", "a2"),
        # mirror A vs A
        ("t1", 6, "a1", "a2", "A", "A", "a1"),
        # bye (player2 vazio) -> descartado
        ("t1", 7, "a1", "", "A", "Unknown", "a1"),
        # arquetipo nao identificado -> descartado
        ("t1", 8, "x1", "b1", "Unknown", "B", "x1"),
        # empate (winner '0') -> nao conta vitoria/derrota
        ("t1", 9, "a1", "b1", "A", "B", "0"),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "tournament_id",
            "round",
            "player1",
            "player2",
            "deck1",
            "deck2",
            "winner",
        ],
    )


def test_matchup_table_winrate(matches_df):
    """winrate = wins / (wins+losses) * 100 nas partidas decididas."""
    result = matchup_table(matches_df)
    ab = result[(result["deck_a"] == "A") & (result["deck_b"] == "B")].iloc[0]

    assert ab["wins"] == 2
    assert ab["losses"] == 1
    assert ab["games"] == 3  # empate nao entra
    assert ab["winrate_pct"] == pytest.approx(200 / 3)


def test_matchup_table_is_antisymmetric(matches_df):
    """winrate(A vs B) + winrate(B vs A) == 100."""
    result = matchup_table(matches_df)
    ab = result[(result["deck_a"] == "A") & (result["deck_b"] == "B")].iloc[0]
    ba = result[(result["deck_a"] == "B") & (result["deck_b"] == "A")].iloc[0]

    assert ab["winrate_pct"] + ba["winrate_pct"] == pytest.approx(100.0)


def test_matchup_table_drops_byes_and_unknown(matches_df):
    """Byes e partidas com arquetipo 'Unknown' nao aparecem."""
    result = matchup_table(matches_df)
    decks = set(result["deck_a"]) | set(result["deck_b"])
    assert "Unknown" not in decks
    assert "" not in decks


def test_matchup_table_min_games_filter(matches_df):
    """min_games descarta pares com poucas partidas."""
    result = matchup_table(matches_df, min_games=3)
    pairs = set(zip(result["deck_a"], result["deck_b"]))

    assert ("A", "B") in pairs  # 3 partidas
    assert ("A", "C") not in pairs  # so 2 partidas


def test_matchup_table_empty_returns_columns():
    """matches_df vazio -> DataFrame vazio com as colunas certas."""
    empty = pd.DataFrame(
        columns=[
            "tournament_id",
            "round",
            "player1",
            "player2",
            "deck1",
            "deck2",
            "winner",
        ]
    )
    result = matchup_table(empty)
    assert result.empty
    assert list(result.columns) == MATCHES_COLS


def test_matchup_table_all_ties_returns_empty():
    """So empates/byes (nenhuma partida decidida) -> tabela vazia."""
    rows = [
        ("t1", 1, "a1", "b1", "A", "B", "0"),  # empate
        ("t1", 2, "a2", "", "A", "Unknown", "a2"),  # bye
    ]
    df = pd.DataFrame(
        rows,
        columns=[
            "tournament_id",
            "round",
            "player1",
            "player2",
            "deck1",
            "deck2",
            "winner",
        ],
    )
    result = matchup_table(df)
    assert result.empty
    assert list(result.columns) == MATCHES_COLS


def test_matchup_matrix_empty_matches_returns_empty():
    """matches_df vazio (ex: pairings ainda nao coletados) -> matriz vazia."""
    empty = pd.DataFrame(
        columns=[
            "tournament_id",
            "round",
            "player1",
            "player2",
            "deck1",
            "deck2",
            "winner",
        ]
    )
    matrix = matchup_matrix(empty)
    assert matrix.empty


def test_matchup_matrix_is_square(matches_df):
    """Matriz quadrada: index == columns (mesma ordem de decks)."""
    matrix = matchup_matrix(matches_df, top_n=3, min_games=1)
    assert list(matrix.index) == list(matrix.columns)


def test_matchup_matrix_mirror_diagonal_is_fifty(matches_df):
    """Mirror (A vs A) sai 50% na diagonal."""
    matrix = matchup_matrix(matches_df, top_n=3, min_games=1)
    assert matrix.loc["A", "A"] == pytest.approx(50.0)


def test_matchup_matrix_cell_value(matches_df):
    """Celula [A][B] = winrate de A contra B."""
    matrix = matchup_matrix(matches_df, top_n=3, min_games=1)
    assert matrix.loc["A", "B"] == pytest.approx(200 / 3)


def test_plot_matchup_heatmap_smoke(matches_df):
    """Smoke test: heatmap recebe a matriz pronta de matchup_matrix."""
    matrix = matchup_matrix(matches_df, top_n=3, min_games=1)

    ax = plot_matchup_heatmap(matrix)

    assert ax is not None


PHASE_COLS = [
    "deck_name",
    "games",
    "games_r1_3",
    "winrate_r1_3_pct",
    "games_r4_6",
    "winrate_r4_6_pct",
    "games_r7_plus",
    "winrate_r7_plus_pct",
    "delta_pct",
]


@pytest.fixture
def phase_matches_df() -> pd.DataFrame:
    """Partidas A vs B nas 3 fases + C vs D so na fase inicial + ruido.

    A vs B: R1-3 -> A 2W1L (66.7%); R4-6 -> A 2W0L (100%); R7+ -> A 1W1L (50%).
    C vs D: 1 partida no round 1 (C vence). Mirror A, bye, Unknown e empate
    sao ruido que deve ser descartado.
    """
    rows = [
        ("t1", 1, "a1", "b1", "A", "B", "a1", False),
        ("t1", 2, "a1", "b1", "A", "B", "b1", False),
        ("t1", 3, "a1", "b1", "A", "B", "a1", False),
        ("t1", 4, "a1", "b1", "A", "B", "a1", False),
        ("t1", 5, "a1", "b1", "A", "B", "a1", False),
        ("t1", 7, "a1", "b1", "A", "B", "b1", False),
        ("t1", 8, "a1", "b1", "A", "B", "a1", False),
        ("t1", 1, "c1", "d1", "C", "D", "c1", False),
        # ruido: mirror, bye, arquetipo desconhecido, empate
        ("t1", 1, "a1", "a2", "A", "A", "a1", False),
        ("t1", 2, "a1", "", "A", "Unknown", "a1", False),
        ("t1", 3, "x1", "b1", "Unknown", "B", "x1", False),
        ("t1", 4, "a1", "b1", "A", "B", "0", False),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "tournament_id",
            "round",
            "player1",
            "player2",
            "deck1",
            "deck2",
            "winner",
            "is_bracket",
        ],
    )


def test_winrate_by_phase_bins_rounds(phase_matches_df):
    """Rounds caem nos bins R1-3 / R4-6 / R7+ com winrate por fase."""
    result = winrate_by_phase(phase_matches_df, min_games=1)
    a = result[result["deck_name"] == "A"].iloc[0]

    assert a["games"] == 7
    assert a["games_r1_3"] == 3
    assert a["winrate_r1_3_pct"] == pytest.approx(200 / 3)
    assert a["games_r4_6"] == 2
    assert a["winrate_r4_6_pct"] == pytest.approx(100.0)
    assert a["games_r7_plus"] == 2
    assert a["winrate_r7_plus_pct"] == pytest.approx(50.0)


def test_winrate_by_phase_delta(phase_matches_df):
    """delta_pct = winrate R7+ menos winrate R1-3; ordena decrescente."""
    result = winrate_by_phase(phase_matches_df, min_games=1)
    a = result[result["deck_name"] == "A"].iloc[0]
    b = result[result["deck_name"] == "B"].iloc[0]

    assert a["delta_pct"] == pytest.approx(50.0 - 200 / 3)
    assert b["delta_pct"] == pytest.approx(50.0 - 100 / 3)
    assert result.iloc[0]["deck_name"] == "B"  # maior delta primeiro


def test_winrate_by_phase_excludes_mirrors_and_unknown(phase_matches_df):
    """Espelhos, byes, Unknown e empates ficam de fora da contagem."""
    result = winrate_by_phase(phase_matches_df, min_games=1)
    a = result[result["deck_name"] == "A"].iloc[0]

    assert a["games"] == 7  # sem o mirror, o bye e o empate
    assert "Unknown" not in set(result["deck_name"])


def test_winrate_by_phase_missing_phase_is_nan(phase_matches_df):
    """Fase sem partidas -> games 0 e winrate/delta NaN (fica por ultimo)."""
    result = winrate_by_phase(phase_matches_df, min_games=1)
    c = result[result["deck_name"] == "C"].iloc[0]

    assert c["games_r1_3"] == 1
    assert c["winrate_r1_3_pct"] == pytest.approx(100.0)
    assert c["games_r4_6"] == 0
    assert pd.isna(c["winrate_r4_6_pct"])
    assert pd.isna(c["delta_pct"])
    assert result.iloc[-1]["deck_name"] in {"C", "D"}  # NaN por ultimo


def test_winrate_by_phase_excludes_bracket_matches():
    """Partida de chave fica fora: o `round` dela nao e uma rodada do suico.

    A API reporta a chave inteira como uma unica rodada, entao uma final cairia
    em r1_3 e contaminaria justo o bucket que representa o inicio do suico.
    """
    rows = [
        ("t1", 1, "a1", "b1", "A", "B", "a1", False),
        ("t1", 2, "a1", "b1", "A", "B", "a1", False),
        # a final: mesmo round 1, mas vem da chave — B venceu
        ("t1", 1, "a1", "b1", "A", "B", "b1", True),
    ]
    matches = pd.DataFrame(
        rows,
        columns=[
            "tournament_id",
            "round",
            "player1",
            "player2",
            "deck1",
            "deck2",
            "winner",
            "is_bracket",
        ],
    )

    result = winrate_by_phase(matches, min_games=1)
    a = result[result["deck_name"] == "A"].iloc[0]

    # Sem o filtro seriam 3 partidas em r1_3 e winrate 66.7%.
    assert a["games"] == 2
    assert a["games_r1_3"] == 2
    assert a["winrate_r1_3_pct"] == pytest.approx(100.0)


def test_winrate_by_phase_min_games(phase_matches_df):
    """min_games corta decks com poucas partidas decididas no total."""
    result = winrate_by_phase(phase_matches_df, min_games=5)
    decks = set(result["deck_name"])

    assert decks == {"A", "B"}  # C e D tem 1 partida cada


def test_plot_winrate_by_phase_smoke(phase_matches_df):
    """Smoke test: plot recebe o frame pronto de winrate_by_phase."""
    phase_df = winrate_by_phase(phase_matches_df, min_games=1)

    ax = plot_winrate_by_phase(phase_df, n=4)

    assert ax is not None


def test_winrate_by_phase_empty():
    """matches_df vazio -> DataFrame vazio com as colunas certas."""
    empty = pd.DataFrame(
        columns=[
            "tournament_id",
            "round",
            "player1",
            "player2",
            "deck1",
            "deck2",
            "winner",
        ]
    )
    result = winrate_by_phase(empty)

    assert result.empty
    assert list(result.columns) == PHASE_COLS


MIRROR_COLS = ["deck_name", "games", "mirrors", "mirror_pct"]


def test_mirror_rate_counts_mirror_once(matches_df):
    """Espelho conta como 1 partida do deck, nao 2."""
    result = mirror_rate(matches_df, min_games=1)
    a = result[result["deck_name"] == "A"].iloc[0]

    # A: 3x A-B decididas + 2x A-C + 1 mirror + 1 empate A-B = 7 partidas
    assert a["games"] == 7
    assert a["mirrors"] == 1


def test_mirror_rate_pct(matches_df):
    """mirror_pct = espelhos / partidas do deck; ordena decrescente."""
    result = mirror_rate(matches_df, min_games=1)
    a = result[result["deck_name"] == "A"].iloc[0]
    b = result[result["deck_name"] == "B"].iloc[0]

    assert a["mirror_pct"] == pytest.approx(100 / 7)
    assert b["mirror_pct"] == pytest.approx(0.0)
    assert result.iloc[0]["deck_name"] == "A"  # maior pct primeiro


def test_mirror_rate_excludes_unknown(matches_df):
    """Partidas com bye ou arquetipo nao identificado ficam de fora."""
    result = mirror_rate(matches_df, min_games=1)
    b = result[result["deck_name"] == "B"].iloc[0]

    assert "Unknown" not in set(result["deck_name"])
    assert b["games"] == 4  # sem a partida Unknown vs B


def test_mirror_rate_includes_undecided(matches_df):
    """Empate conta como partida — espelho e pareamento, nao resultado."""
    result = mirror_rate(matches_df, min_games=1)
    b = result[result["deck_name"] == "B"].iloc[0]

    assert b["games"] == 4  # 3 decididas + 1 empate


def test_mirror_rate_min_games(matches_df):
    """min_games corta decks com poucas partidas."""
    result = mirror_rate(matches_df, min_games=3)

    assert set(result["deck_name"]) == {"A", "B"}  # C tem so 2


def test_mirror_rate_empty():
    """matches_df vazio -> DataFrame vazio com as colunas certas."""
    empty = pd.DataFrame(
        columns=[
            "tournament_id",
            "round",
            "player1",
            "player2",
            "deck1",
            "deck2",
            "winner",
        ]
    )
    result = mirror_rate(empty)

    assert result.empty
    assert list(result.columns) == MIRROR_COLS


DROP_COLS = ["deck_name", "n_decks", "n_drops", "drop_pct", "avg_drop_round"]
DROP_INPUT_COLS = ["tournament_id", "player", "placing", "deck_name", "drop"]


def test_drop_rate_basic():
    """drop_pct = dropados / pilotos; avg_drop_round so entre os dropados."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 10, "Deck A", 2),
        ("t1", "p3", 12, "Deck A", 4),
        ("t1", "p4", 5, "Deck A", 0),
        ("t1", "p5", 2, "Deck B", 0),
    ]
    df = pd.DataFrame(rows, columns=DROP_INPUT_COLS)

    result = drop_rate(df, min_decks=1)
    a = result[result["deck_name"] == "Deck A"].iloc[0]

    assert a["n_decks"] == 4
    assert a["n_drops"] == 2
    assert a["drop_pct"] == pytest.approx(50.0)
    assert a["avg_drop_round"] == pytest.approx(3.0)
    assert result.iloc[0]["deck_name"] == "Deck A"  # maior drop_pct primeiro


def test_drop_rate_no_drops_yields_nan_round():
    """Deck sem drops: drop_pct 0 e avg_drop_round NaN."""
    rows = [("t1", "p1", 1, "Deck B", 0), ("t1", "p2", 2, "Deck B", 0)]
    df = pd.DataFrame(rows, columns=DROP_INPUT_COLS)

    result = drop_rate(df, min_decks=1)
    b = result.iloc[0]

    assert b["drop_pct"] == pytest.approx(0.0)
    assert pd.isna(b["avg_drop_round"])


def test_drop_rate_ignores_invalid_placing():
    """placing=0 (sentinela de dado invalido) fica fora da contagem."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 0, "Deck A", 3),  # invalido
    ]
    df = pd.DataFrame(rows, columns=DROP_INPUT_COLS)

    result = drop_rate(df, min_decks=1)
    a = result.iloc[0]

    assert a["n_decks"] == 1
    assert a["n_drops"] == 0


def test_drop_rate_filters_min_decks():
    """min_decks corta arquetipos com amostra pequena."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck A", 0),
        ("t1", "p3", 3, "Deck B", 0),
    ]
    df = pd.DataFrame(rows, columns=DROP_INPUT_COLS)

    result = drop_rate(df, min_decks=2)

    assert set(result["deck_name"]) == {"Deck A"}


def test_drop_rate_empty():
    """standings_df vazio -> DataFrame vazio com as colunas certas."""
    empty = pd.DataFrame(columns=DROP_INPUT_COLS)

    result = drop_rate(empty)

    assert result.empty
    assert list(result.columns) == DROP_COLS


TIE_COLS = ["deck_name", "n_decks", "wins", "losses", "ties", "games", "tie_pct"]
TIE_INPUT_COLS = [
    "tournament_id",
    "player",
    "placing",
    "deck_name",
    "drop",
    "wins",
    "losses",
    "ties",
]


def test_tie_rate_basic():
    """tie_pct = empates / jogos somados no arquetipo."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0, 2, 1, 1),
        ("t1", "p2", 3, "Deck A", 0, 1, 2, 1),
        ("t1", "p3", 2, "Deck B", 0, 3, 1, 0),
    ]
    df = pd.DataFrame(rows, columns=TIE_INPUT_COLS)

    result = tie_rate(df, min_decks=1)
    a = result[result["deck_name"] == "Deck A"].iloc[0]

    assert a["n_decks"] == 2
    assert a["wins"] == 3
    assert a["losses"] == 3
    assert a["ties"] == 2
    assert a["games"] == 8
    assert a["tie_pct"] == pytest.approx(25.0)
    assert result.iloc[0]["deck_name"] == "Deck A"  # maior tie_pct primeiro


def test_tie_rate_excludes_dropped_players():
    """Quem droppou fica fora — record parcial distorceria a taxa."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0, 2, 1, 0),
        ("t1", "p2", 9, "Deck A", 3, 0, 0, 3),  # dropou
    ]
    df = pd.DataFrame(rows, columns=TIE_INPUT_COLS)

    result = tie_rate(df, min_decks=1)
    a = result.iloc[0]

    assert a["n_decks"] == 1
    assert a["ties"] == 0


def test_tie_rate_ignores_invalid_placing():
    """placing=0 fica fora da agregacao."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0, 2, 1, 0),
        ("t1", "p2", 0, "Deck A", 0, 0, 0, 5),  # invalido
    ]
    df = pd.DataFrame(rows, columns=TIE_INPUT_COLS)

    result = tie_rate(df, min_decks=1)

    assert result.iloc[0]["ties"] == 0


def test_tie_rate_filters_min_decks():
    """min_decks corta arquetipos com amostra pequena."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0, 2, 1, 0),
        ("t1", "p2", 2, "Deck A", 0, 1, 1, 1),
        ("t1", "p3", 3, "Deck B", 0, 1, 2, 0),
    ]
    df = pd.DataFrame(rows, columns=TIE_INPUT_COLS)

    result = tie_rate(df, min_decks=2)

    assert set(result["deck_name"]) == {"Deck A"}


def test_tie_rate_empty():
    """standings_df vazio -> DataFrame vazio com as colunas certas."""
    empty = pd.DataFrame(columns=TIE_INPUT_COLS)

    result = tie_rate(empty)

    assert result.empty
    assert list(result.columns) == TIE_COLS


EXPERIENCE_COLS = ["experience_band", "n_players", "n_decks", "avg_placing_pct"]
EXP_INPUT_COLS = ["tournament_id", "player", "placing", "deck_name", "drop"]


def test_performance_by_experience_bands():
    """Pilotos com 1/2/3/5 torneios caem nas faixas 1 / 2 / 3-4 / 5+."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck A", 0),
        ("t1", "p3", 3, "Deck A", 0),
        ("t1", "p5", 4, "Deck A", 0),
        ("t2", "p2", 1, "Deck A", 0),
        ("t2", "p3", 2, "Deck A", 0),
        ("t2", "p5", 3, "Deck A", 0),
        ("t3", "p3", 1, "Deck A", 0),
        ("t3", "p5", 2, "Deck A", 0),
        ("t4", "p5", 1, "Deck A", 0),
        ("t5", "p5", 1, "Deck A", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = performance_by_experience(df)

    assert list(result["experience_band"]) == ["1", "2", "3-4", "5+"]
    by_band = result.set_index("experience_band")
    assert by_band.loc["1", "n_players"] == 1  # p1
    assert by_band.loc["1", "n_decks"] == 1
    assert by_band.loc["2", "n_decks"] == 2  # p2 em t1 e t2
    assert by_band.loc["3-4", "n_decks"] == 3  # p3
    assert by_band.loc["5+", "n_decks"] == 5  # p5


def test_performance_by_experience_avg_placing_pct():
    """avg_placing_pct normaliza pelo tamanho de cada torneio."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck A", 0),
        ("t2", "p2", 1, "Deck A", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = performance_by_experience(df)
    by_band = result.set_index("experience_band")

    # p1 (faixa 1): 1/2 = 50%. p2 (faixa 2): t1 2/2=100%, t2 1/1=100%.
    assert by_band.loc["1", "avg_placing_pct"] == pytest.approx(50.0)
    assert by_band.loc["2", "avg_placing_pct"] == pytest.approx(100.0)


def test_performance_by_experience_full_field_denominator():
    """Denominador do placing_pct usa o campo completo, antes dos drops."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck A", 2),  # dropou, mas conta no tamanho
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = performance_by_experience(df)
    band1 = result.set_index("experience_band").loc["1"]

    assert band1["n_decks"] == 1  # so p1 na media
    assert band1["avg_placing_pct"] == pytest.approx(50.0)  # 1/2, nao 1/1


def test_performance_by_experience_drop_counts_as_attendance():
    """Torneio dropado conta na experiencia do piloto, nao na media."""
    rows = [
        ("t1", "px", 5, "Deck A", 3),  # dropou
        ("t2", "px", 1, "Deck A", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = performance_by_experience(df)
    by_band = result.set_index("experience_band")

    assert by_band.loc["2", "n_decks"] == 1  # so o resultado de t2
    assert by_band.loc["1", "n_decks"] == 0  # px NAO e faixa 1


def test_performance_by_experience_empty():
    """standings_df vazio -> DataFrame vazio com as colunas certas."""
    empty = pd.DataFrame(columns=EXP_INPUT_COLS)

    result = performance_by_experience(empty)

    assert result.empty
    assert list(result.columns) == EXPERIENCE_COLS


GRINDER_COLS = [
    "deck_name",
    "n_decks",
    "n_grinders",
    "grinder_share_pct",
    "grinder_avg_placing_pct",
    "oneoff_avg_placing_pct",
    "delta_pct",
]


def test_grinder_performance_by_deck_basic():
    """Share de grinders e medias separadas grinder vs one-off."""
    rows = [
        ("t1", "pg", 1, "Deck A", 0),
        ("t1", "po", 3, "Deck A", 0),
        ("t1", "px", 2, "Deck B", 0),
        ("t1", "py", 4, "Deck B", 0),
        ("t2", "pg", 1, "Deck A", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = grinder_performance_by_deck(df, grinder_min=2, min_decks=1)
    a = result[result["deck_name"] == "Deck A"].iloc[0]

    # pg (2 torneios) e grinder; po/px/py sao one-off
    assert a["n_decks"] == 3
    assert a["n_grinders"] == 2  # 2 resultados pilotados por pg
    assert a["grinder_share_pct"] == pytest.approx(200 / 3)
    # pg: t1 1/4=25%, t2 1/1=100% -> 62.5; po: 3/4 -> 75%
    assert a["grinder_avg_placing_pct"] == pytest.approx(62.5)
    assert a["oneoff_avg_placing_pct"] == pytest.approx(75.0)
    assert a["delta_pct"] == pytest.approx(-12.5)


def test_grinder_performance_by_deck_share_includes_droppers():
    """Share conta quem droppou; as medias de performance nao."""
    rows = [
        ("t1", "pg", 1, "Deck A", 0),
        ("t1", "pd", 3, "Deck A", 2),  # one-off que dropou
        ("t1", "pz", 2, "Deck B", 0),
        ("t2", "pg", 1, "Deck A", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = grinder_performance_by_deck(df, grinder_min=2, min_decks=1)
    a = result[result["deck_name"] == "Deck A"].iloc[0]

    assert a["n_decks"] == 3  # pd conta na composicao
    assert pd.isna(a["oneoff_avg_placing_pct"])  # mas nao na media
    assert pd.isna(a["delta_pct"])


def test_grinder_performance_by_deck_min_decks():
    """min_decks corta arquetipos com amostra pequena."""
    rows = [
        ("t1", "pg", 1, "Deck A", 0),
        ("t1", "po", 3, "Deck A", 0),
        ("t1", "pz", 2, "Deck B", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = grinder_performance_by_deck(df, grinder_min=2, min_decks=2)

    assert set(result["deck_name"]) == {"Deck A"}


def test_grinder_performance_by_deck_empty():
    """standings_df vazio -> DataFrame vazio com as colunas certas."""
    empty = pd.DataFrame(columns=EXP_INPUT_COLS)

    result = grinder_performance_by_deck(empty)

    assert result.empty
    assert list(result.columns) == GRINDER_COLS


SIZE_COLS = [
    "deck_name",
    "n_large",
    "share_large_pct",
    "n_small",
    "share_small_pct",
    "delta_pp",
]


def test_deck_share_by_size_split():
    """Share por segmento: torneios >= threshold vs menores."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck A", 0),
        ("t1", "p3", 3, "Deck B", 0),
        ("t1", "p4", 4, "Deck B", 0),
        ("t2", "p5", 1, "Deck A", 0),
        ("t2", "p6", 2, "Deck A", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = deck_share_by_size(df, size_threshold=3, min_decks=1)
    a = result[result["deck_name"] == "Deck A"].iloc[0]
    b = result[result["deck_name"] == "Deck B"].iloc[0]

    assert a["n_large"] == 2  # t1 tem 4 jogadores (>= 3)
    assert a["share_large_pct"] == pytest.approx(50.0)
    assert a["n_small"] == 2  # t2 tem 2 jogadores
    assert a["share_small_pct"] == pytest.approx(100.0)
    assert b["n_small"] == 0
    assert b["share_small_pct"] == pytest.approx(0.0)


def test_deck_share_by_size_delta_pp():
    """delta_pp = share grande - share pequeno; ordena decrescente."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck A", 0),
        ("t1", "p3", 3, "Deck B", 0),
        ("t1", "p4", 4, "Deck B", 0),
        ("t2", "p5", 1, "Deck A", 0),
        ("t2", "p6", 2, "Deck A", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = deck_share_by_size(df, size_threshold=3, min_decks=1)
    a = result[result["deck_name"] == "Deck A"].iloc[0]
    b = result[result["deck_name"] == "Deck B"].iloc[0]

    assert a["delta_pp"] == pytest.approx(-50.0)
    assert b["delta_pp"] == pytest.approx(50.0)
    assert result.iloc[0]["deck_name"] == "Deck B"  # maior delta primeiro


def test_deck_share_by_size_includes_droppers():
    """Share e composicao do campo: quem droppou conta."""
    rows = [
        ("t1", "p1", 5, "Deck A", 2),  # dropou
        ("t1", "p2", 1, "Deck B", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = deck_share_by_size(df, size_threshold=10, min_decks=1)
    a = result[result["deck_name"] == "Deck A"].iloc[0]

    assert a["n_small"] == 1
    assert a["share_small_pct"] == pytest.approx(50.0)


def test_deck_share_by_size_no_large_tournaments():
    """Sem torneio grande: n_large 0 e share/delta NaN (0/0)."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck B", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = deck_share_by_size(df, size_threshold=10, min_decks=1)
    a = result[result["deck_name"] == "Deck A"].iloc[0]

    assert a["n_large"] == 0
    assert pd.isna(a["share_large_pct"])
    assert pd.isna(a["delta_pp"])


def test_deck_share_by_size_min_decks():
    """min_decks corta pelo total de pilotos (grande + pequeno)."""
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck A", 0),
        ("t1", "p3", 3, "Deck B", 0),
    ]
    df = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = deck_share_by_size(df, size_threshold=2, min_decks=2)

    assert set(result["deck_name"]) == {"Deck A"}


def test_deck_share_by_size_empty():
    """standings_df vazio -> DataFrame vazio com as colunas certas."""
    empty = pd.DataFrame(columns=EXP_INPUT_COLS)

    result = deck_share_by_size(empty)

    assert result.empty
    assert list(result.columns) == SIZE_COLS


DIVERSITY_COLS = [
    "week",
    "n_players",
    "n_archetypes",
    "effective_archetypes",
    "top_deck",
    "top_share_pct",
]
TOURNAMENTS_COLS = ["id", "name", "date", "players", "format"]


def _tournaments(rows) -> pd.DataFrame:
    """Monta tournaments_df minimo (id, date) com as demais colunas fixas."""
    return pd.DataFrame(
        [(tid, "T", d, 2, "STANDARD") for tid, d in rows],
        columns=TOURNAMENTS_COLS,
    )


def test_meta_diversity_week_starts_monday():
    """Sabado e domingo caem na mesma semana; segunda seguinte abre outra."""
    tournaments = _tournaments(
        [
            ("t1", date(2026, 7, 11)),  # sabado
            ("t2", date(2026, 7, 12)),  # domingo
            ("t3", date(2026, 7, 13)),  # segunda seguinte
        ]
    )
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t2", "p2", 1, "Deck A", 0),
        ("t3", "p3", 1, "Deck A", 0),
    ]
    standings = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = meta_diversity_by_week(standings, tournaments)

    assert list(result["week"]) == [date(2026, 7, 6), date(2026, 7, 13)]
    assert result.iloc[0]["n_players"] == 2


def test_meta_diversity_effective_archetypes():
    """50/50 -> 2 arquetipos efetivos; monocultura -> 1."""
    tournaments = _tournaments([("t1", date(2026, 7, 7)), ("t2", date(2026, 7, 14))])
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck B", 0),
        ("t2", "p3", 1, "Deck A", 0),
        ("t2", "p4", 2, "Deck A", 0),
    ]
    standings = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = meta_diversity_by_week(standings, tournaments)

    assert result.iloc[0]["effective_archetypes"] == pytest.approx(2.0)
    assert result.iloc[1]["effective_archetypes"] == pytest.approx(1.0)


def test_meta_diversity_top_deck_and_share():
    """top_deck e o mais jogado da semana, com share em %."""
    tournaments = _tournaments([("t1", date(2026, 7, 7))])
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 2, "Deck A", 0),
        ("t1", "p3", 3, "Deck B", 0),
    ]
    standings = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = meta_diversity_by_week(standings, tournaments)
    week = result.iloc[0]

    assert week["top_deck"] == "Deck A"
    assert week["top_share_pct"] == pytest.approx(200 / 3)
    assert week["n_archetypes"] == 2


def test_meta_diversity_ignores_invalid_placing():
    """placing=0 fica fora das contagens da semana."""
    tournaments = _tournaments([("t1", date(2026, 7, 7))])
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t1", "p2", 0, "Deck B", 0),  # invalido
    ]
    standings = pd.DataFrame(rows, columns=EXP_INPUT_COLS)

    result = meta_diversity_by_week(standings, tournaments)

    assert result.iloc[0]["n_players"] == 1
    assert result.iloc[0]["n_archetypes"] == 1


def test_meta_diversity_empty():
    """Qualquer um dos frames vazio -> DataFrame vazio com as colunas certas."""
    empty_standings = pd.DataFrame(columns=EXP_INPUT_COLS)
    empty_tournaments = pd.DataFrame(columns=TOURNAMENTS_COLS)
    full_standings = pd.DataFrame(
        [("t1", "p1", 1, "Deck A", 0)], columns=EXP_INPUT_COLS
    )

    for standings, tournaments in [
        (empty_standings, _tournaments([("t1", date(2026, 7, 7))])),
        (full_standings, empty_tournaments),
    ]:
        result = meta_diversity_by_week(standings, tournaments)
        assert result.empty
        assert list(result.columns) == DIVERSITY_COLS


def test_plot_meta_diversity_smoke():
    """Smoke test: plot recebe o frame pronto de meta_diversity_by_week."""
    tournaments = _tournaments([("t1", date(2026, 7, 7)), ("t2", date(2026, 7, 14))])
    rows = [
        ("t1", "p1", 1, "Deck A", 0),
        ("t2", "p2", 1, "Deck B", 0),
    ]
    standings = pd.DataFrame(rows, columns=EXP_INPUT_COLS)
    weekly = meta_diversity_by_week(standings, tournaments)

    ax = plot_meta_diversity(weekly)

    assert ax is not None
