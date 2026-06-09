"""Backend service facade for the HTML/CSS/JS frontend.

This module reuses the existing model, RAG, voice, PDF, map, and analytics
code without changing their behavior. The frontend calls these helpers via
FastAPI endpoints.
"""

from __future__ import annotations

import io
import logging
from functools import lru_cache
from typing import Any

import numpy as np
from PIL import Image

from analytics.db import log_event
from graph.store import build_graph as _build_graph, get_body_parts, get_symptoms
from map.hospital_finder import (
    _DEFAULT_LAT,
    _DEFAULT_LON,
    find_nearest_hospitals,
    get_district_coords,
)
from pdf_gen.referral import generate_demo_consultation_pdf, generate_referral_pdf
from rag.retriever import answer_question, load_index
from severity.engine import compute_tier
from voice.pipeline import extract_patient_history, transcribe_audio_detailed

logger = logging.getLogger(__name__)

_HF_REPO = "rafilovestosuffer/bd-skinnet"
_HF_FILENAME = "bd_skinnet_int8.pth"


@lru_cache(maxsize=1)
def warm_backend() -> bool:
    """Warm the RAG index and knowledge graph once per process."""
    try:
        load_index()
    except Exception as exc:  # pragma: no cover - warmup must never block startup
        logger.warning("RAG warmup failed: %s", exc)

    try:
        _build_graph()
    except Exception as exc:  # pragma: no cover - graph is best effort
        logger.warning("Graph warmup failed: %s", exc)

    return True


@lru_cache(maxsize=1)
def load_bd_skinnet():
    """Load the INT8 BD-SkinNet model from Hugging Face once."""
    from huggingface_hub import hf_hub_download
    from model.bd_skinnet import load_model

    ckpt_path = hf_hub_download(repo_id=_HF_REPO, filename=_HF_FILENAME)
    return load_model(ckpt_path)


def _predict_image(pil_img: Image.Image) -> dict[str, Any]:
    """Run BD-SkinNet and normalize its output to the frontend response shape."""
    from model.bd_skinnet import predict

    model = load_bd_skinnet()
    result = predict(model, pil_img)
    return {
        "disease": result["disease_class"],
        "confidence": result["confidence"],
        "top2": [
            {"disease": item["class"], "confidence": item["confidence"]}
            for item in result.get("top2", [])
        ],
    }


def diagnose_case(
    *,
    image_bytes: bytes,
    transcript: str = "",
    history: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run image inference, triage, history extraction, and hospital fallback."""
    if not image_bytes:
        raise ValueError("image is required")

    pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    prediction = _predict_image(pil_img)
    tier_result = compute_tier(
        prediction["disease"],
        prediction["confidence"],
        transcript or "",
    )

    merged_history: dict[str, Any] = history.copy() if history else {}
    if transcript and not merged_history:
        merged_history = extract_patient_history(transcript)

    _lat = _DEFAULT_LAT
    _lon = _DEFAULT_LON
    hospitals = find_nearest_hospitals(_lat, _lon, n=5) if tier_result.get("tier") == 3 else []

    graph_symptom_rows = get_symptoms(prediction["disease"])
    graph_body_parts = get_body_parts(prediction["disease"])

    log_event(
        "triage",
        disease_class=prediction["disease"],
        tier=tier_result.get("tier", 0),
        conf_bucket=(
            "high" if prediction["confidence"] >= 0.60 else
            "medium" if prediction["confidence"] >= 0.40 else
            "low"
        ),
    )

    return {
        "prediction": prediction,
        "tier_result": tier_result,
        "history": merged_history,
        "graph_symptoms": graph_symptom_rows,
        "graph_body_parts": graph_body_parts,
        "hospitals": hospitals,
        "referral_ready": True,
    }


def transcribe_audio(audio_bytes: bytes, language: str | None = "bn") -> dict[str, Any]:
    """Transcribe audio and return the detected language metadata."""
    transcript, detected_language, probability = transcribe_audio_detailed(
        audio_bytes,
        language=language,
    )
    return {
        "transcript": transcript,
        "detected_language": detected_language,
        "language_probability": probability,
    }


def extract_history_from_text(transcript: str) -> dict[str, Any]:
    """Extract structured history from a text transcript."""
    return extract_patient_history(transcript)


def ask_question(question: str, disease_context: str | None = None, lang: str | None = None) -> dict[str, Any]:
    """Answer a clinical question with RAG."""
    answer = answer_question(question, lang=lang, disease_context=disease_context)
    return {
        "answer": answer,
        "lang": lang or ("bn" if any("ঀ" <= ch <= "৿" for ch in question) else "en"),
    }


def referral_pdf_bytes(session_data: dict[str, Any]) -> bytes:
    """Generate the referral PDF bytes used by the frontend download button."""
    return generate_referral_pdf(session_data)


def demo_consultation_pdf_bytes() -> bytes:
    """Generate the demo consultation PDF used by the DocTime tab."""
    return generate_demo_consultation_pdf()


def hospitals_for_location(
    *,
    district: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    n: int = 5,
) -> dict[str, Any]:
    """Find nearby hospitals using either a district name or coordinates."""
    if district:
        coords = get_district_coords(district)
        if coords:
            lat, lon = coords

    lat = lat if lat is not None else _DEFAULT_LAT
    lon = lon if lon is not None else _DEFAULT_LON
    hospitals = find_nearest_hospitals(lat, lon, n=n)
    return {"lat": lat, "lon": lon, "hospitals": hospitals}
