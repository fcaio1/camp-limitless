"""Cache em disco: JSON para respostas raw, Parquet para DataFrames."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)


class JsonCache:
    """Cache simples em arquivos JSON com TTL opcional."""

    def __init__(self, cache_dir: Path) -> None:
        self._dir = Path(cache_dir)
        self._dir.mkdir(parents=True, exist_ok=True)

    def get(self, key: str) -> Any | None:
        """Retorna valor cacheado ou None se ausente/expirado/corrompido."""
        path = self._path_for(key)
        if not path.exists():
            return None
        try:
            envelope = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Cache corrompido em %s: %s", path, exc)
            return None

        if self._is_expired(envelope):
            return None
        return envelope.get("value")

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        """Salva valor no cache. ttl_seconds=None => nunca expira."""
        envelope = {
            "value": value,
            "saved_at": time.time(),
            "ttl_seconds": ttl_seconds,
        }
        path = self._path_for(key)
        try:
            path.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            logger.error("Falha ao escrever cache %s: %s", path, exc)
            raise

    def delete(self, key: str) -> bool:
        """Remove a entrada do cache. Retorna True se existia, False se nao."""
        path = self._path_for(key)
        try:
            path.unlink()
            return True
        except FileNotFoundError:
            return False
        except OSError as exc:
            logger.error("Falha ao remover cache %s: %s", path, exc)
            raise

    def _path_for(self, key: str) -> Path:
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
        return self._dir / f"{digest}.json"

    @staticmethod
    def _is_expired(envelope: dict[str, Any]) -> bool:
        ttl = envelope.get("ttl_seconds")
        if ttl is None:
            return False
        age = time.time() - envelope.get("saved_at", 0)
        return age > ttl


def write_dataframe(df: pd.DataFrame, path: Path) -> None:
    """Persiste DataFrame em Parquet (cria diretorios se necessario)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        df.to_parquet(path, index=False)
    except OSError as exc:
        logger.error("Falha ao escrever Parquet %s: %s", path, exc)
        raise


def read_dataframe(path: Path) -> pd.DataFrame | None:
    """Le Parquet ou retorna None se inexistente."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        return pd.read_parquet(path)
    except OSError as exc:
        logger.warning("Falha ao ler Parquet %s: %s", path, exc)
        return None
