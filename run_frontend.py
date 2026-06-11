"""
SkinAI Production Server — connects frontend to real models.
Uses:
  - Gemini 2.5 Flash (via .env GEMINI_API_KEY)
  - BD-SkinNet INT8 model (from Hugging Face)
  - RAG (dermatology knowledge base)
  - Voice transcription (Gemini)
  - Overpass API (hospital finder)

Run: python run_frontend.py
"""

from __future__ import annotations

import json
import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("skinai-server")

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
sys.path.insert(0, str(ROOT))

# ── Warm backend services ──
from backend.services import (
    warm_backend,
    diagnose_case,
    transcribe_audio,
    extract_history_from_text,
    ask_question,
    referral_pdf_bytes,
    demo_consultation_pdf_bytes,
    hospitals_for_location,
)

# Max upload size for image/audio endpoints — guards against memory exhaustion.
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB


async def _read_capped(upload: UploadFile, limit: int = MAX_UPLOAD_BYTES) -> bytes:
    """Read an upload in chunks, aborting if it exceeds `limit` bytes."""
    data = bytearray()
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > limit:
            raise ValueError("upload too large")
    return bytes(data)


# Warm RAG index + knowledge graph on startup (lifespan replaces deprecated on_event)
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        warm_backend()
        logger.info("Backend warmed successfully")
    except Exception as e:
        logger.warning("Backend warmup incomplete: %s", e)

    # Register the Telegram webhook if a bot token + public URL are available.
    try:
        from integrations import telegram_bot

        if telegram_bot.is_enabled():
            base = telegram_bot.public_base_url()
            if base:
                await telegram_bot.set_webhook(base)
                logger.info("Telegram webhook registered at %s/webhook/telegram", base)
            else:
                logger.info("Telegram token set but no PUBLIC_URL/SPACE_HOST — skipping webhook registration")
    except Exception as e:
        logger.warning("Telegram webhook setup skipped: %s", e)

    yield


app = FastAPI(title="SkinAI Bangladesh API", lifespan=lifespan)

# ── Serve static files ──
if FRONTEND.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND)), name="static")
    logger.info("Serving static from %s", FRONTEND)
else:
    logger.warning("Frontend not found at %s", FRONTEND)

@app.get("/", response_class=HTMLResponse)
async def root():
    idx = FRONTEND / "index.html"
    if idx.exists():
        return FileResponse(str(idx))
    return HTMLResponse("<h1>Frontend missing</h1>", 500)

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
        "backend_ready": True,
    }

@app.post("/api/transcribe")
async def api_transcribe(audio: UploadFile = File(...), language: str = Form("bn")):
    try:
        audio_bytes = await _read_capped(audio)
        return transcribe_audio(audio_bytes, language=language)
    except ValueError:
        return {"transcript": "", "detected_language": "en", "error": "Audio too large (max 15 MB)"}
    except Exception as e:
        logger.error("Transcription failed: %s", e)
        return {"transcript": "", "detected_language": "en", "error": "Transcription failed"}

@app.post("/api/history/extract")
async def api_history_extract(data: dict):
    try:
        transcript = data.get("transcript", "")
        return extract_history_from_text(transcript)
    except Exception as e:
        logger.error("History extraction failed: %s", e)
        return {"error": "History extraction failed"}

@app.post("/api/diagnose")
async def api_diagnose(
    image: UploadFile = File(...),
    transcript: str = Form(""),
    history_json: str = Form("{}"),
):
    try:
        image_bytes = await _read_capped(image)
        history = json.loads(history_json) if history_json else {}
        return diagnose_case(
            image_bytes=image_bytes,
            transcript=transcript,
            history=history,
        )
    except ValueError as e:
        # Covers both "upload too large" and an empty/invalid image.
        msg = "Image too large (max 15 MB)" if str(e) == "upload too large" else "Invalid image"
        return {"error": msg}
    except Exception as e:
        logger.error("Diagnosis failed: %s", e)
        return {"error": "Diagnosis failed"}

@app.post("/api/rag/ask")
async def api_rag_ask(data: dict):
    try:
        question = data.get("question", "")
        lang = data.get("lang")
        disease_context = data.get("disease_context", "")

        # Fold the last few turns into the query, then make a SINGLE Gemini
        # call. (The previous code always discarded the first answer and
        # re-asked, doubling cost/latency on every turn with history.)
        history = data.get("history", [])
        query = question
        if history:
            context = " | ".join(
                f"Q: {h.get('q', '')} A: {h.get('a', '')}"
                for h in history[-3:]
                if isinstance(h, dict)
            )
            if context:
                query = f"{question}\nPrevious context: {context}"

        return ask_question(query, disease_context=disease_context, lang=lang)
    except Exception as e:
        logger.error("RAG question failed: %s", e)
        return {"answer": "Sorry, I could not process that question. Please try again.", "lang": "en"}

@app.post("/api/referral/pdf")
async def api_referral_pdf(data: dict):
    try:
        pdf_bytes = referral_pdf_bytes(data)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="skinai-referral.pdf"'},
        )
    except Exception as e:
        logger.error("PDF generation failed: %s", e)
        return {"error": "PDF generation failed"}

@app.post("/api/consultation/demo-pdf")
async def api_consultation_demo_pdf():
    try:
        pdf_bytes = demo_consultation_pdf_bytes()
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="skinai-demo-consultation.pdf"'},
        )
    except Exception as e:
        logger.error("Demo PDF failed: %s", e)
        return {"error": "Demo PDF generation failed"}

@app.post("/api/hospitals")
async def api_hospitals(data: dict):
    try:
        district = data.get("district", "")
        result = hospitals_for_location(district=district)
        return {"hospitals": result.get("hospitals", [])}
    except Exception as e:
        logger.error("Hospital finder failed: %s", e)
        return {"hospitals": [], "error": "Hospital lookup failed"}

@app.get("/webhook/telegram/health")
async def telegram_health():
    """Diagnostic: is the bot configured and can this process reach Telegram?"""
    from integrations import telegram_bot

    out = {
        "enabled": telegram_bot.is_enabled(),
        "token_present": bool(os.getenv("TELEGRAM_BOT_TOKEN")),
        "public_base": telegram_bot.public_base_url(),
    }
    if telegram_bot.is_enabled():
        import httpx as _httpx

        tok = os.getenv("TELEGRAM_BOT_TOKEN")
        # 1) Telegram reachability
        try:
            async with _httpx.AsyncClient(timeout=15) as c:
                r = await c.get(f"https://api.telegram.org/bot{tok}/getMe")
            j = r.json()
            out["getme_ok"] = j.get("ok")
            out["bot_username"] = j.get("result", {}).get("username")
        except Exception as e:
            out["getme_ok"] = False
            out["getme_error"] = f"{type(e).__name__}: {e!r}"
        # 2) Control: can we reach a non-Telegram host at all?
        try:
            async with _httpx.AsyncClient(timeout=15) as c:
                cr = await c.get("https://huggingface.co/api/whoami-v2")
            out["control_huggingface_status"] = cr.status_code
        except Exception as e:
            out["control_huggingface_error"] = f"{type(e).__name__}: {e!r}"
    return out

@app.post("/webhook/telegram")
async def telegram_webhook(request: Request):
    """Receive Telegram updates and dispatch to the bot handler."""
    from integrations import telegram_bot

    if not telegram_bot.is_enabled():
        return {"ok": False, "error": "telegram bot not configured"}
    try:
        update = await request.json()
    except Exception:
        return {"ok": False}
    # Acknowledge immediately so Telegram doesn't time out and retry; do the
    # heavy model/RAG work in the background (dispatch keeps a strong task ref).
    telegram_bot.dispatch(update)
    return {"ok": True}

@app.get("/api/map/disease-burden")
def api_disease_burden(disease: str = "Tinea"):
    from map.bd_heatmap import (
        DIVISIONS, BURDEN, LEVEL_WEIGHT, LEVEL_LABEL, LEVEL_COLOR,
        DISEASE_LABELS_BN, DISEASE_SOURCE, get_all_diseases
    )
    divisions = []
    for div, (lat, lon) in DIVISIONS.items():
        level = BURDEN.get(div, {}).get(disease, "L")
        divisions.append({
            "division": div, "lat": lat, "lon": lon,
            "level": level, "label": LEVEL_LABEL.get(level, level),
            "color": LEVEL_COLOR.get(level, "#27AE60"),
            "weight": LEVEL_WEIGHT.get(level, 1),
        })
    return {
        "disease": disease, "disease_bn": DISEASE_LABELS_BN.get(disease, disease),
        "source": DISEASE_SOURCE.get(disease, ""), "diseases": get_all_diseases(),
        "divisions": divisions,
    }

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    print("=" * 55)
    print("  SkinAI Bangladesh — Production Server")
    print("  Models: Gemini 2.5 Flash | BD-SkinNet | RAG")
    print(f"  Open:   http://localhost:{port}")
    print("=" * 55)
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
