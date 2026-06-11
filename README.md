---
title: SkinAI Bangladesh
emoji: 🩺
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# SkinAI Bangladesh 🩺

**AI-assisted skin-disease triage and referral for rural Bangladesh — bilingual (বাংলা / English).**

SkinAI takes a photo of a skin condition (plus an optional voice description), classifies it
with a deep-learning model, assigns an urgency tier mapped to Bangladesh's public health system,
answers follow-up questions from a curated medical knowledge base, and generates a referral PDF
for handoff to a clinician or telemedicine provider.

> ⚠️ **Medical disclaimer.** SkinAI is a **triage and referral-guidance** tool, not a diagnostic
> device. It never prescribes medication and always directs users to a licensed clinician. All
> outputs are decision support only.

---

## What it does

```
 📷 Skin image  ─┐
                 ├─▶  BD-SkinNet (8-class CNN)  ─▶  Severity tiering  ─▶  Referral PDF
 🎙️ Voice note ─┘            │                          │                      │
                             │                          │                      ▼
                       Patient history          Tier 0–3 → facility      DocTime / telemedicine
                       (Gemini extract)          + cost estimate (৳)            handoff
                             │
                             ▼
                   💬 RAG Q&A (Gemini + CDC/NIH/WHO/DGHS knowledge base)
```

### Features

- **Image classification** — `BD-SkinNet`: a Swin-Base Transformer with CBAM attention on all four
  stages, trained on 8 classes (*Atopic Dermatitis, Contact Dermatitis, Eczema, Normal, Scabies,
  Seborrheic Dermatitis, Tinea, Vitiligo*). INT8-quantized checkpoint loaded from the Hugging Face Hub.
- **Severity triage** — maps each case to a 4-tier urgency model aligned with Bangladesh's health
  system (Pharmacy → Upazila Health Complex → District Hospital), with confidence-based escalation,
  Bengali voice keyword escalation, and an out-of-pocket cost estimate in BDT.
- **RAG Q&A** — grounded answers from a CDC / NIH / WHO / DGHS Bangladesh knowledge base, with a
  4-stage retrieval hierarchy (disk cache → ChromaDB → FAISS → BM25) and a medicine-redaction
  guardrail that refuses to recommend specific drugs/dosages.
- **Knowledge graph** — an embedded Kuzu disease-symptom-triage graph for structured clinical context.
- **Voice** — Bengali/English speech transcription (faster-whisper) plus structured patient-history
  extraction (Gemini).
- **Hospital finder** — nearest facilities via the OpenStreetMap Overpass API, plus a division-level
  disease-burden map.
- **Referral PDF** — generates clinician-ready referral and consultation summaries with correct
  Bengali shaping (fpdf2 + HarfBuzz).
- **Telemedicine handoff** — pluggable provider layer (DocTime live; Praava / MediCal / Maya as
  Phase-3 stubs).
- **Anonymous analytics** — aggregate usage counts only; **no patient data is stored.**

---

## Tech stack

| Layer | Tech |
|---|---|
| Backend / API | FastAPI, Uvicorn |
| Frontend | Vanilla HTML / CSS / JS (served as static assets) |
| Vision model | PyTorch, timm (Swin Transformer), CBAM, albumentations |
| LLM | Google Gemini 2.5 Flash (`google-genai`) |
| RAG | ChromaDB, FAISS, sentence-transformers (`multilingual-e5-small`), BM25 |
| Knowledge graph | Kuzu |
| Speech | faster-whisper |
| PDF | fpdf2 + uharfbuzz (Bengali shaping) |
| Maps | Overpass API, folium |

---

## Getting started

### Prerequisites
- Python 3.11+
- A Google Gemini API key — get one free at <https://aistudio.google.com/apikey>

### Setup

```bash
git clone https://github.com/arif124713/skin-Ai-bd.git
cd skin-Ai-bd

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env             # then add your GEMINI_API_KEY
```

### Configuration

Copy `.env.example` to `.env` and fill in:

| Variable | Required | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | ✅ | Gemini RAG answers + voice history extraction |
| `TELEGRAM_BOT_TOKEN` | optional | Telegram bot integration |
| `META_*` | optional | WhatsApp Cloud API integration |

> 🔒 `.env` is git-ignored — **never commit real keys.** Only `.env.example` (placeholders) is tracked.

### Run

```bash
python run_frontend.py
# open http://localhost:8000
```

The vision model and RAG index are downloaded/warmed on first startup. Check readiness at
`GET /health`.

---

## API

The FastAPI server (`run_frontend.py`) exposes:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET`  | `/health` | Service + config status |
| `POST` | `/api/diagnose` | Image (+ optional transcript/history) → diagnosis + tier + referral data |
| `POST` | `/api/transcribe` | Audio → transcript + detected language |
| `POST` | `/api/history/extract` | Transcript → structured patient history |
| `POST` | `/api/rag/ask` | Clinical question → grounded answer |
| `POST` | `/api/referral/pdf` | Session data → referral PDF |
| `POST` | `/api/hospitals` | District → nearby facilities |
| `GET`  | `/api/map/disease-burden` | Division-level burden data |
| `POST` | `/webhook/telegram` | Telegram Bot API webhook (see below) |

Uploads are capped (15 MB) and error responses are sanitized.

---

## Telegram bot

SkinAI ships an optional **Telegram bot** that reuses the same triage backend — no
extra service to run. It works over Telegram's webhook, so any public deployment
(e.g. the Hugging Face Space) doubles as the bot host.

| You send | Bot replies |
|---|---|
| 📷 Photo of skin | Condition + confidence + urgency tier + action + cost (bilingual) |
| 🎙️ Voice note | Transcribes, then answers as a knowledge-base question |
| 💬 Text question | Grounded RAG answer |
| `/start` | Bilingual welcome + usage |

### Two ways to run it

**A) Polling runner (recommended) — `integrations/telegram_poller.py`**

A tiny process (only `httpx`, no model code) that long-polls Telegram and forwards
the heavy work to the backend's public HTTP API. Run it on any host that can reach
Telegram (your PC, a VPS, etc.); the AI model can stay on the deployed Space.

```bash
# TELEGRAM_BOT_TOKEN comes from .env; backend defaults to the public Space URL
python integrations/telegram_poller.py
# or point at a different backend:
SKINAI_BACKEND_URL=http://localhost:8000 python integrations/telegram_poller.py
```

> ⚠️ **Hugging Face Spaces block outbound connections to `api.telegram.org`**, so a
> Space can *receive* webhooks but never reply. Run the polling runner off-Space (it
> still calls the Space's `/api/diagnose` for inference).

**B) Webhook (for hosts that allow outbound to Telegram)** — `run_frontend.py` also
exposes `POST /webhook/telegram` and auto-registers the webhook on startup using
`PUBLIC_URL` or `SPACE_HOST`. Register manually with:

```bash
curl "https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://<your-host>/webhook/telegram"
```

### Setup
1. Create a bot with [@BotFather](https://t.me/BotFather) and copy the token.
2. Put it in `.env`: `TELEGRAM_BOT_TOKEN=123456:ABC...` (git-ignored — never commit it).

> The bot enforces the same guardrails as the web app: triage guidance only, never
> prescribes medication, always refers to a licensed clinician.

---

## Testing

```bash
python -m pytest tests/ -v
```

The suite covers model post-processing, the severity engine, the RAG retriever + cache, knowledge
graph seed data, telemedicine providers, PDF generation, voice helpers, and the backend service
facade. Optional heavy dependencies (Kuzu, faster-whisper) degrade gracefully and are skipped or
mocked, so the suite runs on a standard install.

---

## Project structure

```
backend/        FastAPI service facade
frontend/       HTML / CSS / JS single-page UI
model/          BD-SkinNet architecture + class labels
severity/       Triage tiering engine
rag/            Retriever, cache, ChromaDB store, knowledge base
graph/          Kuzu disease-symptom knowledge graph
voice/          Speech transcription + history extraction
map/            Hospital finder + burden heatmap
pdf_gen/        Referral + consultation PDF generation
telemedicine/   Provider abstraction + DocTime handoff
analytics/      Anonymous usage analytics (SQLite)
tests/          pytest suite
run_frontend.py Production server entry point
```

---

## Knowledge sources

Medical content is grounded in publicly available guidance from the **US CDC**, **US NIH**, the
**WHO**, and the **Directorate General of Health Services (DGHS) Bangladesh**.

## License

[MIT](LICENSE)
