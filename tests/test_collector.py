"""Testes para limitless.collector."""

import hashlib
import json
from datetime import date, timedelta
from unittest.mock import MagicMock

import requests

from limitless.cache import JsonCache
from limitless.collector import (
    RECENT_RESULTS_TTL,
    RECENT_TOURNAMENT_DAYS,
    CollectFilters,
    clear_results_cache,
    collect_recent,
    parse_decklist,
)


def _cache_ttl(cache_dir, key: str):
    """Le o ttl_seconds gravado pro cache (espelha o keying de cache.py)."""
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    envelope = json.loads((cache_dir / f"{digest}.json").read_text(encoding="utf-8"))
    return envelope["ttl_seconds"]


def _tournament(
    tid: str = "t1",
    players: int = 100,
    dt: str = "2026-05-01",
    fmt: str = "STANDARD",
) -> dict:
    return {
        "id": tid,
        "name": f"Tour {tid}",
        "date": dt,
        "players": players,
        "format": fmt,
    }


def _standing(
    player: str = "p1",
    placing: int = 1,
    deck_name: str = "Charizard ex",
    decklist: dict | list | None = None,
    drop: int | None = None,
) -> dict:
    return {
        "player": player,
        "placing": placing,
        "record": {"wins": 8, "losses": 1, "ties": 0},
        "drop": drop,
        "deck": {"id": deck_name.lower().replace(" ", "-"), "name": deck_name},
        "decklist": decklist
        or {
            "pokemon": [
                {"count": 4, "name": "Charizard ex", "set": "OBF", "number": "125"}
            ],
            "trainer": [{"count": 4, "name": "Iono", "set": "PAL", "number": "185"}],
            "energy": [
                {"count": 8, "name": "Fire Energy", "set": "SVE", "number": "10"}
            ],
        },
    }


def _pairing(
    player1: str = "p1",
    player2: str = "p2",
    winner: str = "p1",
    rnd: int = 1,
    phase: int = 1,
    table: int | None = 1,
    match: str | None = None,
) -> dict:
    """Pairing cru da API. `table` (suico) e `match` (chave) sao exclusivos."""
    pairing = {
        "round": rnd,
        "phase": phase,
        "player1": player1,
        "player2": player2,
        "winner": winner,
    }
    if match is not None:
        pairing["match"] = match
    else:
        pairing["table"] = table
    return pairing


def test_parse_decklist_structured_format():
    """Decklist com chaves pokemon/trainer/energy e parseado com categoria."""
    decklist = {
        "pokemon": [{"count": 4, "name": "X", "set": "S", "number": "1"}],
        "trainer": [{"count": 2, "name": "Y", "set": "S", "number": "2"}],
        "energy": [{"count": 8, "name": "Z", "set": "S", "number": "3"}],
    }

    cards = parse_decklist(decklist)

    assert len(cards) == 3
    cats = {c.name: c.category for c in cards}
    assert cats == {"X": "Pokemon", "Y": "Trainer", "Z": "Energy"}


def test_parse_decklist_flat_list_unknown_category():
    """Lista plana: categoria fica Unknown."""
    decklist = [{"count": 4, "name": "Iono", "set": "PAL", "number": "185"}]

    cards = parse_decklist(decklist)

    assert len(cards) == 1
    assert cards[0].category == "Unknown"


def test_parse_decklist_handles_missing_fields():
    """Campos ausentes nao quebram o parser."""
    decklist = {"pokemon": [{"count": 1, "name": "X"}]}

    cards = parse_decklist(decklist)

    assert cards[0].set == ""
    assert cards[0].number == ""


def test_collect_recent_filters_by_min_players():
    """Torneios abaixo de min_players sao excluidos."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [
        _tournament("t1", players=200),
        _tournament("t2", players=30),
    ]
    client.tournament_standings.return_value = [_standing()]

    data = collect_recent(
        client,
        CollectFilters(min_players=64),
        cache_dir=None,
    )

    assert len(data.tournaments_df) == 1
    assert data.tournaments_df.iloc[0]["id"] == "t1"


def test_collect_recent_filters_by_min_date():
    """Torneios anteriores a min_date sao excluidos."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [
        _tournament("t1", dt="2026-05-01"),
        _tournament("t2", dt="2026-04-01"),
    ]
    client.tournament_standings.return_value = [_standing()]

    data = collect_recent(
        client,
        CollectFilters(min_date=date(2026, 4, 15)),
        cache_dir=None,
    )

    assert len(data.tournaments_df) == 1
    assert data.tournaments_df.iloc[0]["id"] == "t1"


def test_collect_recent_filters_by_max_date():
    """Torneios depois de max_date sao excluidos (evita coletar em andamento)."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [
        _tournament("t1", dt="2026-05-01"),
        _tournament("t2", dt="2026-05-20"),
    ]
    client.tournament_standings.return_value = [_standing()]

    data = collect_recent(
        client,
        CollectFilters(max_date=date(2026, 5, 10)),
        cache_dir=None,
    )

    assert list(data.tournaments_df["id"]) == ["t1"]


def test_collect_recent_respects_max_tournaments():
    """max_tournaments limita quantos torneios coletar."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [
        _tournament("t1"),
        _tournament("t2"),
        _tournament("t3"),
    ]
    client.tournament_standings.return_value = [_standing()]

    data = collect_recent(client, CollectFilters(max_tournaments=2), cache_dir=None)

    assert len(data.tournaments_df) == 2


def test_collect_recent_builds_cards_df_with_one_row_per_card():
    """cards_df no formato tidy: 1 linha por (torneio, jogador, carta)."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [
        _standing("p1", placing=1),
        _standing("p2", placing=2),
    ]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert len(data.cards_df) == 6  # 2 jogadores x 3 cartas cada
    cols = set(data.cards_df.columns)
    assert {
        "tournament_id",
        "player",
        "placing",
        "deck_name",
        "card_name",
        "category",
        "count",
    }.issubset(cols)


def test_collect_recent_builds_matches_df_joining_player_to_deck():
    """matches_df: 1 linha por partida, com deck de cada jogador resolvido."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [
        _standing("p1", placing=1, deck_name="Charizard ex"),
        _standing("p2", placing=2, deck_name="Dragapult ex"),
    ]
    client.tournament_pairings.return_value = [_pairing("p1", "p2", winner="p1")]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert len(data.matches_df) == 1
    row = data.matches_df.iloc[0]
    assert row["tournament_id"] == "t1"
    assert row["deck1"] == "Charizard ex"
    assert row["deck2"] == "Dragapult ex"
    assert row["winner"] == "p1"
    assert row["round"] == 1


def test_collect_recent_keeps_swiss_table_as_match_label():
    """Fase suica: `table` vira match_label, identificando a mesa da rodada."""
    client = MagicMock()
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [_standing("p1"), _standing("p2")]
    client.tournament_pairings.return_value = [_pairing("p1", "p2", table=7)]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    row = data.matches_df.iloc[0]
    assert row["phase"] == 1
    assert row["match_label"] == "7"


def test_collect_recent_keeps_bracket_match_as_match_label():
    """Fase de chave: `match` vira match_label — o `table` nao existe la."""
    client = MagicMock()
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [_standing("p1"), _standing("p2")]
    client.tournament_pairings.return_value = [
        _pairing("p1", "p2", rnd=5, phase=2, match="W1-1"),
        _pairing("p1", "p2", rnd=5, phase=2, match="F"),
    ]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert list(data.matches_df["match_label"]) == ["W1-1", "F"]
    assert list(data.matches_df["phase"]) == [2, 2]


def test_collect_recent_distinguishes_repeated_bracket_pairs():
    """Mesmo par duas vezes na chave sao 2 linhas distintas, nao duplicata.

    Numa chave de eliminacao dupla o `round` e unico pro bracket inteiro, entao
    (round, player1, player2) colide entre a partida de chave e a final. E o
    match_label que separa as duas.
    """
    client = MagicMock()
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [_standing("p1"), _standing("p2")]
    client.tournament_pairings.return_value = [
        _pairing("p1", "p2", rnd=1, match="W1-1"),
        _pairing("p1", "p2", rnd=1, match="F"),
    ]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    key = ["tournament_id", "round", "player1", "player2", "match_label"]
    assert len(data.matches_df) == 2
    assert not data.matches_df.duplicated(subset=key).any()


def test_collect_recent_flags_bracket_matches():
    """is_bracket marca a partida que a API identificou por slot de chave.

    E o unico sinal que separa fase de chave de fase suica sem gastar um
    request no /details: quem tem `match` veio da chave, quem tem `table` veio
    do suico.
    """
    client = MagicMock()
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [_standing("p1"), _standing("p2")]
    client.tournament_pairings.return_value = [
        _pairing("p1", "p2", rnd=1, table=3),
        _pairing("p1", "p2", rnd=5, match="F"),
    ]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert list(data.matches_df["is_bracket"]) == [False, True]


def test_collect_recent_empty_match_label_when_api_omits_both():
    """No-show (`table` null, sem `match`) fica com match_label vazio.

    Sao linhas de derrota por ausencia, uma por jogador — o proprio player1 ja
    as distingue, entao o rotulo vazio nao colide.
    """
    client = MagicMock()
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [_standing("p1"), _standing("p2")]
    client.tournament_pairings.return_value = [
        _pairing("p1", player2="", winner="-1", table=None),
        _pairing("p2", player2="", winner="-1", table=None),
    ]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert list(data.matches_df["match_label"]) == ["", ""]


def test_collect_recent_marks_unknown_deck_for_unlisted_player():
    """Jogador do pairing ausente nos standings vira deck 'Unknown'."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [_standing("p1", deck_name="X")]
    client.tournament_pairings.return_value = [_pairing("p1", "ghost", winner="p1")]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    row = data.matches_df.iloc[0]
    assert row["deck1"] == "X"
    assert row["deck2"] == "Unknown"


def test_collect_recent_handles_null_placing_and_record():
    """Jogadores que dropam vem com placing/record/players nulos na API."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [
        {
            "id": "t1",
            "name": "T",
            "date": "2026-05-01",
            "players": None,
            "format": "STANDARD",
        }
    ]
    client.tournament_standings.return_value = [
        {
            "player": "p1",
            "placing": None,
            "record": None,
            "deck": None,
            "decklist": None,
        },
        {
            "player": "p2",
            "placing": 1,
            "record": {"wins": None, "losses": 2, "ties": 0},
            "deck": {"id": "x", "name": "X"},
            "decklist": [{"count": None, "name": "Iono", "set": "P", "number": "1"}],
        },
    ]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert len(data.standings_df) == 2
    assert data.standings_df.iloc[0]["placing"] == 0  # dropado vira 0
    assert data.standings_df.iloc[1]["wins"] == 0  # wins None vira 0
    assert data.tournaments_df.iloc[0]["players"] == 0


def test_collect_recent_captures_drop_field():
    """Campo 'drop' da API e capturado em standings_df (null->0, int->valor)."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [
        _standing("p1", placing=1, drop=None),  # foi ate o fim
        _standing("p2", placing=30, drop=3),  # dropou na rodada 3
    ]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert "drop" in data.standings_df.columns
    drops = dict(zip(data.standings_df["player"], data.standings_df["drop"]))
    assert drops["p1"] == 0  # null vira 0 (nao dropou)
    assert drops["p2"] == 3


def test_collect_recent_skips_tournaments_without_standings():
    """Torneio sem standings (lista vazia) nao quebra a coleta."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1"), _tournament("t2")]
    client.tournament_standings.side_effect = [[], [_standing()]]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert len(data.tournaments_df) == 1  # so o que teve standings
    assert data.tournaments_df.iloc[0]["id"] == "t2"


def test_collect_recent_persists_parquet_when_cache_dir_set(tmp_path):
    """Quando cache_dir e dado, persiste os 3 DataFrames em Parquet."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament()]
    client.tournament_standings.return_value = [_standing()]

    collect_recent(client, CollectFilters(), cache_dir=tmp_path)

    assert (tmp_path / "tournaments.parquet").exists()
    assert (tmp_path / "standings.parquet").exists()
    assert (tmp_path / "cards.parquet").exists()
    assert (tmp_path / "matches.parquet").exists()


def test_collect_recent_defaults_to_standard_format():
    """Por default, so torneios com format STANDARD entram."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [
        _tournament("t1", fmt="STANDARD"),
        _tournament("t2", fmt="EXPANDED"),
    ]
    client.tournament_standings.return_value = [_standing()]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert list(data.tournaments_df["id"]) == ["t1"]


def test_collect_recent_format_match_is_case_insensitive():
    """API as vezes devolve 'Standard', filtro nao deve falhar por caso."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1", fmt="Standard")]
    client.tournament_standings.return_value = [_standing()]

    data = collect_recent(client, CollectFilters(formats=("STANDARD",)), cache_dir=None)

    assert len(data.tournaments_df) == 1


def test_collect_recent_pushes_single_format_to_api():
    """Com 1 formato, o filtro vai como query param (server-side)."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = []

    collect_recent(client, CollectFilters(formats=("STANDARD",)), cache_dir=None)

    _, kwargs = client.list_tournaments.call_args
    assert kwargs.get("format") == "STANDARD"


def test_collect_recent_empty_formats_does_not_filter():
    """formats=() = sem filtro de formato (qualquer tipo passa)."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [
        _tournament("t1", fmt="STANDARD"),
        _tournament("t2", fmt="EXPANDED"),
    ]
    client.tournament_standings.return_value = [_standing()]

    data = collect_recent(client, CollectFilters(formats=()), cache_dir=None)

    assert len(data.tournaments_df) == 2


def test_collect_recent_stops_paging_once_page_leaves_window():
    """Pagina que ja saiu da janela encerra a paginacao (nao varre a historia)."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.tournament_standings.return_value = [_standing()]
    client.list_tournaments.side_effect = [
        [_tournament("t1", dt="2026-05-10"), _tournament("t2", dt="2026-05-08")],
        [_tournament("t3", dt="2026-05-02"), _tournament("t4", dt="2026-04-28")],
        [_tournament("t5", dt="2026-04-20"), _tournament("t6", dt="2026-04-18")],
    ]

    data = collect_recent(
        client,
        CollectFilters(min_date=date(2026, 5, 1), page_size=2),
        cache_dir=None,
    )

    assert client.list_tournaments.call_count == 2  # a 3a pagina nao e pedida
    assert list(data.tournaments_df["id"]) == ["t1", "t2", "t3"]  # t4 fora da janela


def test_collect_recent_dedupes_tournament_repeated_across_pages():
    """Torneio que aparece em duas paginas vira UMA linha.

    A lista da API e ordenada por data decrescente e muda enquanto paginamos:
    um torneio novo no topo empurra todo mundo pra baixo, e quem estava na
    fronteira da pagina N reaparece na N+1. Sem dedupe, o torneio repetido
    duplica tambem os standings/cards/matches dele — o loop de coleta roda o
    corpo inteiro de novo — e estoura a PK das quatro tabelas na carga.
    """
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.tournament_standings.return_value = [_standing()]
    client.list_tournaments.side_effect = [
        [_tournament("t1", dt="2026-05-10"), _tournament("t2", dt="2026-05-09")],
        # t2 reaparece: a lista andou entre os dois requests
        [_tournament("t2", dt="2026-05-09"), _tournament("t3", dt="2026-05-08")],
        [_tournament("t4", dt="2026-04-20")],
    ]

    data = collect_recent(
        client,
        CollectFilters(min_date=date(2026, 5, 1), page_size=2),
        cache_dir=None,
    )

    assert list(data.tournaments_df["id"]) == ["t1", "t2", "t3"]
    assert not data.standings_df.duplicated(subset=["tournament_id", "player"]).any()


def test_collect_recent_pages_on_while_window_not_exhausted():
    """Pagina inteira dentro da janela nao encerra a paginacao."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.tournament_standings.return_value = [_standing()]
    client.list_tournaments.side_effect = [
        [_tournament("t1", dt="2026-05-10"), _tournament("t2", dt="2026-05-09")],
        [_tournament("t3", dt="2026-05-08")],
    ]

    data = collect_recent(
        client,
        CollectFilters(min_date=date(2026, 5, 1), page_size=2),
        cache_dir=None,
    )

    assert client.list_tournaments.call_count == 2
    assert list(data.tournaments_df["id"]) == ["t1", "t2", "t3"]


def test_collect_recent_ignores_undated_tournament_when_stopping():
    """Data invalida nao encerra a paginacao (senao truncaria a coleta)."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.tournament_standings.return_value = [_standing()]
    client.list_tournaments.side_effect = [
        [_tournament("t1", dt="2026-05-10"), _tournament("t2", dt=None)],
        [_tournament("t3", dt="2026-05-06")],
    ]

    collect_recent(
        client,
        CollectFilters(min_date=date(2026, 5, 1), page_size=2),
        cache_dir=None,
    )

    assert client.list_tournaments.call_count == 2


def test_collect_recent_without_min_date_pages_to_the_end():
    """Sem min_date, a paginacao segue ate a pagina incompleta."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.tournament_standings.return_value = [_standing()]
    client.list_tournaments.side_effect = [
        [_tournament("t1", dt="2026-05-10"), _tournament("t2", dt="2020-01-01")],
        [_tournament("t3", dt="2019-01-01")],
    ]

    collect_recent(client, CollectFilters(page_size=2), cache_dir=None)

    assert client.list_tournaments.call_count == 2


def test_collect_recent_uses_cache_for_standings(tmp_path):
    """Standings cacheados nao chamam a API novamente."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [_standing()]

    collect_recent(client, CollectFilters(), cache_dir=tmp_path)
    client.tournament_standings.reset_mock()

    collect_recent(client, CollectFilters(), cache_dir=tmp_path)

    client.tournament_standings.assert_not_called()


def test_collect_recent_caches_tournament_list(tmp_path):
    """Re-execucao consecutiva nao bate /tournaments dnv (evita rate limit)."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [_standing()]

    collect_recent(client, CollectFilters(), cache_dir=tmp_path)
    client.list_tournaments.reset_mock()

    collect_recent(client, CollectFilters(), cache_dir=tmp_path)

    client.list_tournaments.assert_not_called()


def test_collect_recent_caches_recent_results_with_short_ttl(tmp_path):
    """Torneio no limite de recencia: standings e pairings ganham TTL curto.

    Recente pode ter sido coletado em andamento, entao o cache precisa
    expirar pra refrescar (em vez de congelar dados parciais pra sempre).
    """
    recent = (date.today() - timedelta(days=RECENT_TOURNAMENT_DAYS)).isoformat()
    client = MagicMock()
    client.tournament_pairings.return_value = [_pairing()]
    client.list_tournaments.return_value = [_tournament("t1", dt=recent)]
    client.tournament_standings.return_value = [_standing()]

    collect_recent(client, CollectFilters(), cache_dir=tmp_path)

    assert _cache_ttl(tmp_path, "standings:t1") == RECENT_RESULTS_TTL
    assert _cache_ttl(tmp_path, "pairings:t1") == RECENT_RESULTS_TTL


def test_collect_recent_caches_old_results_permanently(tmp_path):
    """Torneio antigo e imutavel: cache sem TTL (None = nunca expira)."""
    old = (date.today() - timedelta(days=RECENT_TOURNAMENT_DAYS + 1)).isoformat()
    client = MagicMock()
    client.tournament_pairings.return_value = [_pairing()]
    client.list_tournaments.return_value = [_tournament("t1", dt=old)]
    client.tournament_standings.return_value = [_standing()]

    collect_recent(client, CollectFilters(), cache_dir=tmp_path)

    assert _cache_ttl(tmp_path, "standings:t1") is None
    assert _cache_ttl(tmp_path, "pairings:t1") is None


def test_collect_recent_complete_true_on_success():
    """Coleta sem erro de API marca complete=True."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1")]
    client.tournament_standings.return_value = [_standing()]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert data.complete is True


def test_collect_recent_returns_partial_on_api_error():
    """Erro na API no meio do loop: retorna parcial sem levantar, complete=False."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1"), _tournament("t2")]
    client.tournament_standings.side_effect = [
        [_standing()],
        requests.HTTPError("429"),
    ]

    data = collect_recent(client, CollectFilters(), cache_dir=None)

    assert data.complete is False
    assert list(data.tournaments_df["id"]) == ["t1"]  # t2 (que falhou) fica de fora


def test_collect_recent_skips_parquet_persist_when_partial(tmp_path):
    """Parcial nao regrava os Parquets (o progresso fica no cache JSON).

    Evita reescrever os 4 arquivos a cada passe do loop de retomada; o
    Parquet so muda quando a coleta termina completa.
    """
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1"), _tournament("t2")]
    client.tournament_standings.side_effect = [
        [_standing()],
        requests.HTTPError("429"),
    ]

    data = collect_recent(client, CollectFilters(), cache_dir=tmp_path)

    assert data.complete is False
    assert not (tmp_path / "tournaments.parquet").exists()
    assert not (tmp_path / "standings.parquet").exists()
    assert not (tmp_path / "cards.parquet").exists()
    assert not (tmp_path / "matches.parquet").exists()


def test_collect_recent_resumes_from_cache_after_error(tmp_path):
    """Re-execucao apos parcial retoma do cache: t1 vem cacheado, t2 completa."""
    client = MagicMock()
    client.tournament_pairings.return_value = []
    client.list_tournaments.return_value = [_tournament("t1"), _tournament("t2")]
    client.tournament_standings.side_effect = [
        [_standing("p1")],  # run 1: t1 ok (cacheia)
        requests.HTTPError("429"),  # run 1: t2 falha -> para
        [_standing("p2")],  # run 2: t2 agora retorna (t1 vem do cache)
    ]

    first = collect_recent(client, CollectFilters(), cache_dir=tmp_path)
    assert first.complete is False
    client.tournament_standings.reset_mock()

    second = collect_recent(client, CollectFilters(), cache_dir=tmp_path)

    assert second.complete is True
    assert set(second.tournaments_df["id"]) == {"t1", "t2"}
    assert client.tournament_standings.call_count == 1  # so t2; t1 veio do cache
    assert (tmp_path / "standings.parquet").exists()  # completo persiste Parquet


def test_clear_results_cache_removes_standings_and_pairings(tmp_path):
    """Limpa standings+pairings dos torneios dados; mantem os demais."""
    cache = JsonCache(tmp_path)
    for tid in ("t1", "t2"):
        cache.set(f"standings:{tid}", [{"player": "p"}])
        cache.set(f"pairings:{tid}", [{"player1": "p"}])

    removed = clear_results_cache(tmp_path, ["t1"])

    assert removed == 2  # standings:t1 + pairings:t1
    assert cache.get("standings:t1") is None
    assert cache.get("pairings:t1") is None
    assert cache.get("standings:t2") is not None  # t2 intacto


def test_clear_results_cache_ignores_missing(tmp_path):
    """Limpar torneio sem cache nao quebra (conta so o que removeu)."""
    removed = clear_results_cache(tmp_path, ["inexistente"])

    assert removed == 0
