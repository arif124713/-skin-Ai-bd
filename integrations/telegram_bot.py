"""Telegram bot integration for SkinAI Bangladesh.

Webhook-based — Telegram pushes updates to ``POST /webhook/telegram`` and we
reply via the Bot HTTP API using ``httpx`` (already a project dependency, so no
extra packages). Reuses the same backend service facade as the web frontend:

  * photo  → full image diagnosis + severity triage (bilingual)
  * voice  → transcribe, then answer as a RAG question
  * text   → grounded RAG answer
  * /start → bilingual welcome

The bot token is read from the ``TELEGRAM_BOT_TOKEN`` environment variable
(kept in the git-ignored ``.env``). If the token is unset, the webhook handler
is a no-op so the rest of the app runs unaffected.
"""

from __future__ import annotations

import asyncio
import logging
import os

import httpx

from backend.services import (
    ask_question,
    diagnose_case,
    transcribe_audio,
)
from severity.engine import COST_ESTIMATE

logger = logging.getLogger("skinai-telegram")

API_BASE = "https://api.telegram.org"
# Telegram hard-caps a single message at 4096 characters.
_MAX_MSG = 4000

# Strong references to in-flight background tasks. asyncio.create_task only keeps
# a *weak* reference, so without this the task can be garbage-collected before it
# runs — which silently dropped every update (the bot appeared dead).
_background_tasks: set = set()


def dispatch(update: dict) -> None:
    """Schedule an update for background processing, keeping a strong ref."""
    task = asyncio.create_task(handle_update(update))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


def bot_token() -> str | None:
    """Return the configured bot token, or None if the bot is disabled."""
    return os.getenv("TELEGRAM_BOT_TOKEN") or None


def is_enabled() -> bool:
    return bot_token() is not None


# ── Welcome / help copy ───────────────────────────────────────────────────────

_WELCOME = (
    "🩺 *SkinAI Bangladesh*\n\n"
    "AI-assisted skin-disease triage — বাংলা / English.\n\n"
    "📷 *Send a photo* of the affected skin → diagnosis + urgency tier.\n"
    "🎙️ *Send a voice note* describing symptoms → I'll transcribe & answer.\n"
    "💬 *Type a question* → grounded answer from a medical knowledge base.\n\n"
    "⚠️ This is decision-support only, *not* a diagnosis. Always consult a "
    "licensed clinician. I never prescribe medicine.\n\n"
    "চামড়ার আক্রান্ত অংশের *ছবি পাঠান* — আমি রোগ শনাক্ত করে জরুরি মাত্রা জানাব।"
)


# ── Low-level Telegram API helpers ────────────────────────────────────────────

async def _api(method: str, *, token: str, **payload) -> dict:
    """Call a Telegram Bot API method and return the parsed JSON."""
    url = f"{API_BASE}/bot{token}/{method}"
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, json=payload)
        return resp.json()


async def send_message(chat_id: int, text: str, *, token: str) -> None:
    """Send a (Markdown) text message, chunked to Telegram's length limit."""
    for i in range(0, len(text), _MAX_MSG):
        chunk = text[i : i + _MAX_MSG]
        result = await _api(
            "sendMessage",
            token=token,
            chat_id=chat_id,
            text=chunk,
            parse_mode="Markdown",
        )
        # If Markdown parsing fails (stray * etc.), retry as plain text.
        if not result.get("ok"):
            await _api("sendMessage", token=token, chat_id=chat_id, text=chunk)


async def _send_chat_action(chat_id: int, action: str, *, token: str) -> None:
    try:
        await _api("sendChatAction", token=token, chat_id=chat_id, action=action)
    except Exception:  # pragma: no cover - cosmetic only
        pass


async def _download_file(file_id: str, *, token: str) -> bytes:
    """Resolve a Telegram file_id to its bytes."""
    meta = await _api("getFile", token=token, file_id=file_id)
    file_path = meta.get("result", {}).get("file_path")
    if not file_path:
        raise RuntimeError("getFile returned no file_path")
    url = f"{API_BASE}/file/bot{token}/{file_path}"
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.content


# ── Reply formatting ──────────────────────────────────────────────────────────

def _format_diagnosis(result: dict) -> str:
    pred = result.get("prediction", {})
    tier = result.get("tier_result", {})
    disease = pred.get("disease", "Unknown")
    conf = pred.get("confidence", 0.0)
    tier_num = tier.get("tier", 0)
    cost = COST_ESTIMATE.get(tier_num, {})

    siren = {0: "🟢", 1: "🟢", 2: "🟡", 3: "🔴"}.get(tier_num, "⚪")

    lines = [
        "🩺 *SkinAI result*",
        "",
        f"*Condition:* {disease}",
        f"*Confidence:* {conf * 100:.0f}%",
        f"{siren} *Urgency:* Tier {tier_num} — {tier.get('urgency_label', '')}",
        "",
        f"*What to do:* {tier.get('action', '')}",
        f"*Where:* {tier.get('facility', '')}",
    ]
    if cost:
        lines.append(f"*Est. cost:* {cost.get('range', '')} — {cost.get('note', '')}")
    lines += [
        "",
        f"🇧🇩 {tier.get('bengali_text', '')}",
    ]
    if cost.get("note_bn"):
        lines.append(f"💰 {cost['note_bn']}")

    hospitals = result.get("hospitals") or []
    if hospitals:
        lines += ["", "*Nearest facilities:*"]
        for h in hospitals[:3]:
            name = h.get("name", "Facility")
            dist = h.get("distance_km")
            lines.append(f"• {name}" + (f" ({dist:.1f} km)" if isinstance(dist, (int, float)) else ""))

    lines += [
        "",
        "⚠️ Decision-support only, not a diagnosis. Please see a licensed clinician.",
    ]
    return "\n".join(lines)


# ── Update dispatch ────────────────────────────────────────────────────────────

async def handle_update(update: dict) -> None:
    """Process a single Telegram update. Best-effort; never raises."""
    token = bot_token()
    if not token:
        return

    message = update.get("message") or update.get("edited_message")
    if not message:
        return
    chat_id = message.get("chat", {}).get("id")
    if chat_id is None:
        return

    try:
        # 1) Photo → full diagnosis. The model/RAG calls are blocking and can
        #    take many seconds (first call also downloads the checkpoint), so
        #    run them in a worker thread to keep the event loop responsive.
        if message.get("photo"):
            await _send_chat_action(chat_id, "typing", token=token)
            file_id = message["photo"][-1]["file_id"]  # largest size
            img_bytes = await _download_file(file_id, token=token)
            await send_message(chat_id, "🔬 Analyzing your photo… / ছবি বিশ্লেষণ করছি…", token=token)
            caption = message.get("caption", "") or ""
            result = await asyncio.to_thread(
                diagnose_case, image_bytes=img_bytes, transcript=caption, history={}
            )
            await send_message(chat_id, _format_diagnosis(result), token=token)
            return

        # 2) Voice / audio → transcribe, then answer as a question
        voice = message.get("voice") or message.get("audio")
        if voice:
            await _send_chat_action(chat_id, "typing", token=token)
            audio_bytes = await _download_file(voice["file_id"], token=token)
            tr = await asyncio.to_thread(transcribe_audio, audio_bytes, language="bn")
            transcript = tr.get("transcript", "").strip()
            if not transcript:
                await send_message(chat_id, "Sorry, I couldn't understand that audio. Please try again.", token=token)
                return
            ans = await asyncio.to_thread(ask_question, transcript)
            await send_message(
                chat_id,
                f"🎙️ _{transcript}_\n\n{ans.get('answer', '')}",
                token=token,
            )
            return

        # 3) Text
        text = (message.get("text") or "").strip()
        if not text:
            return
        if text.startswith("/start") or text.startswith("/help"):
            await send_message(chat_id, _WELCOME, token=token)
            return

        await _send_chat_action(chat_id, "typing", token=token)
        ans = await asyncio.to_thread(ask_question, text)
        await send_message(chat_id, ans.get("answer", "Sorry, I could not answer that."), token=token)

    except Exception as exc:  # noqa: BLE001 - bot must never crash on one update
        logger.error("Telegram update handling failed: %s", exc)
        try:
            await send_message(
                chat_id,
                "⚠️ Something went wrong processing that. Please try again.",
                token=token,
            )
        except Exception:
            pass


# ── Webhook registration (called once on startup) ──────────────────────────────

async def set_webhook(public_url: str) -> dict:
    """Register the webhook URL with Telegram. ``public_url`` has no trailing slash."""
    token = bot_token()
    if not token:
        return {"ok": False, "reason": "no token"}
    webhook_url = f"{public_url}/webhook/telegram"
    result = await _api(
        "setWebhook",
        token=token,
        url=webhook_url,
        allowed_updates=["message", "edited_message"],
    )
    logger.info("setWebhook %s -> %s", webhook_url, result.get("ok"))
    return result


def public_base_url() -> str | None:
    """Best-effort public base URL for webhook registration.

    Prefers an explicit ``PUBLIC_URL``; otherwise derives it from Hugging Face
    Spaces' ``SPACE_HOST`` env var. Returns None if neither is available.
    """
    explicit = os.getenv("PUBLIC_URL")
    if explicit:
        return explicit.rstrip("/")
    space_host = os.getenv("SPACE_HOST")
    if space_host:
        return f"https://{space_host}".rstrip("/")
    return None
