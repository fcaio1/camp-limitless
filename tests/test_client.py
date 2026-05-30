"""Testes para limitless.client."""

import pytest
import responses
from requests.exceptions import HTTPError

from limitless.client import LimitlessClient

BASE_URL = "https://play.limitlesstcg.com/api"


@pytest.fixture
def client() -> LimitlessClient:
    """Cliente padrao para os testes."""
    return LimitlessClient(api_key="test_key", base_url=BASE_URL)


@responses.activate
def test_list_tournaments_returns_parsed_json(client):
    """list_tournaments retorna a lista parseada do JSON."""
    payload = [
        {"id": "t1", "name": "Regional A", "date": "2026-05-01", "players": 200},
        {"id": "t2", "name": "Regional B", "date": "2026-05-08", "players": 150},
    ]
    responses.add(
        responses.GET,
        f"{BASE_URL}/tournaments",
        json=payload,
        status=200,
    )

    result = client.list_tournaments(game="PTCG", limit=50, page=1)

    assert result == payload
    assert "game=PTCG" in responses.calls[0].request.url
    assert "limit=50" in responses.calls[0].request.url


@responses.activate
def test_list_tournaments_sends_api_key_header(client):
    """X-Access-Key precisa estar no header quando key foi fornecida."""
    responses.add(responses.GET, f"{BASE_URL}/tournaments", json=[], status=200)

    client.list_tournaments(game="PTCG")

    assert responses.calls[0].request.headers["X-Access-Key"] == "test_key"


@responses.activate
def test_client_without_api_key_omits_header():
    """Sem key, nao envia X-Access-Key (modo anonimo)."""
    anon = LimitlessClient(api_key=None, base_url=BASE_URL)
    responses.add(responses.GET, f"{BASE_URL}/tournaments", json=[], status=200)

    anon.list_tournaments(game="PTCG")

    assert "X-Access-Key" not in responses.calls[0].request.headers


@responses.activate
def test_anonymous_client_can_fetch_tournaments_and_standings():
    """Endpoints publicos funcionam sem key."""
    anon = LimitlessClient(api_key=None, base_url=BASE_URL)
    responses.add(responses.GET, f"{BASE_URL}/tournaments", json=[{"id": "t1"}])
    responses.add(
        responses.GET, f"{BASE_URL}/tournaments/t1/standings", json=[{"player": "p"}]
    )

    assert anon.list_tournaments(game="PTCG") == [{"id": "t1"}]
    assert anon.tournament_standings("t1") == [{"player": "p"}]


def test_game_decks_without_key_raises():
    """game_decks exige key (documentacao oficial); falha rapido se ausente."""
    anon = LimitlessClient(api_key=None, base_url=BASE_URL)

    with pytest.raises(RuntimeError, match="API key"):
        anon.game_decks("PTCG")


@responses.activate
def test_tournament_details_returns_dict(client):
    """tournament_details retorna o dict completo."""
    payload = {"id": "t1", "name": "Regional A", "phases": []}
    responses.add(
        responses.GET,
        f"{BASE_URL}/tournaments/t1/details",
        json=payload,
        status=200,
    )

    result = client.tournament_details("t1")

    assert result == payload


@responses.activate
def test_tournament_standings_returns_list(client):
    """tournament_standings retorna lista de standings."""
    payload = [
        {
            "player": "p1",
            "placing": 1,
            "decklist": [{"count": 4, "name": "Iono"}],
            "deck": {"id": "charizard-ex", "name": "Charizard ex"},
        }
    ]
    responses.add(
        responses.GET,
        f"{BASE_URL}/tournaments/t1/standings",
        json=payload,
        status=200,
    )

    result = client.tournament_standings("t1")

    assert result == payload


@responses.activate
def test_tournament_pairings_returns_list(client):
    """tournament_pairings retorna a lista de partidas (matches)."""
    payload = [
        {
            "round": 1,
            "player1": "csavi1",
            "player2": "eazy",
            "winner": "csavi1",
        }
    ]
    responses.add(
        responses.GET,
        f"{BASE_URL}/tournaments/t1/pairings",
        json=payload,
        status=200,
    )

    result = client.tournament_pairings("t1")

    assert result == payload


@responses.activate
def test_game_decks_returns_list(client):
    """game_decks retorna regras de classificacao."""
    payload = [{"identifier": "char-ex", "name": "Charizard ex", "cards": []}]
    responses.add(
        responses.GET,
        f"{BASE_URL}/games/PTCG/decks",
        json=payload,
        status=200,
    )

    result = client.game_decks("PTCG")

    assert result == payload


@responses.activate
def test_http_error_raises_with_clear_message(client):
    """Erros HTTP nao-recuperaveis levantam HTTPError."""
    responses.add(
        responses.GET,
        f"{BASE_URL}/tournaments",
        json={"error": "unauthorized"},
        status=401,
    )

    with pytest.raises(HTTPError):
        client.list_tournaments(game="PTCG")


@responses.activate
def test_rate_limit_retries_and_succeeds(client, monkeypatch):
    """Em caso de 429, faz retry com backoff e retorna sucesso."""
    monkeypatch.setattr("limitless.client.time.sleep", lambda _s: None)
    responses.add(
        responses.GET, f"{BASE_URL}/tournaments", json={"e": "rate"}, status=429
    )
    responses.add(responses.GET, f"{BASE_URL}/tournaments", json=[], status=200)

    result = client.list_tournaments(game="PTCG")

    assert result == []
    assert len(responses.calls) == 2


@responses.activate
def test_rate_limit_gives_up_after_max_retries(client, monkeypatch):
    """Apos esgotar retries em 429, levanta HTTPError."""
    monkeypatch.setattr("limitless.client.time.sleep", lambda _s: None)
    for _ in range(10):
        responses.add(responses.GET, f"{BASE_URL}/tournaments", json={}, status=429)

    with pytest.raises(HTTPError):
        client.list_tournaments(game="PTCG")


@responses.activate
def test_rate_limit_respects_retry_after_header(client, monkeypatch):
    """Se a API mandar Retry-After, esperamos esse tempo (nao o backoff exp)."""
    waits: list[float] = []
    monkeypatch.setattr("limitless.client.time.sleep", lambda s: waits.append(s))
    responses.add(
        responses.GET,
        f"{BASE_URL}/tournaments",
        json={},
        status=429,
        headers={"Retry-After": "7"},
    )
    responses.add(responses.GET, f"{BASE_URL}/tournaments", json=[], status=200)

    client.list_tournaments(game="PTCG")

    assert any(w == 7.0 for w in waits)


@responses.activate
def test_client_throttles_with_min_interval(monkeypatch):
    """min_interval garante intervalo minimo entre requests sucessivos."""
    waits: list[float] = []
    monkeypatch.setattr("limitless.client.time.sleep", lambda s: waits.append(s))
    monkeypatch.setattr("limitless.client.time.monotonic", lambda: 0.0)
    throttled = LimitlessClient(api_key=None, base_url=BASE_URL, min_interval=0.5)
    responses.add(responses.GET, f"{BASE_URL}/tournaments", json=[], status=200)
    responses.add(responses.GET, f"{BASE_URL}/tournaments", json=[], status=200)

    throttled.list_tournaments(game="PTCG")
    throttled.list_tournaments(game="PTCG")

    assert any(w >= 0.5 for w in waits)
