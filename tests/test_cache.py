"""Testes para limitless.cache."""

import json
import time

import pandas as pd
import pytest

from limitless.cache import (
    JsonCache,
    read_dataframe,
    write_dataframe,
)


@pytest.fixture
def cache(tmp_path) -> JsonCache:
    return JsonCache(cache_dir=tmp_path)


def test_cache_miss_returns_none(cache):
    assert cache.get("anything") is None


def test_cache_set_then_get_returns_value(cache):
    cache.set("k1", {"foo": "bar"})

    assert cache.get("k1") == {"foo": "bar"}


def test_cache_set_writes_json_file(cache, tmp_path):
    cache.set("standings:t1", [{"player": "p1"}])

    files = list(tmp_path.glob("*.json"))
    assert len(files) == 1
    envelope = json.loads(files[0].read_text(encoding="utf-8"))
    assert envelope["value"] == [{"player": "p1"}]


def test_cache_get_respects_ttl(cache):
    cache.set("k", {"v": 1}, ttl_seconds=1)
    assert cache.get("k") == {"v": 1}

    time.sleep(1.1)
    assert cache.get("k") is None


def test_cache_get_without_ttl_never_expires(cache):
    """Sem TTL, valores persistem (uso: standings de torneios finalizados)."""
    cache.set("k", {"v": 1})

    assert cache.get("k") == {"v": 1}


def test_cache_get_corrupted_file_returns_none(cache, tmp_path):
    """Arquivo corrompido nao quebra: trata como cache miss."""
    cache.set("k", {"v": 1})
    files = list(tmp_path.glob("*.json"))
    files[0].write_text("not json", encoding="utf-8")

    assert cache.get("k") is None


def test_cache_delete_removes_entry(cache):
    """delete remove a entrada e retorna True."""
    cache.set("k", {"v": 1})

    assert cache.delete("k") is True
    assert cache.get("k") is None


def test_cache_delete_missing_returns_false(cache):
    """Deletar chave inexistente retorna False (sem erro)."""
    assert cache.delete("nao-existe") is False


def test_write_and_read_dataframe(tmp_path):
    df = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})
    path = tmp_path / "test.parquet"

    write_dataframe(df, path)
    out = read_dataframe(path)

    assert out is not None
    pd.testing.assert_frame_equal(out, df)


def test_read_dataframe_missing_file_returns_none(tmp_path):
    assert read_dataframe(tmp_path / "missing.parquet") is None
