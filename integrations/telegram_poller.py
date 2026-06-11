"""Standalone Telegram bot runner (long-polling) for SkinAI Bangladesh.

WHY THIS EXISTS
---------------
Hugging Face Spaces block outbound connections to ``api.telegram.org`` (an
anti-abuse measure), so the Space can receive Telegram webhooks but can never
*reply*. This runner solves that: it runs on any host that CAN reach Telegram
(your PC, a VPS, etc.), long-polls Telegram for updates, and forwards the heavy
work to the SkinAI backend's public HTTP API — so the AI model stays on the
Space and this process stays tiny (only ``httpx`` + ``python-dotenv``).

USAGE
-----
    # token comes from .env (TELEGRAM_BOT_TOKEN); backend defaults to the Space
    python integrations/telegram_poller.py

Environment variables:
    TELEGRAM_BOT_TOKEN   required — from @BotFather
    SKINAI_BACKEND_URL   optional — defaults to the public HF Space URL

This does NOT import torch or the model code; it talks to the backend over HTTP.
"""

from __future__ import annotations

import io
import logging
import os
import sys

import httpx
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("skinai-telegram-poller")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
BACKEND = os.getenv("SKINAI_BACKEND_URL", "https://arif124713-skinai-bd.hf.space").rstrip("/")
TG = f"https://api.telegram.org/bot{TOKEN}"
FILE_BASE = f"https://api.telegram.org/file/bot{TOKEN}"

_MAX_MSG = 4000

COST_ESTIMATE = {
    0: ("৳0", "No treatment needed — healthy skin", "কোনো চিকিৎসার প্রয়োজন নেই — ত্বক সুস্থ"),
    1: ("৳50–200", "OTC cream / antihistamine at local pharmacy", "স্থানীয় ফার্মেসি থেকে সাশ্রয়ী ওষুধ কিনুন"),
    2: ("৳0–100", "Free or subsidised at Upazila Health Complex", "উপজেলা স্বাস্থ্য কমপ্লেক্সে বিনামূল্যে বা ভর্তুকিমূলক"),
    3: ("৳0–500", "Subsidised emergency care at District Hospital", "জেলা হাসপাতালে ভর্তুকিমূলক জরুরি চিকিৎসা"),
}

WELCOME = (
    "🩺 SkinAI Bangladesh\n\n"
    "AI-assisted skin-disease triage — বাংলা / English.\n\n"
    "📷 Send a photo of the affected skin → diagnosis + urgency tier.\n"
    "🎙️ Send a voice note describing symptoms → transcript + answer.\n"
    "💬 Type a question → grounded answer from a medical knowledge base.\n\n"
    "⚠️ Decision-support only, not a diagnosis. Always consult a licensed "
    "clinician. I never prescribe medicine.\n\n"
    "চামড়ার আক্রান্ত অংশের ছবি পাঠান — আমি রোগ শনাক্ত করে জরুরি মাত্রা জানাব।"
)


# ── Telegram helpers ──────────────────────────────────────────────────────────

def send_message(chat_id: int, text: str) -> None:
    for i in range(0, len(text), _MAX_MSG):
        try:
            httpx.post(f"{TG}/sendMessage", json={"chat_id": chat_id, "text": text[i : i + _MAX_MSG]}, timeout=30)
        except Exception as e:  # noqa: BLE001
            logger.error("sendMessage failed: %s", e)


def send_chat_action(chat_id: int, action: str = "typing") -> None:
    try:
        httpx.post(f"{TG}/sendChatAction", json={"chat_id": chat_id, "action": action}, timeout=15)
    except Exception:
        pass


def download_file(file_id: str) -> bytes:
    meta = httpx.get(f"{TG}/getFile", params={"file_id": file_id}, timeout=30).json()
    path = meta.get("result", {}).get("file_path")
    if not path:
        raise RuntimeError("getFile returned no file_path")
    return httpx.get(f"{FILE_BASE}/{path}", timeout=60).content


# ── Backend (HF Space) calls ──────────────────────────────────────────────────

def backend_diagnose(image_bytes: bytes, caption: str = "") -> dict:
    files = {"image": ("photo.jpg", io.BytesIO(image_bytes), "image/jpeg")}
    data = {"transcript": caption, "history_json": "{}"}
    r = httpx.post(f"{BACKEND}/api/diagnose", files=files, data=data, timeout=180)
    return r.json()


def backend_transcribe(audio_bytes: bytes) -> dict:
    files = {"audio": ("voice.ogg", io.BytesIO(audio_bytes), "audio/ogg")}
    data = {"language": "bn"}
    r = httpx.post(f"{BACKEND}/api/transcribe", files=files, data=data, timeout=180)
    return r.json()


def backend_ask(question: str) -> dict:
    r = httpx.post(f"{BACKEND}/api/rag/ask", json={"question": question}, timeout=120)
    return r.json()


# ── Formatting ────────────────────────────────────────────────────────────────

def format_diagnosis(result: dict) -> str:
    if result.get("error"):
        return f"⚠️ {result['error']}"
    pred = result.get("prediction", {})
    tier = result.get("tier_result", {})
    disease = pred.get("disease", "Unknown")
    conf = pred.get("confidence", 0.0)
    t = tier.get("tier", 0)
    rng, note, note_bn = COST_ESTIMATE.get(t, ("", "", ""))
    siren = {0: "🟢", 1: "🟢", 2: "🟡", 3: "🔴"}.get(t, "⚪")

    lines = [
        "🩺 SkinAI result",
        "",
        f"Condition: {disease}",
        f"Confidence: {conf * 100:.0f}%",
        f"{siren} Urgency: Tier {t} — {tier.get('urgency_label', '')}",
        "",
        f"What to do: {tier.get('action', '')}",
        f"Where: {tier.get('facility', '')}",
        f"Est. cost: {rng} — {note}",
        "",
        f"🇧🇩 {tier.get('bengali_text', '')}",
        f"💰 {note_bn}",
    ]
    hospitals = result.get("hospitals") or []
    if hospitals:
        lines += ["", "Nearest facilities:"]
        for h in hospitals[:3]:
            dist = h.get("distance_km")
            suffix = f" ({dist:.1f} km)" if isinstance(dist, (int, float)) else ""
            lines.append(f"• {h.get('name', 'Facility')}{suffix}")
    lines += ["", "⚠️ Decision-support only, not a diagnosis. Please see a licensed clinician."]
    return "\n".join(lines)


# ── Update handling ───────────────────────────────────────────────────────────

def handle(update: dict) -> None:
    message = update.get("message") or update.get("edited_message")
    if not message:
        return
    chat_id = message.get("chat", {}).get("id")
    if chat_id is None:
        return
    try:
        if message.get("photo"):
            send_chat_action(chat_id)
            send_message(chat_id, "🔬 Analyzing your photo… / ছবি বিশ্লেষণ করছি…")
            img = download_file(message["photo"][-1]["file_id"])
            result = backend_diagnose(img, message.get("caption", "") or "")
            send_message(chat_id, format_diagnosis(result))
            return

        voice = message.get("voice") or message.get("audio")
        if voice:
            send_chat_action(chat_id)
            audio = download_file(voice["file_id"])
            tr = backend_transcribe(audio).get("transcript", "").strip()
            if not tr:
                send_message(chat_id, "Sorry, I couldn't understand that audio. Please try again.")
                return
            ans = backend_ask(tr).get("answer", "")
            send_message(chat_id, f"🎙️ {tr}\n\n{ans}")
            return

        text = (message.get("text") or "").strip()
        if not text:
            return
        if text.startswith("/start") or text.startswith("/help"):
            send_message(chat_id, WELCOME)
            return
        send_chat_action(chat_id)
        send_message(chat_id, backend_ask(text).get("answer", "Sorry, I could not answer that."))
    except Exception as e:  # noqa: BLE001
        logger.error("handle failed: %s", e)
        send_message(chat_id, "⚠️ Something went wrong processing that. Please try again.")


def main() -> None:
    if not TOKEN:
        sys.exit("TELEGRAM_BOT_TOKEN is not set (put it in .env).")
    # Polling and webhooks are mutually exclusive — drop any webhook first.
    httpx.get(f"{TG}/deleteWebhook", params={"drop_pending_updates": "false"}, timeout=20)
    me = httpx.get(f"{TG}/getMe", timeout=20).json()
    if not me.get("ok"):
        sys.exit(f"getMe failed — bad token? {me}")
    logger.info("Bot @%s is up. Backend=%s. Polling…", me["result"]["username"], BACKEND)

    offset = None
    while True:
        try:
            resp = httpx.get(
                f"{TG}/getUpdates",
                params={"timeout": 30, "offset": offset, "allowed_updates": '["message","edited_message"]'},
                timeout=40,
            ).json()
        except Exception as e:  # noqa: BLE001 - keep the loop alive on transient errors
            logger.error("getUpdates failed: %s", e)
            continue
        for upd in resp.get("result", []):
            offset = upd["update_id"] + 1
            handle(upd)


if __name__ == "__main__":
    main()
