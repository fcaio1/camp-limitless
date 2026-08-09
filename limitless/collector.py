"""Orquestrador: lista torneios, busca standings, monta DataFrames."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from limitless.cache import JsonCache, write_dataframe
from limitless.client import LimitlessClient
from limitless.models import CardEntry

logger = logging.getLogger(__name__)

TOURNAMENTS_LIST_TTL = 60 * 10  # 10 minutos
# Torneios com data <= RECENT_TOURNAMENT_DAYS atras podem ter sido coletados
# em andamento — seus standings/pairings recebem TTL curto pra refrescar em vez
# de congelar dados parciais pra sempre. Mais antigos sao imutaveis (sem TTL).
RECENT_TOURNAMENT_DAYS = 2
RECENT_RESULTS_TTL = 60 * 60  # 1 hora
DECK_SECTION_TO_CATEGORY = {
    "pokemon": "Pokemon",
    "trainer": "Trainer",
    "energy": "Energy",
}


@dataclass
class CollectFilters:
    """Filtros para selecionar torneios.

    formats: tupla de formatos aceitos (match case-insensitive). Default
    e ('STANDARD',) — o formato competitivo principal do Pokemon TCG.
    Use formats=() para nao filtrar por formato.

    max_date: exclui torneios com data depois desta — util pra evitar
    coletar torneios do proprio dia, que podem estar em andamento.
    """

    min_date: date | None = None
    max_date: date | None = None
    min_players: int = 0
    max_tournaments: int | None = None
    formats: tuple[str, ...] = ("STANDARD",)
    game: str = "PTCG"
    page_size: int = 50


@dataclass
class CollectedData:
    """Saida da coleta: quatro DataFrames no formato tidy.

    complete=False sinaliza que a API falhou no meio do loop e a coleta parou
    cedo (parcial). O parcial nao e persistido em Parquet — o progresso fica
    no cache JSON por torneio; re-rodar collect_recent retoma de onde parou.
    """

    tournaments_df: pd.DataFrame
    standings_df: pd.DataFrame
    cards_df: pd.DataFrame
    matches_df: pd.DataFrame
    complete: bool = True


def parse_decklist(decklist: dict | list | None) -> list[CardEntry]:
    """Converte o decklist da API em lista de CardEntry.

    Aceita dois formatos:
    - dict com chaves 'pokemon'/'trainer'/'energy' (Pokemon TCG).
    - lista plana de cartas (categoria fica 'Unknown').
    """
    if not decklist:
        return []
    if isinstance(decklist, list):
        return [_card_from_dict(c, "Unknown") for c in decklist]

    cards: list[CardEntry] = []
    for section, items in decklist.items():
        category = DECK_SECTION_TO_CATEGORY.get(section.lower(), "Unknown")
        if not isinstance(items, list):
            continue
        cards.extend(_card_from_dict(c, category) for c in items)
    return cards


def _safe_int(value: Any, default: int = 0) -> int:
    """Converte para int tolerando None / strings invalidas."""
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _card_from_dict(raw: dict[str, Any], category: str) -> CardEntry:
    return CardEntry(
        name=str(raw.get("name", "")),
        set=str(raw.get("set", "")),
        number=str(raw.get("number", "")),
        count=_safe_int(raw.get("count"), default=1),
        category=category,
    )


def collect_recent(
    client: LimitlessClient,
    filters: CollectFilters,
    cache_dir: Path | None = None,
) -> CollectedData:
    """Coleta torneios recentes e retorna 4 DataFrames.

    Args:
        client: Cliente HTTP da API do Limitless.
        filters: Filtros de selecao (data, jogadores, quantidade).
        cache_dir: Se fornecido, cacheia standings em JSON e salva os
            DataFrames finais em Parquet quando a coleta termina completa.
    """
    cache = JsonCache(cache_dir) if cache_dir else None

    tournaments = _list_filtered_tournaments(client, filters, cache)
    if filters.max_tournaments is not None:
        tournaments = tournaments[: filters.max_tournaments]

    rows_tournaments: list[dict[str, Any]] = []
    rows_standings: list[dict[str, Any]] = []
    rows_cards: list[dict[str, Any]] = []
    rows_matches: list[dict[str, Any]] = []

    today = date.today()
    complete = True
    total = len(tournaments)
    for index, tour in enumerate(tournaments):
        ttl = _cache_ttl_for(tour, today)
        # Busca (falivel) separada da acumulacao (pura): se a API errar, paramos
        # ANTES de acumular qualquer linha desse torneio, deixando o parcial
        # atomico (o torneio que falhou fica inteiro de fora; a proxima execucao
        # o processa por completo, com os anteriores ja vindo do cache).
        try:
            standings = _fetch_standings_cached(client, tour["id"], cache, ttl)
            pairings = (
                _fetch_pairings_cached(client, tour["id"], cache, ttl)
                if standings
                else []
            )
        except requests.RequestException as exc:
            logger.error(
                "Erro na API no torneio %s (%d/%d coletados). Progresso salvo "
                "no cache; re-rode pra continuar de onde parou. Causa: %s",
                tour["id"],
                index,
                total,
                exc,
            )
            complete = False
            break

        if not standings:
            logger.info("Torneio %s sem standings; pulando.", tour["id"])
            continue
        rows_tournaments.append(_tournament_row(tour))
        for st in standings:
            _accumulate_standing(tour["id"], st, rows_standings, rows_cards)

        player_to_deck = _player_to_deck(standings)
        for pairing in pairings:
            _accumulate_match(tour["id"], pairing, player_to_deck, rows_matches)

    data = CollectedData(
        tournaments_df=pd.DataFrame(rows_tournaments),
        standings_df=pd.DataFrame(rows_standings),
        cards_df=pd.DataFrame(rows_cards),
        matches_df=pd.DataFrame(rows_matches),
        complete=complete,
    )

    # Parcial nao persiste: evita reescrever os 4 Parquets a cada passe do
    # loop de retomada — o progresso ja esta no cache JSON por torneio.
    if cache_dir is not None and complete:
        _persist_dataframes(data, Path(cache_dir))

    return data


def clear_results_cache(cache_dir: Path, tournament_ids: Iterable[str]) -> int:
    """Remove standings e pairings cacheados dos torneios informados.

    Util pra forcar re-coleta de torneios recentes — ex: os que foram
    cacheados ainda em andamento, antes da regra de TTL por recencia. Na
    proxima coleta eles sao buscados de novo (ja com o TTL certo).

    Args:
        cache_dir: diretorio do cache (settings.cache_dir).
        tournament_ids: ids dos torneios a limpar.

    Retorna o numero de entradas removidas (standings + pairings).
    """
    cache = JsonCache(cache_dir)
    removed = 0
    for tid in tournament_ids:
        for kind in ("standings", "pairings"):
            if cache.delete(f"{kind}:{tid}"):
                removed += 1
    return removed


def _list_filtered_tournaments(
    client: LimitlessClient,
    filters: CollectFilters,
    cache: JsonCache | None = None,
) -> list[dict[str, Any]]:
    """Pagina /tournaments e filtra por data, min_players e formato.

    Quando ha exatamente 1 formato, empurra como query param (server-side)
    para reduzir trafego e pagina menos. Cada pagina e cacheada por 10 min
    para reaproveitar entre execucoes consecutivas (evita rate limit).

    Com min_date, a paginacao para assim que a janela se esgota. Sem isso ela
    varreria a historia inteira (~250 paginas em PTCG/STANDARD) so pra
    descartar tudo no filtro no fim — a 6.5s por request, ~27min por execucao,
    independente de quantos dias se pediu.

    Deduplica por id: a lista vem em data decrescente e muda entre os
    requests, entao um torneio novo no topo empurra quem estava na fronteira
    da pagina N para a N+1 tambem. O repetido nao seria so uma linha a mais —
    o loop de coleta roda o corpo inteiro de novo pra ele, duplicando
    standings, cartas e partidas junto.
    """
    server_format = filters.formats[0] if len(filters.formats) == 1 else None
    collected: list[dict[str, Any]] = []
    seen: set[str] = set()
    page = 1
    while True:
        batch = _fetch_tournaments_page_cached(
            client, filters.game, filters.page_size, page, server_format, cache
        )
        if not batch:
            break
        for tour in batch:
            if tour["id"] not in seen:
                seen.add(tour["id"])
                collected.append(tour)
        if len(batch) < filters.page_size:
            break
        if filters.min_date and _page_leaves_window(batch, filters.min_date):
            break
        page += 1
        if filters.max_tournaments and len(collected) >= filters.max_tournaments * 3:
            break

    return [t for t in collected if _passes_filters(t, filters)]


def _page_leaves_window(batch: list[dict[str, Any]], min_date: date) -> bool:
    """True quando nenhuma pagina seguinte pode cair dentro da janela.

    A API devolve /tournaments em data decrescente (comportamento observado,
    nao documentado), entao basta o torneio mais antigo desta pagina ja ter
    saido da janela. Datas invalidas viram date.min em _parse_date e ficam de
    fora da conta: um registro torto encerraria a coleta cedo demais.
    """
    dates = [d for d in (_parse_date(t.get("date")) for t in batch) if d != date.min]
    return bool(dates) and min(dates) < min_date


def _fetch_tournaments_page_cached(
    client: LimitlessClient,
    game: str,
    limit: int,
    page: int,
    server_format: str | None,
    cache: JsonCache | None,
) -> list[dict[str, Any]]:
    """Cacheia cada pagina de /tournaments por TOURNAMENTS_LIST_TTL segundos."""
    cache_key = f"tournaments:{game}:{server_format or 'ALL'}:p{page}:l{limit}"
    if cache is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    batch = client.list_tournaments(
        game=game, limit=limit, page=page, format=server_format
    )
    if cache is not None and batch:
        cache.set(cache_key, batch, ttl_seconds=TOURNAMENTS_LIST_TTL)
    return batch


def _passes_filters(tour: dict[str, Any], filters: CollectFilters) -> bool:
    if _safe_int(tour.get("players")) < filters.min_players:
        return False
    if filters.min_date and _parse_date(tour.get("date")) < filters.min_date:
        return False
    if filters.max_date and _parse_date(tour.get("date")) > filters.max_date:
        return False
    if filters.formats:
        allowed = {f.upper() for f in filters.formats}
        if (tour.get("format") or "").upper() not in allowed:
            return False
    return True


def _parse_date(raw: Any) -> date:
    if isinstance(raw, date):
        return raw
    if not raw:
        return date.min
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).date()
    except ValueError:
        return date.min


def _cache_ttl_for(tour: dict[str, Any], today: date) -> int | None:
    """TTL pro cache de standings/pairings conforme a recencia do torneio.

    Recentes (<= RECENT_TOURNAMENT_DAYS) podem ter sido coletados em
    andamento -> TTL curto pra refrescar. Antigos sao imutaveis -> None.
    """
    age = (today - _parse_date(tour.get("date"))).days
    return RECENT_RESULTS_TTL if age <= RECENT_TOURNAMENT_DAYS else None


def _fetch_standings_cached(
    client: LimitlessClient,
    tournament_id: str,
    cache: JsonCache | None,
    ttl_seconds: int | None = None,
) -> list[dict[str, Any]]:
    """Busca standings com cache. ttl_seconds=None => nunca expira (torneio
    antigo, imutavel); curto pros recentes (ver _cache_ttl_for)."""
    cache_key = f"standings:{tournament_id}"
    if cache is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    standings = client.tournament_standings(tournament_id)
    if cache is not None and standings:
        cache.set(cache_key, standings, ttl_seconds=ttl_seconds)
    return standings


def _fetch_pairings_cached(
    client: LimitlessClient,
    tournament_id: str,
    cache: JsonCache | None,
    ttl_seconds: int | None = None,
) -> list[dict[str, Any]]:
    """Busca pairings com cache. ttl_seconds=None => nunca expira (torneio
    antigo, imutavel); curto pros recentes (ver _cache_ttl_for)."""
    cache_key = f"pairings:{tournament_id}"
    if cache is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    pairings = client.tournament_pairings(tournament_id)
    if cache is not None and pairings:
        cache.set(cache_key, pairings, ttl_seconds=ttl_seconds)
    return pairings


def _tournament_row(tour: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": tour["id"],
        "name": tour.get("name", ""),
        "date": _parse_date(tour.get("date")),
        "players": _safe_int(tour.get("players")),
        "format": tour.get("format", ""),
    }


def _standing_player(standing: dict[str, Any]) -> str:
    """ID do jogador — mesmo namespace dos pairings player1/player2.

    Extraido pra garantir que standings e matches usem a MESMA chave de join
    (o campo `player`, ex: 'csavi1'); senao deck1/deck2 nao resolveriam.
    """
    return standing.get("player") or standing.get("name", "")


def _player_to_deck(standings: list[dict[str, Any]]) -> dict[str, str]:
    """Mapa player -> deck_name pra resolver os decks dos pairings."""
    return {
        _standing_player(st): (st.get("deck") or {}).get("name", "Unknown")
        for st in standings
    }


def _accumulate_standing(
    tournament_id: str,
    standing: dict[str, Any],
    rows_standings: list[dict[str, Any]],
    rows_cards: list[dict[str, Any]],
) -> None:
    """Adiciona uma linha em standings e N linhas (1/carta) em cards."""
    deck = standing.get("deck") or {}
    deck_name = deck.get("name", "Unknown")
    deck_id = deck.get("id", "unknown")
    player = _standing_player(standing)
    placing = _safe_int(standing.get("placing"))
    # drop=0 (null da API) => foi ate o fim; >0 => rodada em que se retirou.
    drop = _safe_int(standing.get("drop"))
    record = standing.get("record") or {}

    rows_standings.append(
        {
            "tournament_id": tournament_id,
            "player": player,
            "placing": placing,
            "drop": drop,
            "wins": _safe_int(record.get("wins")),
            "losses": _safe_int(record.get("losses")),
            "ties": _safe_int(record.get("ties")),
            "deck_id": deck_id,
            "deck_name": deck_name,
        }
    )
    for card in parse_decklist(standing.get("decklist")):
        rows_cards.append(
            {
                "tournament_id": tournament_id,
                "player": player,
                "placing": placing,
                "deck_id": deck_id,
                "deck_name": deck_name,
                "card_name": card.name,
                "card_set": card.set,
                "card_number": card.number,
                "count": card.count,
                "category": card.category,
            }
        )


def _match_label(pairing: dict[str, Any]) -> str:
    """Rotulo que identifica a partida dentro da rodada.

    A API nomeia a mesma coisa de dois jeitos conforme o tipo de fase: `table`
    em fase suica, `match` em fase de chave ('W1-1', 'L2-1', 'F'). O segundo e
    o que torna a partida identificavel, porque uma chave inteira e reportada
    como uma UNICA rodada — sem ele, o mesmo par jogando de novo (ex: quartas e
    final) e dois byes do mesmo jogador viram linhas indistinguiveis.

    Volta '' quando a API omite ambos, o que acontece nas linhas de derrota por
    ausencia (`table` null): ali cada linha ja tem um player1 diferente.
    """
    if pairing.get("match") is not None:
        return str(pairing["match"])
    if pairing.get("table") is not None:
        return str(pairing["table"])
    return ""


def _accumulate_match(
    tournament_id: str,
    pairing: dict[str, Any],
    player_to_deck: dict[str, str],
    rows_matches: list[dict[str, Any]],
) -> None:
    """Adiciona 1 linha por partida, resolvendo o deck de cada jogador.

    `winner` e mantido cru (id do vencedor, '0' empate, '-1' double-loss);
    a analise decide o resultado comparando com player1/player2.
    """
    player1 = str(pairing.get("player1") or "")
    player2 = str(pairing.get("player2") or "")
    winner = pairing.get("winner")
    rows_matches.append(
        {
            "tournament_id": tournament_id,
            "phase": _safe_int(pairing.get("phase"), default=1),
            "round": _safe_int(pairing.get("round")),
            "match_label": _match_label(pairing),
            # Unico sinal de fase de chave que nao custa um request no /details.
            "is_bracket": pairing.get("match") is not None,
            "player1": player1,
            "player2": player2,
            "deck1": player_to_deck.get(player1, "Unknown"),
            "deck2": player_to_deck.get(player2, "Unknown"),
            "winner": "" if winner is None else str(winner),
        }
    )


def _persist_dataframes(data: CollectedData, cache_dir: Path) -> None:
    write_dataframe(data.tournaments_df, cache_dir / "tournaments.parquet")
    write_dataframe(data.standings_df, cache_dir / "standings.parquet")
    write_dataframe(data.cards_df, cache_dir / "cards.parquet")
    write_dataframe(data.matches_df, cache_dir / "matches.parquet")
