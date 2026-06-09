"""
tests/test_rag_cache.py — rag/cache.py

SHA-256 keyed disk cache for RAG answers. Tests use a temp cache file
(monkeypatched _CACHE_PATH). Verifies key normalisation, round-trip,
the never-raises save contract, and the bounded-size prune.
"""

import json

import pytest

import rag.cache as cache


@pytest.fixture
def temp_cache(tmp_path, monkeypatch):
    f = tmp_path / "rag_cache.json"
    monkeypatch.setattr(cache, "_CACHE_PATH", str(f))
    return f


# ── make_key ──────────────────────────────────────────────────────────────────

def test_make_key_is_sha256_hex():
    k = cache.make_key("What is scabies?")
    assert len(k) == 64
    int(k, 16)  # must be valid hex


def test_make_key_normalises_case_and_whitespace():
    assert cache.make_key("  ScAbIeS  ") == cache.make_key("scabies")


def test_make_key_distinguishes_lang():
    assert cache.make_key("q", lang="en") != cache.make_key("q", lang="bn")


def test_make_key_distinguishes_disease_context():
    assert cache.make_key("q", disease_context="Tinea") != cache.make_key("q")


# ── get / put round-trip ────────────────────────────────────────────────────────

def test_get_missing_returns_none(temp_cache):
    assert cache.get("deadbeef") is None


def test_put_then_get(temp_cache):
    k = cache.make_key("what is tinea?")
    cache.put(k, "Tinea is a fungal infection.")
    assert cache.get(k) == "Tinea is a fungal infection."


def test_put_persists_to_disk(temp_cache):
    k = cache.make_key("q")
    cache.put(k, "answer")
    data = json.loads(temp_cache.read_text(encoding="utf-8"))
    assert data[k] == "answer"


def test_put_preserves_unicode(temp_cache):
    k = cache.make_key("বাংলা প্রশ্ন", lang="bn")
    cache.put(k, "বাংলা উত্তর")
    assert cache.get(k) == "বাংলা উত্তর"


def test_size_reflects_entries(temp_cache):
    assert cache.size() == 0
    cache.put(cache.make_key("a"), "x")
    cache.put(cache.make_key("b"), "y")
    assert cache.size() == 2


# ── robustness ──────────────────────────────────────────────────────────────────

def test_load_corrupt_file_returns_empty(temp_cache):
    temp_cache.write_text("{ not valid json", encoding="utf-8")
    assert cache.get("anykey") is None
    assert cache.size() == 0


def test_save_never_raises(monkeypatch):
    monkeypatch.setattr(cache, "_CACHE_PATH", "/nonexistent_dir/x/cache.json")
    cache.put("k", "v")  # must not raise


def test_prune_when_full(temp_cache, monkeypatch):
    monkeypatch.setattr(cache, "_MAX_ENTRIES", 10)
    for i in range(10):
        cache.put(f"{i:064x}", f"v{i}")
    assert cache.size() == 10
    # 11th insert triggers prune of oldest 10% (1 entry), then adds 1
    cache.put("f" * 64, "new")
    assert cache.size() == 10
    assert cache.get("f" * 64) == "new"
    # oldest key (0) should have been pruned
    assert cache.get(f"{0:064x}") is None
