"""Tipos de dominio do projeto (dataclasses)."""

import datetime as _dt
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Tournament:
    """Resumo de um torneio do Limitless."""

    id: str
    name: str
    date: _dt.date
    players: int
    format: str | None = None


@dataclass(frozen=True)
class DeckArchetype:
    """Arquetipo de deck classificado pelo Limitless."""

    id: str
    name: str
    icons: tuple[str, ...] = ()


@dataclass(frozen=True)
class CardEntry:
    """Uma carta dentro de um decklist."""

    name: str
    set: str
    number: str
    count: int
    category: str = "Unknown"  # Pokemon / Trainer / Energy


@dataclass(frozen=True)
class Standing:
    """Resultado de um jogador em um torneio (com decklist)."""

    tournament_id: str
    player: str
    placing: int
    wins: int = 0
    losses: int = 0
    ties: int = 0
    deck: DeckArchetype | None = None
    cards: tuple[CardEntry, ...] = field(default_factory=tuple)
