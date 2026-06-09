"""
tests/test_chroma_store.py — rag/chroma_store.py

ChromaDB vector store wrapper. A fake in-memory collection is injected via
_get_collection so no real embedding model or disk index is built. Verifies
result shaping, batch upsert, idempotency, and the silent-fallback contract.
"""

from unittest.mock import MagicMock, patch

import pytest

import rag.chroma_store as cs


class FakeCollection:
    def __init__(self, count=0):
        self._count = count
        self.upserts = []

    def count(self):
        return self._count

    def upsert(self, ids, documents, metadatas):
        self.upserts.append((ids, documents, metadatas))
        self._count += len(ids)

    def query(self, query_texts, n_results):
        # Echo back n_results synthetic docs
        docs = [f"doc {i}" for i in range(n_results)]
        metas = [{"source": "CDC", "topic": f"t{i}"} for i in range(n_results)]
        return {"documents": [docs], "metadatas": [metas]}


@pytest.fixture
def fake_col():
    col = FakeCollection()
    with patch.object(cs, "_get_collection", return_value=col):
        yield col


# ── query ───────────────────────────────────────────────────────────────────────

def test_query_empty_collection_returns_empty(fake_col):
    assert cs.query("scabies") == []


def test_query_returns_shaped_chunks(fake_col):
    fake_col._count = 10
    out = cs.query("scabies", top_k=3)
    assert len(out) == 3
    assert set(out[0].keys()) == {"text", "source", "topic"}
    assert out[0]["source"] == "CDC"


def test_query_caps_at_collection_count(fake_col):
    fake_col._count = 2
    out = cs.query("x", top_k=5)
    assert len(out) == 2


def test_query_swallows_errors():
    bad = MagicMock()
    bad.count.side_effect = RuntimeError("chroma down")
    with patch.object(cs, "_get_collection", return_value=bad):
        assert cs.query("x") == []


# ── build_from_chunks ───────────────────────────────────────────────────────────

def test_build_inserts_all_chunks(fake_col):
    chunks = [{"text": f"t{i}", "source": "CDC", "topic": "x"} for i in range(3)]
    assert cs.build_from_chunks(chunks) is True
    assert fake_col.count() == 3


def test_build_idempotent_when_up_to_date(fake_col):
    fake_col._count = 5
    chunks = [{"text": "t", "source": "", "topic": ""} for _ in range(5)]
    assert cs.build_from_chunks(chunks) is True
    assert fake_col.upserts == []  # no re-insert


def test_build_batches(fake_col):
    cs._BATCH_SIZE = 50  # default; 120 chunks → 3 batches
    chunks = [{"text": f"t{i}", "source": "", "topic": ""} for i in range(120)]
    cs.build_from_chunks(chunks)
    assert len(fake_col.upserts) == 3


def test_build_returns_false_on_error():
    bad = MagicMock()
    bad.count.side_effect = RuntimeError("init failed")
    with patch.object(cs, "_get_collection", return_value=bad):
        assert cs.build_from_chunks([{"text": "t"}]) is False


# ── is_available ──────────────────────────────────────────────────────────────

def test_is_available_true_with_docs(fake_col):
    fake_col._count = 7
    assert cs.is_available() is True


def test_is_available_false_when_empty(fake_col):
    assert cs.is_available() is False


def test_is_available_false_on_error():
    bad = MagicMock()
    bad.count.side_effect = RuntimeError("x")
    with patch.object(cs, "_get_collection", return_value=bad):
        assert cs.is_available() is False
