"""
tests/test_backend_services.py — backend/services.py

The FastAPI-facing facade. Model inference, RAG, voice, hospital lookup, and
analytics are all mocked — these tests verify the facade's orchestration and
response shaping, not the underlying ML. compute_tier runs for real (pure
logic) so tier-driven branches (e.g. hospital fallback) are exercised end-to-end.
"""

import io
from unittest.mock import patch

import pytest
from PIL import Image

import backend.services as svc


def _png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (200, 150, 120)).save(buf, format="PNG")
    return buf.getvalue()


# ── diagnose_case ───────────────────────────────────────────────────────────────

def test_diagnose_requires_image():
    with pytest.raises(ValueError):
        svc.diagnose_case(image_bytes=b"")


def test_diagnose_happy_path_shape():
    pred = {"disease": "Tinea", "confidence": 0.82, "top2": []}
    with patch.object(svc, "_predict_image", return_value=pred), \
         patch.object(svc, "get_symptoms", return_value=[{"name": "itching"}]), \
         patch.object(svc, "get_body_parts", return_value=[{"name": "feet"}]), \
         patch.object(svc, "log_event") as mock_log, \
         patch.object(svc, "find_nearest_hospitals", return_value=[]):
        out = svc.diagnose_case(image_bytes=_png_bytes(), transcript="")

    assert set(out.keys()) == {
        "prediction", "tier_result", "history",
        "graph_symptoms", "graph_body_parts", "hospitals", "referral_ready",
    }
    assert out["prediction"] == pred
    assert out["tier_result"]["tier"] == 1   # Tinea @ 0.82 → tier 1
    assert out["hospitals"] == []            # not tier 3
    assert out["referral_ready"] is True
    mock_log.assert_called_once()


def test_diagnose_tier3_triggers_hospital_lookup():
    pred = {"disease": "Tinea", "confidence": 0.20, "top2": []}  # low conf → tier 3
    with patch.object(svc, "_predict_image", return_value=pred), \
         patch.object(svc, "get_symptoms", return_value=[]), \
         patch.object(svc, "get_body_parts", return_value=[]), \
         patch.object(svc, "log_event"), \
         patch.object(svc, "find_nearest_hospitals", return_value=[{"name": "District Hospital"}]) as mock_h:
        out = svc.diagnose_case(image_bytes=_png_bytes())

    assert out["tier_result"]["tier"] == 3
    mock_h.assert_called_once()
    assert out["hospitals"] == [{"name": "District Hospital"}]


def test_diagnose_extracts_history_from_transcript():
    pred = {"disease": "Eczema", "confidence": 0.7, "top2": []}
    with patch.object(svc, "_predict_image", return_value=pred), \
         patch.object(svc, "get_symptoms", return_value=[]), \
         patch.object(svc, "get_body_parts", return_value=[]), \
         patch.object(svc, "log_event"), \
         patch.object(svc, "find_nearest_hospitals", return_value=[]), \
         patch.object(svc, "extract_patient_history", return_value={"chief_complaint": "Itch"}) as mock_ex:
        out = svc.diagnose_case(image_bytes=_png_bytes(), transcript="amar chulkani")

    mock_ex.assert_called_once()
    assert out["history"] == {"chief_complaint": "Itch"}


def test_diagnose_prefers_supplied_history_over_transcript():
    pred = {"disease": "Eczema", "confidence": 0.7, "top2": []}
    with patch.object(svc, "_predict_image", return_value=pred), \
         patch.object(svc, "get_symptoms", return_value=[]), \
         patch.object(svc, "get_body_parts", return_value=[]), \
         patch.object(svc, "log_event"), \
         patch.object(svc, "find_nearest_hospitals", return_value=[]), \
         patch.object(svc, "extract_patient_history") as mock_ex:
        out = svc.diagnose_case(
            image_bytes=_png_bytes(),
            transcript="something",
            history={"patient_name": "Karim"},
        )

    mock_ex.assert_not_called()
    assert out["history"] == {"patient_name": "Karim"}


# ── transcribe_audio ────────────────────────────────────────────────────────────

def test_transcribe_audio_shape():
    with patch.object(svc, "transcribe_audio_detailed", return_value=("hello", "en", 0.97)):
        out = svc.transcribe_audio(b"rawbytes", language="en")
    assert out == {
        "transcript": "hello",
        "detected_language": "en",
        "language_probability": 0.97,
    }


# ── extract_history_from_text ───────────────────────────────────────────────────

def test_extract_history_delegates():
    with patch.object(svc, "extract_patient_history", return_value={"x": 1}) as m:
        assert svc.extract_history_from_text("text") == {"x": 1}
        m.assert_called_once_with("text")


# ── ask_question ────────────────────────────────────────────────────────────────

def test_ask_question_english_lang_inferred():
    with patch.object(svc, "answer_question", return_value="An answer."):
        out = svc.ask_question("what is scabies")
    assert out["answer"] == "An answer."
    assert out["lang"] == "en"


def test_ask_question_bengali_lang_inferred():
    with patch.object(svc, "answer_question", return_value="উত্তর"):
        out = svc.ask_question("স্ক্যাবিস কি?")
    assert out["lang"] == "bn"


def test_ask_question_explicit_lang_wins():
    with patch.object(svc, "answer_question", return_value="x"):
        out = svc.ask_question("what is scabies", lang="bn")
    assert out["lang"] == "bn"


# ── hospitals_for_location ──────────────────────────────────────────────────────

def test_hospitals_by_district():
    with patch.object(svc, "get_district_coords", return_value=(24.0, 90.0)) as mc, \
         patch.object(svc, "find_nearest_hospitals", return_value=[{"name": "H"}]) as mh:
        out = svc.hospitals_for_location(district="Dhaka", n=3)
    mc.assert_called_once_with("Dhaka")
    assert out["lat"] == 24.0 and out["lon"] == 90.0
    assert out["hospitals"] == [{"name": "H"}]
    assert mh.call_args.kwargs["n"] == 3


def test_hospitals_by_coords():
    with patch.object(svc, "find_nearest_hospitals", return_value=[]) as mh:
        out = svc.hospitals_for_location(lat=23.5, lon=90.1)
    assert out["lat"] == 23.5 and out["lon"] == 90.1
    mh.assert_called_once()


def test_hospitals_falls_back_to_default_coords():
    with patch.object(svc, "find_nearest_hospitals", return_value=[]):
        out = svc.hospitals_for_location()
    assert out["lat"] == svc._DEFAULT_LAT
    assert out["lon"] == svc._DEFAULT_LON
