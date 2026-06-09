"""
tests/test_rag.py — rag/retriever.py

Rewritten for the current retriever (cache → ChromaDB → FAISS → BM25 hierarchy,
Gemini answer with medicine redaction). No real Gemini calls, no real index:
the BM25 path is driven by injected chunks and Gemini is mocked.
"""

from unittest.mock import MagicMock, patch

import pytest

import rag.cache as cache
import rag.retriever as r


_CHUNKS = [
    {
        "filename": "scabies.txt",
        "source": "CDC",
        "topic": "Scabies",
        "text": "Scabies is a contagious skin infestation caused by a mite. "
                "It causes intense night itching and burrow tracks on the skin.",
    },
    {
        "filename": "tinea.txt",
        "source": "WHO",
        "topic": "Tinea",
        "text": "Tinea is a fungal infection producing a circular rash with scaling. "
                "It is common in hot humid climates.",
    },
    {
        "filename": "vitiligo.txt",
        "source": "NIH",
        "topic": "Vitiligo",
        "text": "Vitiligo causes white patches as pigment cells stop working.",
    },
]


@pytest.fixture
def bm25_index(monkeypatch):
    """Load chunks into the BM25 path; disable Chroma/FAISS so retrieve() is deterministic."""
    monkeypatch.setattr(r, "_chunks", _CHUNKS)
    monkeypatch.setattr(r, "_idf", r._build_idf(_CHUNKS))
    monkeypatch.setattr(r, "_index", None)
    monkeypatch.setattr(r, "_chroma_available", lambda: False)


@pytest.fixture
def temp_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "_CACHE_PATH", str(tmp_path / "c.json"))


# ── Language detection ──────────────────────────────────────────────────────────

def test_detect_lang_bengali_script():
    assert r._detect_lang("স্ক্যাবিস কি?") == "bn"


def test_detect_lang_english():
    assert r._detect_lang("what is scabies") == "en"


def test_detect_lang_romanized_bengali():
    assert r._detect_lang("scabies ki rog") == "bn"  # "ki", "rog" are triggers


# ── Search-token cleaning ──────────────────────────────────────────────────────

def test_search_tokens_strip_romanized_filler():
    toks = r._search_tokens("scabies ki rog bolun")
    assert "scabies" in toks
    assert "ki" not in toks and "rog" not in toks


def test_search_tokens_fallback_when_all_filler():
    # If nothing survives stripping, keep the original tokens
    toks = r._search_tokens("ki rog")
    assert toks  # non-empty fallback


# ── Disease-class extraction ────────────────────────────────────────────────────

def test_extract_disease_class_direct():
    assert r._extract_disease_class("scabies") == "Scabies"


def test_extract_disease_class_with_spaces():
    assert r._extract_disease_class("atopic dermatitis") == "Atopic_Dermatitis"


def test_extract_disease_class_primary_wins():
    ctx = "scabies (82% confidence); differential: eczema (11%)"
    assert r._extract_disease_class(ctx) == "Scabies"


def test_extract_disease_class_unknown_none():
    assert r._extract_disease_class("sunburn") is None


# ── Medicine redaction guardrail ────────────────────────────────────────────────

def test_redact_dosage():
    out = r._redact_medicine_names("Take 500 mg twice daily.")
    assert out == r._MEDICINE_SAFE_EN


def test_redact_dosage_form():
    out = r._redact_medicine_names("Apply the cream to the affected area.")
    assert out == r._MEDICINE_SAFE_EN


def test_redact_bengali_message():
    out = r._redact_medicine_names("ট্যাবলেট খান", lang="bn")
    assert out == r._MEDICINE_SAFE_BN


def test_safe_content_unaffected():
    safe = "Keep the skin clean and dry, and see a doctor if it spreads."
    assert r._redact_medicine_names(safe) == safe


# ── retrieve ──────────────────────────────────────────────────────────────────

def test_retrieve_blank_returns_empty(bm25_index):
    assert r.retrieve("   ") == []


def test_retrieve_ranks_relevant_chunk_first(bm25_index):
    # Regression: the index-0 chunk (Scabies) must NOT be dropped by the
    # BM25 score filter (retriever.py:330 — was `if _ > 0` on the index).
    results = r.retrieve("night itching mite infestation")
    assert results[0]["topic"] == "Scabies"


def test_retrieve_respects_top_k(bm25_index):
    # "skin" matches Scabies, "infection" matches Tinea → 2 positive-score chunks,
    # capped at top_k=2.
    assert len(r.retrieve("skin infection", top_k=2)) == 2


def test_retrieve_returns_only_relevant_chunks(bm25_index):
    # top_k is a cap, not a fill target: a term in just one chunk yields one result,
    # never padded with zero-score (irrelevant) chunks.
    assert len(r.retrieve("vitiligo pigment", top_k=5)) == 1


def test_retrieve_returns_results_for_known_term(bm25_index):
    # Robust to the index-0 bug: 'fungal circular' is unique to Tinea (index 1)
    results = r.retrieve("fungal circular rash scaling")
    assert any(c["topic"] == "Tinea" for c in results)


def test_retrieve_chunks_have_text(bm25_index):
    for c in r.retrieve("fungal circular rash"):
        assert "text" in c


# ── answer_question ─────────────────────────────────────────────────────────────

def test_answer_blank_question_fallback(temp_cache):
    assert r.answer_question("") == r._ENGLISH_FALLBACK


def test_answer_no_chunks_fallback(monkeypatch, temp_cache):
    monkeypatch.setattr(r, "_chunks", [])
    assert r.answer_question("what is scabies") == r._ENGLISH_FALLBACK


def test_answer_bengali_no_chunks_fallback(monkeypatch, temp_cache):
    monkeypatch.setattr(r, "_chunks", [])
    assert r.answer_question("স্ক্যাবিস কি?") == r._BENGALI_FALLBACK


def test_answer_cache_hit_short_circuits(monkeypatch, temp_cache):
    monkeypatch.setattr(r, "_chunks", _CHUNKS)
    key = r._cache_key("cached q", "", "en")
    cache.put(key, "CACHED ANSWER")
    # Gemini must NOT be called on a cache hit
    gemini = MagicMock()
    with patch.object(r, "_get_gemini_client", return_value=gemini):
        out = r.answer_question("cached q")
    assert out == "CACHED ANSWER"
    gemini.models.generate_content.assert_not_called()


def test_answer_full_path_calls_gemini(bm25_index, temp_cache):
    fake_resp = MagicMock()
    fake_resp.text = "Scabies is a mite infestation; see a doctor if it spreads."
    gemini = MagicMock()
    gemini.models.generate_content.return_value = fake_resp
    with patch.object(r, "_get_gemini_client", return_value=gemini):
        out = r.answer_question("what is scabies")
    assert out == fake_resp.text
    gemini.models.generate_content.assert_called_once()


def test_answer_redacts_medicine_from_gemini(bm25_index, temp_cache):
    fake_resp = MagicMock()
    fake_resp.text = "Take 250 mg of the tablet daily."
    gemini = MagicMock()
    gemini.models.generate_content.return_value = fake_resp
    with patch.object(r, "_get_gemini_client", return_value=gemini):
        out = r.answer_question("treatment for scabies")
    assert out == r._MEDICINE_SAFE_EN


def test_answer_result_is_cached(bm25_index, temp_cache):
    fake_resp = MagicMock()
    fake_resp.text = "A clear safe answer about the condition."
    gemini = MagicMock()
    gemini.models.generate_content.return_value = fake_resp
    with patch.object(r, "_get_gemini_client", return_value=gemini):
        r.answer_question("what is tinea")
        # Second call should hit cache → only one Gemini call total
        r.answer_question("what is tinea")
    assert gemini.models.generate_content.call_count == 1


def test_answer_gemini_failure_returns_fallback(bm25_index, temp_cache):
    gemini = MagicMock()
    gemini.models.generate_content.side_effect = RuntimeError("api down")
    with patch.object(r, "_get_gemini_client", return_value=gemini):
        out = r.answer_question("what is scabies")
    assert out == r._ENGLISH_FALLBACK
    # Retries 3 times before giving up
    assert gemini.models.generate_content.call_count == 3


def test_answer_disease_context_in_prompt(bm25_index, temp_cache):
    fake_resp = MagicMock()
    fake_resp.text = "Answer."
    gemini = MagicMock()
    gemini.models.generate_content.return_value = fake_resp
    with patch.object(r, "_get_gemini_client", return_value=gemini):
        r.answer_question("how do I treat this", disease_context="Scabies")
    prompt = gemini.models.generate_content.call_args.kwargs["contents"]
    assert "Scabies" in prompt
