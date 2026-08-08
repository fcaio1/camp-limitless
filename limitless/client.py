"""Cliente HTTP para a API do Limitless TCG.

Documentacao: https://docs.limitlesstcg.com/developer.html
"""

from __future__ import annotations

import logging
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 30
MAX_RETRIES = 5
# A janela do Limitless e de 300s ("50-in-5min"), e o Retry-After conta quanto
# falta dela. Teto menor que a janela fazia o retry cair dentro do mesmo limite
# e levar 429 de novo, gastando as tentativas sem nunca esperar o bastante.
MAX_BACKOFF = 300
RETRY_STATUSES = {429, 500, 502, 503, 504}


class LimitlessClient:
    """Wrapper fino sobre os endpoints publicos do Limitless TCG.

    Args:
        base_url: URL base da API.
        timeout: Timeout HTTP em segundos.
        min_interval: Intervalo minimo (segundos) entre requests sucessivos -
            throttle proativo para evitar rate limit. Default 0 (sem throttle).
    """

    def __init__(
        self,
        base_url: str = "https://play.limitlesstcg.com/api",
        timeout: int = DEFAULT_TIMEOUT,
        min_interval: float = 0.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._min_interval = min_interval
        self._last_request_at = 0.0
        self._session = requests.Session()

    def list_tournaments(
        self,
        game: str,
        limit: int = 50,
        page: int = 1,
        format: str | None = None,
    ) -> list[dict[str, Any]]:
        """Lista torneios filtrados por jogo (paginado)."""
        params: dict[str, Any] = {"game": game, "limit": limit, "page": page}
        if format:
            params["format"] = format
        return self._get("/tournaments", params=params)

    def tournament_details(self, tournament_id: str) -> dict[str, Any]:
        """Detalhes completos de um torneio."""
        return self._get(f"/tournaments/{tournament_id}/details")

    def tournament_standings(self, tournament_id: str) -> list[dict[str, Any]]:
        """Standings com decklists do torneio."""
        return self._get(f"/tournaments/{tournament_id}/standings")

    def tournament_pairings(self, tournament_id: str) -> list[dict[str, Any]]:
        """Pairings (partidas individuais) jogadas no torneio."""
        return self._get(f"/tournaments/{tournament_id}/pairings")

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET com throttle proativo + retry honrando Retry-After em 429/5xx."""
        url = f"{self._base_url}{path}"

        for attempt in range(MAX_RETRIES + 1):
            self._throttle()
            try:
                response = self._session.get(url, params=params, timeout=self._timeout)
            except (requests.ConnectionError, requests.Timeout) as exc:
                # Queda de conexao / timeout sao transientes (o servidor derruba
                # o socket sob carga) e nunca viram status HTTP; re-tenta com o
                # mesmo backoff dos 5xx em vez de tratar como fatal.
                self._last_request_at = time.monotonic()
                if attempt >= MAX_RETRIES:
                    logger.error("Erro de rede persistente em %s: %s", url, exc)
                    raise
                wait = min(2.0**attempt, MAX_BACKOFF)
                logger.warning(
                    "Tentativa %d falhou (rede: %s); aguardando %.1fs",
                    attempt + 1,
                    exc,
                    wait,
                )
                time.sleep(wait)
                continue
            except requests.RequestException as exc:
                logger.error("Erro de rede em %s: %s", url, exc)
                raise

            self._last_request_at = time.monotonic()

            if response.status_code not in RETRY_STATUSES:
                response.raise_for_status()
                return response.json()

            if attempt >= MAX_RETRIES:
                logger.error(
                    "Rate limit / falha persistente em %s (HTTP %s) - "
                    "esgotamos %d retries. Aguarde alguns minutos.",
                    url,
                    response.status_code,
                    MAX_RETRIES,
                )
                response.raise_for_status()

            wait = self._retry_wait(response, attempt)
            logger.warning(
                "Tentativa %d falhou (HTTP %s); aguardando %.1fs",
                attempt + 1,
                response.status_code,
                wait,
            )
            time.sleep(wait)

    def _throttle(self) -> None:
        if self._min_interval <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)

    @staticmethod
    def _retry_wait(response: requests.Response, attempt: int) -> float:
        """Usa Retry-After se a API mandar; senao backoff exponencial."""
        raw = response.headers.get("Retry-After")
        if raw:
            try:
                return min(float(raw), MAX_BACKOFF)
            except ValueError:
                pass
        return min(2.0**attempt, MAX_BACKOFF)
