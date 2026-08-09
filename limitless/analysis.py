"""Analises sobre o cards_df (formato tidy: 1 linha por carta-jogador-torneio).

Todas as funcoes sao puras (sem I/O) e retornam DataFrames novos.
Helpers de plot estao no final do arquivo.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:  # pragma: no cover
    from matplotlib.axes import Axes


DECK_UID_COL = "_deck_uid"

# Rotulos que nao sao arquetipos reais — excluidos da matriz de matchup.
_NON_ARCHETYPE = {"", "Unknown", "Other"}


def _with_deck_uid(cards_df: pd.DataFrame) -> pd.DataFrame:
    """Adiciona coluna que identifica unicamente cada deck (torneio + jogador).

    Necessario porque o mesmo nome de jogador pode aparecer em varios
    torneios — colapsa-los como 1 inflaria avg_copies acima do limite (4).
    """
    uid = cards_df["tournament_id"].astype(str) + "::" + cards_df["player"].astype(str)
    return cards_df.assign(**{DECK_UID_COL: uid})


def _total_decks(cards_df: pd.DataFrame) -> int:
    """Conta decks unicos (cada par tournament_id+player e um deck)."""
    if cards_df.empty:
        return 0
    return cards_df.groupby(["tournament_id", "player"]).ngroups


def top_cards(cards_df: pd.DataFrame, top_n: int = 30) -> pd.DataFrame:
    """Ranking de cartas mais jogadas no meta.

    Retorna colunas: card_name, total_copies, decks_with_card, inclusion_pct.
    """
    if cards_df.empty:
        return pd.DataFrame(
            columns=["card_name", "total_copies", "decks_with_card", "inclusion_pct"]
        )

    total_decks = _total_decks(cards_df)
    df = _with_deck_uid(cards_df)
    agg = (
        df.groupby("card_name")
        .agg(
            total_copies=("count", "sum"),
            decks_with_card=(DECK_UID_COL, "nunique"),
        )
        .reset_index()
    )
    agg["inclusion_pct"] = (agg["decks_with_card"] / total_decks) * 100
    return (
        agg.sort_values("total_copies", ascending=False)
        .head(top_n)
        .reset_index(drop=True)
    )


def cards_by_archetype(
    cards_df: pd.DataFrame, deck_name: str, top_n: int = 30
) -> pd.DataFrame:
    """Cartas mais usadas em um arquetipo especifico (ex: 'Charizard ex').

    Retorna colunas: card_name, category, avg_copies, decks_with_card,
    inclusion_pct.
    """
    subset = cards_df[cards_df["deck_name"] == deck_name]
    if subset.empty:
        return pd.DataFrame(
            columns=[
                "card_name",
                "category",
                "avg_copies",
                "decks_with_card",
                "inclusion_pct",
            ]
        )

    total_decks = _total_decks(subset)
    df = _with_deck_uid(subset)
    agg = (
        df.groupby(["card_name", "category"])
        .agg(
            total_copies=("count", "sum"),
            decks_with_card=(DECK_UID_COL, "nunique"),
        )
        .reset_index()
    )
    agg["avg_copies"] = agg["total_copies"] / agg["decks_with_card"]
    agg["inclusion_pct"] = (agg["decks_with_card"] / total_decks) * 100
    return (
        agg.sort_values(["inclusion_pct", "avg_copies"], ascending=False)
        .head(top_n)
        .reset_index(drop=True)
    )


def co_occurring_cards(
    cards_df: pd.DataFrame, deck_name: str, card_name: str, top_n: int = 30
) -> pd.DataFrame:
    """Cartas que mais co-ocorrem com `card_name` dentro de `deck_name`.

    Olha os decks (tournament_id+player) do arquetipo que incluem
    `card_name` e conta, entre eles, quais outras cartas aparecem junto e
    com que frequencia. Util pra ver o "pacote" que acompanha uma carta
    tech/variante (ex: o que vem junto de 'Risky Ruins' nos decks Dragapult).

    Retorna colunas: card_name, category, decks_with_both, co_occurrence_pct,
    avg_copies. Ordenado por co_occurrence_pct desc. A propria carta-ancora
    e excluida do resultado.
    """
    cols = [
        "card_name",
        "category",
        "decks_with_both",
        "co_occurrence_pct",
        "avg_copies",
    ]
    subset = cards_df[cards_df["deck_name"] == deck_name]
    if subset.empty:
        return pd.DataFrame(columns=cols)

    df = _with_deck_uid(subset)
    anchor_uids = set(df.loc[df["card_name"] == card_name, DECK_UID_COL])
    if not anchor_uids:
        return pd.DataFrame(columns=cols)

    companions = df[df[DECK_UID_COL].isin(anchor_uids) & (df["card_name"] != card_name)]
    agg = (
        companions.groupby(["card_name", "category"])
        .agg(
            decks_with_both=(DECK_UID_COL, "nunique"),
            total_copies=("count", "sum"),
        )
        .reset_index()
    )
    agg["co_occurrence_pct"] = (agg["decks_with_both"] / len(anchor_uids)) * 100
    agg["avg_copies"] = agg["total_copies"] / agg["decks_with_both"]
    return (
        agg.sort_values(["co_occurrence_pct", "avg_copies"], ascending=False)[cols]
        .head(top_n)
        .reset_index(drop=True)
    )


def card_performance_by_archetype(
    cards_df: pd.DataFrame,
    standings_df: pd.DataFrame,
    deck_name: str,
    win_top_n: int = 3,
) -> pd.DataFrame:
    """Performance dos decks de `deck_name` que jogam cada carta.

    Para cada carta no arquetipo, agrega placing medio e winrate apenas
    dos decks (tournament_id+player) do arquetipo que incluem aquela
    carta. Util pra responder "cartas X correlacionam com bons
    resultados dentro do arquetipo?".

    Unica funcao que cruza cards_df com standings_df — a metrica e
    por-carta mas a fonte do placing e o standings.

    Args:
        cards_df: tidy DataFrame de cartas (output do collector).
        standings_df: 1 linha por (torneio, jogador) com 'placing'.
        deck_name: arquetipo alvo.
        win_top_n: corte de vitoria (default 3, igual a winrate()).

    Retorna: card_name, n_decks_with_card, avg_placing,
        avg_placing_pct, winrate_pct. n_decks_with_card pode ser menor
        que decks_with_card de cards_by_archetype porque decks com
        placing invalido (=0) sao excluidos.
    """
    cols = [
        "card_name",
        "n_decks_with_card",
        "avg_placing",
        "avg_placing_pct",
        "winrate_pct",
    ]
    if cards_df.empty or standings_df.empty:
        return pd.DataFrame(columns=cols)

    # Tamanho do torneio = total de standings validos do tournament_id
    # (independente do arquetipo). Mesmo padrao de avg_placement.
    valid = standings_df[standings_df["placing"] > 0].copy()
    tournament_size = valid.groupby("tournament_id")["placing"].transform("size")
    valid["_placing_pct"] = valid["placing"] / tournament_size * 100
    valid["_win"] = valid["placing"].between(1, win_top_n)
    valid = valid[valid["drop"] == 0]  # dropados fora da performance
    valid[DECK_UID_COL] = (
        valid["tournament_id"].astype(str) + "::" + valid["player"].astype(str)
    )

    # Decks do arquetipo (mesmo deck_uid, com placing valido).
    arch_decks = valid[valid["deck_name"] == deck_name][
        [DECK_UID_COL, "placing", "_placing_pct", "_win"]
    ]
    if arch_decks.empty:
        return pd.DataFrame(columns=cols)

    # Pares (carta, deck) do arquetipo no cards_df.
    arch_cards = _with_deck_uid(cards_df[cards_df["deck_name"] == deck_name])
    pairs = arch_cards[["card_name", DECK_UID_COL]].drop_duplicates()

    merged = pairs.merge(arch_decks, on=DECK_UID_COL, how="inner")
    if merged.empty:
        return pd.DataFrame(columns=cols)

    agg = (
        merged.groupby("card_name")
        .agg(
            n_decks_with_card=(DECK_UID_COL, "nunique"),
            avg_placing=("placing", "mean"),
            avg_placing_pct=("_placing_pct", "mean"),
            winrate_pct=("_win", lambda s: s.mean() * 100),
        )
        .reset_index()
    )
    return agg[cols].reset_index(drop=True)


def category_distribution(
    cards_df: pd.DataFrame, by_deck: bool = False
) -> pd.DataFrame:
    """Distribuicao Pokemon / Treinador / Energia.

    Args:
        cards_df: DataFrame de cartas.
        by_deck: Se True, quebra por arquetipo e inclui as colunas
            'deck_name' e 'n_decks' (participacao do arquetipo no meta).
    """
    if cards_df.empty:
        cols = ["category", "total_copies", "share_pct"]
        if by_deck:
            cols = ["deck_name", *cols, "n_decks"]
        return pd.DataFrame(columns=cols)

    group_cols = ["deck_name", "category"] if by_deck else ["category"]
    agg = cards_df.groupby(group_cols)["count"].sum().reset_index(name="total_copies")
    if by_deck:
        totals = agg.groupby("deck_name")["total_copies"].transform("sum")
        # share_pct aqui e share DENTRO do deck (soma 100 por arquetipo), entao
        # nao ranqueia arquetipo: quem ranqueia e n_decks.
        decks = _with_deck_uid(cards_df).groupby("deck_name")[DECK_UID_COL].nunique()
        agg["n_decks"] = agg["deck_name"].map(decks)
    else:
        totals = agg["total_copies"].sum()
    agg["share_pct"] = (agg["total_copies"] / totals) * 100
    return agg.reset_index(drop=True)


def rare_cards(cards_df: pd.DataFrame, max_decks: int = 3) -> pd.DataFrame:
    """Cartas que aparecem em no maximo max_decks (tech choices)."""
    if cards_df.empty:
        return pd.DataFrame(columns=["card_name", "decks_with_card", "deck_names"])

    df = _with_deck_uid(cards_df)
    agg = (
        df.groupby("card_name")
        .agg(
            decks_with_card=(DECK_UID_COL, "nunique"),
            deck_names=("deck_name", lambda s: ", ".join(sorted(set(s)))),
        )
        .reset_index()
    )
    return (
        agg[agg["decks_with_card"] <= max_decks]
        .sort_values("decks_with_card")
        .reset_index(drop=True)
    )


def deck_share(cards_df: pd.DataFrame) -> pd.DataFrame:
    """Participacao de cada arquetipo no meta (% jogadores)."""
    if cards_df.empty:
        return pd.DataFrame(columns=["deck_name", "n_players", "share_pct"])

    unique = cards_df[["tournament_id", "player", "deck_name"]].drop_duplicates()
    agg = (
        unique.groupby("deck_name")
        .size()
        .reset_index(name="n_players")
        .sort_values("n_players", ascending=False)
    )
    total = agg["n_players"].sum()
    agg["share_pct"] = (agg["n_players"] / total) * 100
    return agg.reset_index(drop=True)


def avg_placement(standings_df: pd.DataFrame, min_decks: int = 5) -> pd.DataFrame:
    """Classificacao media de cada arquetipo nos torneios.

    Args:
        standings_df: 1 linha por (torneio, jogador) com coluna 'placing'.
        min_decks: filtra arquetipos com menos aparicoes (default 5).

    Retorna: deck_name, n_decks, avg_placing, avg_placing_pct.
        - avg_placing: posicao absoluta media (1 = melhor).
        - avg_placing_pct: posicao normalizada pelo tamanho do torneio
          (placing/total_no_torneio*100). Permite comparar torneios de
          tamanhos diferentes. 10% = top 10% do torneio, 50% = mediano.
    """
    cols = ["deck_name", "n_decks", "avg_placing", "avg_placing_pct"]
    if standings_df.empty:
        return pd.DataFrame(columns=cols)

    # placing=0 vem de _safe_int quando o dado e invalido; ignorar.
    valid = standings_df[standings_df["placing"] > 0].copy()
    # Tamanho do torneio = nro de standings validos do mesmo tournament_id.
    # Calculado ANTES de remover drops pra o _pct normalizar pelo campo cheio.
    tournament_size = valid.groupby("tournament_id")["placing"].transform("size")
    valid["_placing_pct"] = valid["placing"] / tournament_size * 100
    # Quem dropou (drop>0) nao reflete a forca do deck; fora da performance.
    valid = valid[valid["drop"] == 0]

    agg = (
        valid.groupby("deck_name")
        .agg(
            n_decks=("placing", "size"),
            avg_placing=("placing", "mean"),
            avg_placing_pct=("_placing_pct", "mean"),
        )
        .reset_index()
    )
    return (
        agg[agg["n_decks"] >= min_decks]
        .sort_values("avg_placing_pct")
        .reset_index(drop=True)
    )


def winrate(
    standings_df: pd.DataFrame, top_n: int = 3, min_decks: int = 5
) -> pd.DataFrame:
    """Winrate de cada arquetipo (win = terminou no top N).

    Args:
        standings_df: 1 linha por (torneio, jogador) com coluna 'placing'.
        top_n: corte para considerar vitoria (default 3).
        min_decks: filtra arquetipos com menos aparicoes (default 5).

    Retorna: deck_name, n_decks, wins, winrate_pct (ordenado por winrate desc).
    """
    cols = ["deck_name", "n_decks", "wins", "winrate_pct"]
    if standings_df.empty:
        return pd.DataFrame(columns=cols)

    valid = standings_df[standings_df["placing"] > 0].copy()
    valid = valid[valid["drop"] == 0]  # dropados fora da performance
    valid["_win"] = valid["placing"].between(1, top_n)
    agg = (
        valid.groupby("deck_name")
        .agg(n_decks=("placing", "size"), wins=("_win", "sum"))
        .reset_index()
    )
    agg["winrate_pct"] = (agg["wins"] / agg["n_decks"]) * 100
    return (
        agg[agg["n_decks"] >= min_decks]
        .sort_values("winrate_pct", ascending=False)
        .reset_index(drop=True)
    )


def deck_performance(
    standings_df: pd.DataFrame, top_n: int = 3, min_decks: int = 5
) -> pd.DataFrame:
    """Combina avg_placement + winrate num unico frame de performance.

    Args:
        standings_df: 1 linha por (torneio, jogador) com coluna 'placing'.
        top_n: corte para considerar vitoria (default 3).
        min_decks: filtra arquetipos com menos aparicoes (default 5).

    Retorna: deck_name, n_decks, avg_placing, avg_placing_pct, wins,
        winrate_pct (ordenado por avg_placing_pct, melhor primeiro).
    """
    avg = avg_placement(standings_df, min_decks=min_decks)
    win = winrate(standings_df, top_n=top_n, min_decks=min_decks)
    return avg.merge(win[["deck_name", "wins", "winrate_pct"]], on="deck_name")


def placement_distribution(
    standings_df: pd.DataFrame, min_decks: int = 5
) -> pd.DataFrame:
    """Mediana e quartis (Q1, Q3) das classificacoes por arquetipo.

    Mais robusto a outliers que avg_placement — mostra a forma da
    distribuicao (Q1-mediana-Q3), nao so o centro. Util quando um
    arquetipo tem alguns decks campeoes e muitos ruins (ou vice-versa),
    o que distorce a media.

    Args:
        standings_df: 1 linha por (torneio, jogador) com coluna 'placing'.
        min_decks: filtra arquetipos com menos aparicoes (default 5).

    Retorna: deck_name, n_decks,
        median_placing, q1_placing, q3_placing,             # absoluto
        median_placing_pct, q1_placing_pct, q3_placing_pct  # normalizado
        ordenado por median_placing_pct (menor = melhor).
    """
    cols = [
        "deck_name",
        "n_decks",
        "median_placing",
        "q1_placing",
        "q3_placing",
        "median_placing_pct",
        "q1_placing_pct",
        "q3_placing_pct",
    ]
    if standings_df.empty:
        return pd.DataFrame(columns=cols)

    # placing=0 vem de _safe_int quando o dado e invalido; ignorar.
    valid = standings_df[standings_df["placing"] > 0].copy()
    # _pct normaliza pelo campo cheio; drops saem so depois (da agregacao).
    tournament_size = valid.groupby("tournament_id")["placing"].transform("size")
    valid["_placing_pct"] = valid["placing"] / tournament_size * 100
    valid = valid[valid["drop"] == 0]  # dropados fora da performance

    agg = (
        valid.groupby("deck_name")
        .agg(
            n_decks=("placing", "size"),
            median_placing=("placing", "median"),
            q1_placing=("placing", lambda s: s.quantile(0.25)),
            q3_placing=("placing", lambda s: s.quantile(0.75)),
            median_placing_pct=("_placing_pct", "median"),
            q1_placing_pct=("_placing_pct", lambda s: s.quantile(0.25)),
            q3_placing_pct=("_placing_pct", lambda s: s.quantile(0.75)),
        )
        .reset_index()
    )
    return (
        agg[agg["n_decks"] >= min_decks][cols]
        .sort_values("median_placing_pct")
        .reset_index(drop=True)
    )


def drop_rate(standings_df: pd.DataFrame, min_decks: int = 5) -> pd.DataFrame:
    """Taxa de drop por arquetipo (atrito: quem desiste no meio).

    Aqui os drops SAO o objeto da analise, entao ninguem e excluido —
    so placing=0 (sentinela de dado invalido) fica de fora. Drop alto
    sugere deck que nao se recupera de um comeco ruim (ou que frustra o
    piloto). avg_drop_round e a rodada media de desistencia entre os que
    dropparam (NaN se nenhum droppou).

    Args:
        standings_df: 1 linha por (torneio, jogador), com coluna drop.
        min_decks: minimo de pilotos pro arquetipo entrar no ranking.

    Retorna: deck_name, n_decks, n_drops, drop_pct, avg_drop_round,
    ordenado por drop_pct decrescente.
    """
    cols = ["deck_name", "n_decks", "n_drops", "drop_pct", "avg_drop_round"]
    valid = (
        standings_df[standings_df["placing"] > 0]
        if not standings_df.empty
        else standings_df
    )
    if valid.empty:
        return pd.DataFrame(columns=cols)

    dropped_round = valid["drop"].where(valid["drop"] > 0)
    agg = (
        valid.assign(_drop_round=dropped_round)
        .groupby("deck_name")
        .agg(
            n_decks=("player", "size"),
            n_drops=("_drop_round", "count"),
            avg_drop_round=("_drop_round", "mean"),
        )
        .reset_index()
    )
    agg["drop_pct"] = agg["n_drops"] / agg["n_decks"] * 100
    return (
        agg[agg["n_decks"] >= min_decks][cols]
        .sort_values("drop_pct", ascending=False)
        .reset_index(drop=True)
    )


def tie_rate(standings_df: pd.DataFrame, min_decks: int = 5) -> pd.DataFrame:
    """Taxa de empate por arquetipo (decks lentos, risco de relogio).

    Soma os records (wins/losses/ties) dos pilotos que foram ate o fim
    (drop == 0, invariante das metricas de performance — record parcial
    de quem droppou distorceria a taxa) e mede a fatia de empates.
    Empate acima da media do campo sugere deck grindy que corre risco de
    tempo na rodada.

    Args:
        standings_df: 1 linha por (torneio, jogador), com wins/losses/ties.
        min_decks: minimo de pilotos pro arquetipo entrar no ranking.

    Retorna: deck_name, n_decks, wins, losses, ties, games, tie_pct,
    ordenado por tie_pct decrescente.
    """
    cols = ["deck_name", "n_decks", "wins", "losses", "ties", "games", "tie_pct"]
    if standings_df.empty:
        return pd.DataFrame(columns=cols)

    finishers = standings_df[
        (standings_df["placing"] > 0) & (standings_df["drop"] == 0)
    ]
    if finishers.empty:
        return pd.DataFrame(columns=cols)

    agg = (
        finishers.groupby("deck_name")
        .agg(
            n_decks=("player", "size"),
            wins=("wins", "sum"),
            losses=("losses", "sum"),
            ties=("ties", "sum"),
        )
        .reset_index()
    )
    agg["games"] = agg["wins"] + agg["losses"] + agg["ties"]
    agg["tie_pct"] = agg["ties"] / agg["games"] * 100
    return (
        agg[agg["n_decks"] >= min_decks][cols]
        .sort_values("tie_pct", ascending=False)
        .reset_index(drop=True)
    )


def _with_experience(standings_df: pd.DataFrame) -> pd.DataFrame:
    """Filtra placing valido e anexa _placing_pct e _apps (experiencia).

    _apps = torneios distintos do piloto na janela — torneio dropado conta
    como experiencia (participou), mesmo saindo das medias de performance.
    O denominador de _placing_pct e o campo completo (antes dos drops),
    mesmo padrao de avg_placement.
    """
    valid = standings_df[standings_df["placing"] > 0].copy()
    if valid.empty:
        return valid
    size = valid.groupby("tournament_id")["placing"].transform("size")
    valid["_placing_pct"] = valid["placing"] / size * 100
    apps = valid.groupby("player")["tournament_id"].nunique()
    valid["_apps"] = valid["player"].map(apps)
    return valid


def performance_by_experience(standings_df: pd.DataFrame) -> pd.DataFrame:
    """Placing normalizado medio por faixa de experiencia do piloto.

    Experiencia = nº de torneios distintos do piloto na janela coletada.
    Separa o efeito de habilidade/reps do efeito do deck: se as faixas
    mais experientes terminam bem melhor, parte do "deck bom" e "piloto
    bom". Faixas fixas: 1 / 2 / 3-4 / 5+ torneios.

    Args:
        standings_df: 1 linha por (torneio, jogador).

    Retorna: experience_band, n_players, n_decks, avg_placing_pct, na
    ordem das faixas (faixa sem pilotos aparece com contagem 0).
    """
    cols = ["experience_band", "n_players", "n_decks", "avg_placing_pct"]
    if standings_df.empty:
        return pd.DataFrame(columns=cols)
    valid = _with_experience(standings_df)
    if valid.empty:
        return pd.DataFrame(columns=cols)

    bands = pd.cut(
        valid["_apps"], [0, 1, 2, 4, float("inf")], labels=["1", "2", "3-4", "5+"]
    )
    finishers = valid.assign(experience_band=bands)
    finishers = finishers[finishers["drop"] == 0]
    agg = (
        finishers.groupby("experience_band", observed=False)
        .agg(
            n_players=("player", "nunique"),
            n_decks=("player", "size"),
            avg_placing_pct=("_placing_pct", "mean"),
        )
        .reset_index()
    )
    return agg[cols]


def grinder_performance_by_deck(
    standings_df: pd.DataFrame, grinder_min: int = 3, min_decks: int = 5
) -> pd.DataFrame:
    """Compara performance de grinders vs one-offs dentro de cada deck.

    Grinder = piloto com >= grinder_min torneios na janela; one-off, os
    demais. delta_pct negativo = grinders terminam melhor (deck que
    recompensa reps); medias parecidas = deck acessivel. Dois
    denominadores, de proposito: composicao (n_decks, n_grinders,
    grinder_share_pct) conta todo mundo com placing valido, incluindo
    quem droppou; as medias de performance seguem o invariante e usam so
    drop == 0.

    Args:
        standings_df: 1 linha por (torneio, jogador).
        grinder_min: minimo de torneios pra contar como grinder.
        min_decks: minimo de pilotos pro arquetipo entrar no ranking.

    Retorna: deck_name, n_decks, n_grinders, grinder_share_pct,
    grinder_avg_placing_pct, oneoff_avg_placing_pct, delta_pct (grinder
    menos one-off), ordenado por grinder_share_pct decrescente.
    """
    cols = [
        "deck_name",
        "n_decks",
        "n_grinders",
        "grinder_share_pct",
        "grinder_avg_placing_pct",
        "oneoff_avg_placing_pct",
        "delta_pct",
    ]
    if standings_df.empty:
        return pd.DataFrame(columns=cols)
    valid = _with_experience(standings_df)
    if valid.empty:
        return pd.DataFrame(columns=cols)

    valid["_grinder"] = valid["_apps"] >= grinder_min
    comp = (
        valid.groupby("deck_name")
        .agg(n_decks=("player", "size"), n_grinders=("_grinder", "sum"))
        .reset_index()
    )
    comp["grinder_share_pct"] = comp["n_grinders"] / comp["n_decks"] * 100

    finishers = valid[valid["drop"] == 0]
    if finishers.empty:
        out = comp.assign(
            grinder_avg_placing_pct=float("nan"),
            oneoff_avg_placing_pct=float("nan"),
        )
    else:
        perf = (
            finishers.groupby(["deck_name", "_grinder"])["_placing_pct"]
            .mean()
            .unstack()
            .reindex(columns=[True, False])
        )
        perf.columns = ["grinder_avg_placing_pct", "oneoff_avg_placing_pct"]
        out = comp.merge(perf.reset_index(), on="deck_name", how="left")
    out["delta_pct"] = out["grinder_avg_placing_pct"] - out["oneoff_avg_placing_pct"]
    return (
        out[out["n_decks"] >= min_decks][cols]
        .sort_values("grinder_share_pct", ascending=False)
        .reset_index(drop=True)
    )


def deck_share_by_size(
    standings_df: pd.DataFrame, size_threshold: int = 150, min_decks: int = 5
) -> pd.DataFrame:
    """Share de cada arquetipo em torneios grandes vs pequenos.

    O campo de um major nao e o campo de um local: delta_pp positivo =
    deck over-representado nos torneios grandes (>= size_threshold
    jogadores). Share e composicao do campo, entao quem droppou conta
    (mesmo criterio de deck_share); so placing=0 sai. O tamanho do
    torneio e o total de placings validos, antes de qualquer exclusao.

    Args:
        standings_df: 1 linha por (torneio, jogador).
        size_threshold: corte de jogadores pra torneio contar como grande.
        min_decks: minimo de pilotos (grande + pequeno) pro arquetipo.

    Retorna: deck_name, n_large, share_large_pct, n_small,
    share_small_pct, delta_pp (grande menos pequeno; NaN quando um
    segmento nao tem torneios), ordenado por delta_pp decrescente.
    """
    cols = [
        "deck_name",
        "n_large",
        "share_large_pct",
        "n_small",
        "share_small_pct",
        "delta_pp",
    ]
    if standings_df.empty:
        return pd.DataFrame(columns=cols)
    valid = standings_df[standings_df["placing"] > 0].copy()
    if valid.empty:
        return pd.DataFrame(columns=cols)

    t_size = valid.groupby("tournament_id")["placing"].transform("size")
    valid["_segment"] = (t_size >= size_threshold).map({True: "large", False: "small"})
    counts = (
        valid.groupby(["deck_name", "_segment"])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=["large", "small"], fill_value=0)
    )
    shares = counts / counts.sum(axis=0) * 100  # segmento vazio: 0/0 -> NaN

    out = pd.DataFrame(
        {
            "deck_name": counts.index,
            "n_large": counts["large"].values,
            "share_large_pct": shares["large"].values,
            "n_small": counts["small"].values,
            "share_small_pct": shares["small"].values,
        }
    )
    out["delta_pp"] = out["share_large_pct"] - out["share_small_pct"]
    return (
        out[(out["n_large"] + out["n_small"]) >= min_decks][cols]
        .sort_values("delta_pp", ascending=False, na_position="last")
        .reset_index(drop=True)
    )


def meta_diversity_by_week(
    standings_df: pd.DataFrame, tournaments_df: pd.DataFrame
) -> pd.DataFrame:
    """Diversidade do meta semana a semana (nº efetivo de arquetipos).

    effective_archetypes = 1/HHI dos shares da semana: 20 significa "o
    meta se comporta como 20 decks igualmente jogados". Queda ao longo
    das semanas = meta consolidando (preparar os matchups de cima paga
    mais); alta = meta aberto. Unica funcao que recebe tournaments_df —
    e a fonte da data (merge tournament_id == id); semanas comecam na
    segunda-feira.

    Args:
        standings_df: 1 linha por (torneio, jogador).
        tournaments_df: 1 linha por torneio, com colunas id e date.

    Retorna: week, n_players, n_archetypes, effective_archetypes,
    top_deck, top_share_pct, ordenado por week crescente.
    """
    cols = [
        "week",
        "n_players",
        "n_archetypes",
        "effective_archetypes",
        "top_deck",
        "top_share_pct",
    ]
    if standings_df.empty or tournaments_df.empty:
        return pd.DataFrame(columns=cols)
    valid = standings_df[standings_df["placing"] > 0]
    dates = tournaments_df[["id"]].assign(date=pd.to_datetime(tournaments_df["date"]))
    merged = valid.merge(dates, left_on="tournament_id", right_on="id")
    if merged.empty:
        return pd.DataFrame(columns=cols)

    week = merged["date"].dt.to_period("W").dt.start_time.dt.date
    rows = []
    for wk, group in merged.assign(_week=week).groupby("_week"):
        shares = group["deck_name"].value_counts(normalize=True)
        rows.append(
            {
                "week": wk,
                "n_players": len(group),
                "n_archetypes": group["deck_name"].nunique(),
                "effective_archetypes": 1 / (shares**2).sum(),
                "top_deck": shares.index[0],
                "top_share_pct": shares.iloc[0] * 100,
            }
        )
    return pd.DataFrame(rows, columns=cols).sort_values("week").reset_index(drop=True)


def _decided_long(
    matches_df: pd.DataFrame, keep_cols: tuple[str, ...] = ()
) -> pd.DataFrame:
    """Expande partidas decididas em formato longo (2 linhas por partida).

    Filtra arquetipos nao identificados (_NON_ARCHETYPE) e partidas sem
    vencedor claro — empate ('0'), double-loss ('-1'), bye e winner vazio
    nao casam com player1/player2, entao saem naturalmente. Cada partida
    decidida vira uma linha por direcao (deck_a vs deck_b e o inverso)
    com wins/losses 0/1; keep_cols copia colunas extras (ex: 'round')
    nas duas direcoes.
    """
    cols = ["deck_a", "deck_b", "wins", "losses", *keep_cols]
    if matches_df.empty:
        return pd.DataFrame(columns=cols)

    known = ~matches_df["deck1"].isin(_NON_ARCHETYPE) & ~matches_df["deck2"].isin(
        _NON_ARCHETYPE
    )
    valid = matches_df[known]
    d1won = valid["winner"] == valid["player1"]
    d2won = valid["winner"] == valid["player2"]
    decided = valid[d1won | d2won]
    if decided.empty:
        return pd.DataFrame(columns=cols)

    won = decided["winner"] == decided["player1"]
    extras = {col: decided[col].values for col in keep_cols}
    forward = pd.DataFrame(
        {
            "deck_a": decided["deck1"].values,
            "deck_b": decided["deck2"].values,
            "wins": won.astype(int).values,
            "losses": (~won).astype(int).values,
            **extras,
        }
    )
    backward = pd.DataFrame(
        {
            "deck_a": decided["deck2"].values,
            "deck_b": decided["deck1"].values,
            "wins": (~won).astype(int).values,
            "losses": won.astype(int).values,
            **extras,
        }
    )
    return pd.concat([forward, backward], ignore_index=True)


def matchup_table(matches_df: pd.DataFrame, min_games: int = 1) -> pd.DataFrame:
    """Winrate head-to-head entre arquetipos (so partidas decididas).

    Para cada par ordenado (deck_a, deck_b) conta vitorias/derrotas em
    partidas diretas: winrate_pct = wins / games * 100, com games =
    wins + losses. Empates, double-losses, byes e partidas com arquetipo
    nao identificado (Unknown/Other) sao descartados.

    Cada partida entra nas duas direcoes, entao a tabela e anti-simetrica:
    winrate(A vs B) + winrate(B vs A) = 100. Metrica de PARTIDA, diferente
    de winrate() (que mede % de top-N no torneio).

    Args:
        matches_df: 1 linha por partida (output do collector) com colunas
            player1, player2, deck1, deck2, winner.
        min_games: descarta pares com menos de min_games partidas.

    Retorna: deck_a, deck_b, wins, losses, games, winrate_pct.
    """
    cols = ["deck_a", "deck_b", "wins", "losses", "games", "winrate_pct"]
    long = _decided_long(matches_df)
    if long.empty:
        return pd.DataFrame(columns=cols)

    agg = long.groupby(["deck_a", "deck_b"])[["wins", "losses"]].sum().reset_index()
    agg["games"] = agg["wins"] + agg["losses"]
    agg["winrate_pct"] = agg["wins"] / agg["games"] * 100
    return (
        agg[agg["games"] >= min_games][cols]
        .sort_values(["deck_a", "winrate_pct"], ascending=[True, False])
        .reset_index(drop=True)
    )


def matchup_matrix(
    matches_df: pd.DataFrame, top_n: int = 12, min_games: int = 20
) -> pd.DataFrame:
    """Matriz quadrada de winrate (linha vence coluna) dos top_n arquetipos.

    Seleciona os top_n decks com mais partidas no total e pivota
    winrate_pct numa matriz deck_a x deck_b. Celulas com menos de
    min_games partidas ficam NaN (em branco no heatmap).

    Args:
        matches_df: output do collector (1 linha por partida).
        top_n: numero de arquetipos (linhas/colunas da matriz).
        min_games: minimo de partidas por celula (par de decks).
    """
    table = matchup_table(matches_df, min_games=min_games)
    if table.empty:
        return pd.DataFrame()

    total_games = table.groupby("deck_a")["games"].sum().sort_values(ascending=False)
    decks = list(total_games.head(top_n).index)
    matrix = table.pivot(
        index="deck_a", columns="deck_b", values="winrate_pct"
    ).reindex(index=decks, columns=decks)
    matrix.index.name = "deck_a"
    matrix.columns.name = "deck_b"
    return matrix


def winrate_by_phase(matches_df: pd.DataFrame, min_games: int = 20) -> pd.DataFrame:
    """Winrate por fase do suico (R1-3 / R4-6 / R7+), sem espelhos.

    No suico as rodadas tardias pareiam oponentes mais fortes, entao o
    winrate em R7+ e um sinal mais honesto que o winrate geral: decks que
    crescem nas mesas altas tem delta_pct positivo. Espelhos ficam de fora
    (50% por construcao); so partidas decididas contam (ver _decided_long).

    Partida de chave (is_bracket) tambem fica de fora: a API reporta o bracket
    inteiro como uma unica rodada, entao o `round` de uma final e 1 e ela
    cairia em r1_3 — contaminando justo o bucket que representa o inicio do
    suico, e com as partidas de maior nivel do torneio.

    Args:
        matches_df: 1 linha por partida (output do collector) com colunas
            round, player1, player2, deck1, deck2, winner, is_bracket.
        min_games: descarta decks com menos partidas decididas no total.

    Retorna: deck_name, games, games/winrate por fase (r1_3, r4_6,
    r7_plus) e delta_pct (R7+ menos R1-3; NaN se faltar fase), ordenado
    por delta_pct decrescente com NaN por ultimo.
    """
    cols = [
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
    long = _decided_long(matches_df, keep_cols=("round", "is_bracket"))
    long = long[(long["deck_a"] != long["deck_b"]) & ~long["is_bracket"].astype(bool)]
    if long.empty:
        return pd.DataFrame(columns=cols)

    phase = pd.cut(
        long["round"], [0, 3, 6, float("inf")], labels=["r1_3", "r4_6", "r7_plus"]
    )
    stats = (
        long.assign(phase=phase)
        .groupby(["deck_a", "phase"], observed=False)
        .agg(games=("wins", "size"), wins=("wins", "sum"))
        .reset_index()
    )
    stats["winrate_pct"] = stats["wins"] / stats["games"] * 100  # 0/0 -> NaN
    games_wide = stats.pivot(index="deck_a", columns="phase", values="games")
    rate_wide = stats.pivot(index="deck_a", columns="phase", values="winrate_pct")

    out = pd.DataFrame(
        {
            "deck_name": games_wide.index,
            "games": games_wide.sum(axis=1).values,
            "games_r1_3": games_wide["r1_3"].values,
            "winrate_r1_3_pct": rate_wide["r1_3"].values,
            "games_r4_6": games_wide["r4_6"].values,
            "winrate_r4_6_pct": rate_wide["r4_6"].values,
            "games_r7_plus": games_wide["r7_plus"].values,
            "winrate_r7_plus_pct": rate_wide["r7_plus"].values,
            "delta_pct": (rate_wide["r7_plus"] - rate_wide["r1_3"]).values,
        }
    )
    return (
        out[out["games"] >= min_games]
        .sort_values("delta_pct", ascending=False, na_position="last")
        .reset_index(drop=True)
    )


def mirror_rate(matches_df: pd.DataFrame, min_games: int = 20) -> pd.DataFrame:
    """Frequencia de espelho: % das partidas de cada deck contra ele mesmo.

    Mede o custo de jogar o deck popular — quanto maior, mais vale techar
    pro mirror. Espelho e questao de pareamento, nao de resultado, entao
    empates e double-losses contam como partida (diferente de
    matchup_table); so byes e arquetipos nao identificados saem. O espelho
    conta como 1 partida do deck, nao 2.

    Args:
        matches_df: 1 linha por partida (output do collector).
        min_games: descarta decks com menos partidas no total.

    Retorna: deck_name, games, mirrors, mirror_pct (desc).
    """
    cols = ["deck_name", "games", "mirrors", "mirror_pct"]
    if matches_df.empty:
        return pd.DataFrame(columns=cols)

    known = ~matches_df["deck1"].isin(_NON_ARCHETYPE) & ~matches_df["deck2"].isin(
        _NON_ARCHETYPE
    )
    valid = matches_df[known]
    if valid.empty:
        return pd.DataFrame(columns=cols)

    is_mirror = valid["deck1"] == valid["deck2"]
    sides = pd.concat(
        [
            pd.DataFrame(
                {"deck_name": valid["deck1"].values, "mirror": is_mirror.values}
            ),
            # lado 2 so das partidas normais: espelho ja contou 1x acima
            pd.DataFrame(
                {"deck_name": valid.loc[~is_mirror, "deck2"].values, "mirror": False}
            ),
        ],
        ignore_index=True,
    )
    agg = (
        sides.groupby("deck_name")
        .agg(games=("mirror", "size"), mirrors=("mirror", "sum"))
        .reset_index()
    )
    agg["mirror_pct"] = agg["mirrors"] / agg["games"] * 100
    return (
        agg[agg["games"] >= min_games][cols]
        .sort_values("mirror_pct", ascending=False)
        .reset_index(drop=True)
    )


# ---------------------------------------------------------------------------
# Plot helpers (lazy import do matplotlib).
# ---------------------------------------------------------------------------

# Paleta validada (CVD deltaE >= 8, contraste >= 3:1) contra o branco do
# notebook E o escuro do Streamlit — por isso uma paleta so serve nos dois, e
# apenas o cromo (fundo/tinta/grid) muda por modo. Ver dashboard/theme.py.
SERIES_COLOR = "#3987e5"
CATEGORY_COLORS = {"Pokemon": "#3987e5", "Trainer": "#d95926", "Energy": "#199e70"}
PHASE_RAMP = ("#86b6ef", "#3987e5", "#1c5cab")  # rampa de hue unico: cedo -> tarde


def plot_top_cards(df: pd.DataFrame, n: int = 20, ax: "Axes | None" = None):
    """Grafico horizontal das top N cartas (barh)."""
    import matplotlib.pyplot as plt

    if ax is None:
        _, ax = plt.subplots(figsize=(8, max(4, n * 0.3)))
    head = df.head(n).iloc[::-1]
    ax.barh(head["card_name"], head["total_copies"], color=SERIES_COLOR)
    ax.set_xlabel("Total de copias")
    ax.set_title(f"Top {n} cartas no meta")
    return ax


def plot_co_occurring_cards(df: pd.DataFrame, n: int = 20, ax: "Axes | None" = None):
    """Grafico horizontal das top N cartas por co-ocorrencia (%)."""
    import matplotlib.pyplot as plt

    if ax is None:
        _, ax = plt.subplots(figsize=(8, max(4, n * 0.3)))
    head = df.head(n).iloc[::-1]
    ax.barh(head["card_name"], head["co_occurrence_pct"], color=SERIES_COLOR)
    ax.set_xlabel("Co-ocorrencia (%)")
    ax.set_title(f"Top {n} cartas que aparecem junto")
    return ax


def plot_category_split(df_by_deck: pd.DataFrame, top_decks: int = 10):
    """Stacked bar de categorias por deck (top N arquetipos)."""
    import matplotlib.pyplot as plt

    pivot = df_by_deck.pivot(
        index="deck_name", columns="category", values="share_pct"
    ).fillna(0)
    # Ordena pela participacao no meta. pivot.sum(axis=1) daria sempre 100% —
    # as barras sao share dentro do deck — e o "top N" sairia arbitrario.
    order = (
        df_by_deck.groupby("deck_name")["n_decks"]
        .first()
        .sort_values(ascending=False)
        .head(top_decks)
        .index
    )
    pivot = pivot.loc[order[::-1]]  # barh cresce pra cima: maior no topo
    ax = pivot.plot(
        kind="barh",
        stacked=True,
        figsize=(9, max(4, top_decks * 0.4)),
        # Mapeia pelo nome da coluna: se uma categoria sumir do recorte, as
        # sobreviventes mantem a cor em vez de herdar a do vizinho.
        color=CATEGORY_COLORS,
        # Vao da cor da surface entre os segmentos, em vez de borda desenhada.
        edgecolor=plt.rcParams["figure.facecolor"],
        linewidth=2,
    )
    ax.set_xlabel("Porcentagem (%)")
    ax.set_title("Distribuicao Pokemon / Treinador / Energia por arquetipo")
    # As barras sempre somam 100%, entao nao sobra espaco dentro dos eixos: a
    # legenda tem que sair pra fora pra nao cobrir os segmentos.
    ax.legend(title="Categoria", loc="upper left", bbox_to_anchor=(1.01, 1.0))
    plt.tight_layout()
    return ax


def plot_deck_share(df: pd.DataFrame, n: int = 10, ax: "Axes | None" = None):
    """Barras horizontais da participacao dos top N decks (+ 'Outros').

    Share e magnitude ranqueada, nao parte-do-todo num relance: barra deixa
    comparar arquetipos proximos, coisa que uma pizza de 10+ fatias nao faz.
    """
    import matplotlib.pyplot as plt

    head = df.head(n).copy()
    others = df.iloc[n:]["share_pct"].sum()
    if others > 0:
        head = pd.concat(
            [
                head,
                pd.DataFrame(
                    [
                        {
                            # "Other" ja e um arquetipo real da Limitless (deck
                            # nao classificado); o balde da cauda precisa de um
                            # nome que nao se confunda com ele no mesmo grafico.
                            "deck_name": "Demais arquetipos",
                            "n_players": 0,
                            "share_pct": others,
                        }
                    ]
                ),
            ],
            ignore_index=True,
        )
    if ax is None:
        _, ax = plt.subplots(figsize=(8, max(4, len(head) * 0.35)))
    head = head.iloc[::-1]  # barh cresce pra cima: maior share no topo
    ax.barh(head["deck_name"], head["share_pct"], color=SERIES_COLOR)
    for y, value in enumerate(head["share_pct"]):
        ax.annotate(
            f"{value:.1f}%",
            (value, y),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
            fontsize="small",
        )
    ax.set_xlim(0, float(head["share_pct"].max()) * 1.15)
    ax.set_xlabel("Participacao (%)")
    ax.set_title("Participacao dos arquetipos no meta")
    plt.tight_layout()
    return ax


def plot_deck_performance(
    perf_df: pd.DataFrame,
    top_n: int = 3,
    label_top: int = 5,
    ax: "Axes | None" = None,
):
    """Scatter avg_placing_pct vs winrate% (cada ponto = arquetipo).

    Recebe a saida pronta de deck_performance() — evita recomputar a
    agregacao quando a tabela ja foi exibida ao lado. Eixo X invertido:
    esquerda = melhor. Tamanho do ponto proporcional a n_decks (amostra).
    Rotula os `label_top` arquetipos com maior winrate; `top_n` so
    documenta o corte de vitoria no rotulo do eixo Y.
    """
    import matplotlib.pyplot as plt

    if ax is None:
        _, ax = plt.subplots(figsize=(9, 6))
    ax.scatter(
        perf_df["avg_placing_pct"],
        perf_df["winrate_pct"],
        s=perf_df["n_decks"] * 3,
        alpha=0.6,
        color=SERIES_COLOR,
        # Anel da cor da surface separa os pontos que se sobrepoem.
        edgecolors=plt.rcParams["figure.facecolor"],
        linewidths=0.8,
    )
    ax.invert_xaxis()
    ax.set_xlabel("Classificacao media (% do torneio, esquerda = melhor)")
    ax.set_ylabel(f"Winrate (% top {top_n})")
    ax.set_title("Performance dos arquetipos no meta")
    for _, row in perf_df.nlargest(label_top, "winrate_pct").iterrows():
        ax.annotate(
            row["deck_name"],
            (row["avg_placing_pct"], row["winrate_pct"]),
            fontsize=8,
            xytext=(5, 5),
            textcoords="offset points",
        )
    plt.tight_layout()
    return ax


def plot_placement_distribution(
    standings_df: pd.DataFrame,
    top_n_decks: int = 10,
    min_decks: int = 5,
    normalized: bool = True,
):
    """Boxplot da distribuicao de classificacoes por arquetipo.

    Mostra Q1, mediana, Q3 e whiskers (min/max) para os top N
    arquetipos por tamanho de amostra. normalized=True usa placing_pct
    (comparavel entre torneios de tamanhos diferentes); False usa
    placing absoluto. Eixo X invertido: esquerda = melhor.
    """
    import matplotlib.pyplot as plt

    valid = standings_df[standings_df["placing"] > 0].copy()
    if normalized:
        tournament_size = valid.groupby("tournament_id")["placing"].transform("size")
        valid["_metric"] = valid["placing"] / tournament_size * 100
        xlabel = "Classificacao (% do torneio, esquerda = melhor)"
    else:
        valid["_metric"] = valid["placing"].astype(float)
        xlabel = "Classificacao absoluta (esquerda = melhor)"

    valid = valid[valid["drop"] == 0]  # dropados fora da performance

    # Top N arquetipos por amostra, depois reordenados pela mediana
    # (melhor no topo).
    counts = valid.groupby("deck_name").size()
    eligible = counts[counts >= min_decks].nlargest(top_n_decks).index
    subset = valid[valid["deck_name"].isin(eligible)]
    order = (
        subset.groupby("deck_name")["_metric"]
        .median()
        .sort_values(ascending=False)
        .index
    )
    data = [subset.loc[subset["deck_name"] == d, "_metric"].values for d in order]

    fig, ax = plt.subplots(figsize=(9, max(4, len(order) * 0.4)))
    ax.boxplot(
        data,
        tick_labels=list(order),
        orientation="horizontal",
        patch_artist=True,
        # So o preenchimento; a tinta das linhas vem do rcParams do tema.
        boxprops={"facecolor": SERIES_COLOR, "alpha": 0.55},
    )
    ax.invert_xaxis()
    ax.set_xlabel(xlabel)
    ax.set_title("Distribuicao de classificacoes por arquetipo (Q1-mediana-Q3)")
    plt.tight_layout()
    return ax


def plot_matchup_heatmap(matrix: pd.DataFrame, ax: "Axes | None" = None):
    """Heatmap da matriz de matchup — winrate da linha contra a coluna (%).

    Recebe a matriz pronta de matchup_matrix() — evita recomputar quando a
    tabela ja foi exibida ao lado. Cor divergente centrada em 50%: vermelho =
    matchup favoravel pra linha, azul = desfavoravel. Diagonal (mirror) ~50%.
    Celulas com poucas partidas ficam em branco (NaN).
    """
    import matplotlib.pyplot as plt
    import seaborn as sns

    if ax is None:
        side = max(6, len(matrix) * 0.7)
        _, ax = plt.subplots(figsize=(side + 1.5, side))
    sns.heatmap(
        matrix,
        ax=ax,
        cmap="RdBu_r",
        center=50,
        vmin=0,
        vmax=100,
        annot=True,
        fmt=".0f",
        linewidths=2,
        # Vao da cor da surface entre as celulas, em vez do risco branco fixo.
        linecolor=plt.rcParams["figure.facecolor"],
        cbar_kws={"label": "Winrate da linha (%)"},
    )
    ax.set_xlabel("Deck adversario (coluna)")
    ax.set_ylabel("Deck (linha)")
    ax.set_title("Matriz de matchup — winrate da linha vs. a coluna")
    plt.tight_layout()
    return ax


def plot_winrate_by_phase(
    phase_df: pd.DataFrame, n: int = 10, ax: "Axes | None" = None
):
    """Barras agrupadas do winrate por fase (top n decks por partidas).

    Recebe a saida pronta de winrate_by_phase(). Fases sao ordenadas
    (cedo -> tarde), entao a cor e sequencial: tons claro -> escuro do
    mesmo matiz. Linha em 50% marca o equilibrio; fase sem partidas
    (winrate NaN) simplesmente nao desenha barra.
    """
    import matplotlib.pyplot as plt

    head = phase_df.nlargest(n, "games").iloc[::-1]
    phases = [
        ("winrate_r1_3_pct", "R1-3", PHASE_RAMP[0]),
        ("winrate_r4_6_pct", "R4-6", PHASE_RAMP[1]),
        ("winrate_r7_plus_pct", "R7+", PHASE_RAMP[2]),
    ]
    if ax is None:
        _, ax = plt.subplots(figsize=(9, max(4, len(head) * 0.7)))
    height = 0.25
    positions = range(len(head))
    for i, (col, label, color) in enumerate(phases):
        # (1 - i): primeira fase no topo de cada grupo (barh cresce pra cima)
        offsets = [pos + (1 - i) * height for pos in positions]
        ax.barh(offsets, head[col], height=height, label=label, color=color)
    ax.axvline(50, color="gray", linestyle="--", linewidth=1, zorder=0)
    ax.set_yticks(list(positions), head["deck_name"])
    upper = float(head[[col for col, _, _ in phases]].max().max())
    if pd.notna(upper) and upper > 0:
        # folga a direita pra legenda nao cobrir as pontas das barras
        ax.set_xlim(0, min(100.0, upper * 1.25))
    ax.set_xlabel("Winrate (%)")
    ax.set_title(f"Winrate por fase do suico (top {n} decks por partidas)")
    ax.legend(title="Fase", loc="lower right")
    plt.tight_layout()
    return ax


def plot_meta_diversity(weekly_df: pd.DataFrame, ax: "Axes | None" = None):
    """Linha do nº efetivo de arquetipos por semana.

    Recebe a saida pronta de meta_diversity_by_week(). Queda = meta
    consolidando; alta = meta abrindo.
    """
    import matplotlib.pyplot as plt

    if ax is None:
        _, ax = plt.subplots(figsize=(9, 5))
    ax.plot(
        weekly_df["week"],
        weekly_df["effective_archetypes"],
        marker="o",
        color=SERIES_COLOR,
    )
    ax.set_ylabel("Nº efetivo de arquetipos (1/HHI)")
    ax.set_xlabel("Semana")
    ax.set_title("Diversidade do meta por semana")
    ax.figure.autofmt_xdate()
    plt.tight_layout()
    return ax
