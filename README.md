# 🌶️ Spice Garden — Multilingual Voice AI Restaurant Booking Agent

> **Real-time Tamil + English voice AI that takes restaurant reservations over phone calls, prevents double-bookings, and provides a stunning live admin dashboard.**

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green?logo=fastapi)
![Groq](https://img.shields.io/badge/LLM-Groq_Llama_3-orange)
![Edge TTS](https://img.shields.io/badge/TTS-Edge_TTS-purple)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## 🎯 What It Does

A production-style MVP that demonstrates a **complete voice AI pipeline**:

```
📞 Phone Call → 🎤 Speech-to-Text → 🧠 LLM → 📦 Booking DB → 🔊 Text-to-Speech → 📞 Response
```

### Key Features

| Feature | Description |
|---------|-------------|
| 🌍 **Multilingual** | Tamil + English with auto language detection |
| 🎤 **Real STT** | Faster-Whisper for accurate transcription |
| 🧠 **Smart LLM** | Groq Llama 3 for slot extraction & conversation |
| 🔊 **Natural TTS** | Edge TTS with Indian English & Tamil voices |
| 📞 **Phone Calls** | Twilio Voice API integration |
| 🔒 **No Double-Booking** | SQLite UNIQUE constraint on slots |
| 📊 **Live Dashboard** | Real-time WebSocket-powered admin panel |
| ⚡ **Sub-second** | End-to-end latency tracking |
| 🎭 **Demo Mode** | Full simulation without phone calls |

---

## 🏗️ Architecture

```
voice-agent/
 ├── app/
 │   ├── main.py          # FastAPI app, routes, webhooks
 │   ├── websocket.py      # Twilio + Dashboard + Demo WebSocket handlers
 │   ├── stt.py            # Faster-Whisper speech-to-text
 │   ├── llm.py            # Groq Llama 3 LLM integration
 │   ├── tts.py            # Edge TTS synthesis
 │   ├── booking.py        # Booking logic + conflict resolution
 │   ├── db.py             # SQLAlchemy models + SQLite
 │   └── prompts.py        # System prompts (Tamil + English)
 ├── static/
 │   ├── css/dashboard.css # Premium dark theme dashboard
 │   └── js/dashboard.js   # WebSocket client + UI controller
 ├── templates/
 │   ├── dashboard.html    # Main admin dashboard
 │   └── demo.html         # Demo simulation page
 ├── requirements.txt
 ├── .env.example
 └── README.md
```

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+**
- **Groq API Key** (free at [console.groq.com](https://console.groq.com))
- **Twilio Account** (optional — demo works without it)
- **ngrok** (optional — for exposing to Twilio)

### 1. Clone the Repository

```bash
# Clone the project
git clone https://github.com/dhivshikh/voiceangent.git
cd voiceangent
```

### 2. Setup

```bash
# Create virtual environment
python -m venv venv
venv\Scripts\activate       # Windows
# source venv/bin/activate  # macOS/Linux

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure Environment

```bash
# Copy example env
copy .env.example .env      # Windows
# cp .env.example .env      # macOS/Linux

# Edit .env and add your Groq API key
# GROQ_API_KEY=gsk_your_key_here
```

### 4. Run

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 5. Open Dashboard

Navigate to: **http://localhost:8000**

### 6. Try the Demo

Click **"🎬 Run Full Demo"** on the dashboard — no phone call needed!

---

## 📞 Twilio Setup (For Real Phone Calls)

### 1. Start ngrok tunnel

```bash
ngrok http 8000
```

### 2. Configure Twilio

1. Go to [Twilio Console](https://console.twilio.com)
2. Navigate to **Phone Numbers → Active Numbers**
3. Select your number
4. Set **Voice & Fax → A CALL COMES IN** to:
   - **Webhook**: `https://YOUR-NGROK-URL/twilio/voice`
   - **HTTP POST**
5. Set **Status Callback URL** to:
   - `https://YOUR-NGROK-URL/twilio/status`
6. Save

### 3. Call your Twilio number

The AI agent will answer in English. Switch to Tamil mid-call — it handles both!

---

## 💥 Demo Scenarios

### Demo 1 — Tamil Booking ✅
```
🧑 Tamil Caller: "வணக்கம், இன்று இரவு 8 மணிக்கு 4 பேருக்கு ஒரு மேஜை வேண்டும்"
🤖 Agent: "4 நபர்களுக்கு இரவு 8 மணிக்கு முன்பதிவு உறுதி செய்யப்பட்டது!"
📊 Dashboard: Shows ✅ confirmed booking
```

### Demo 2 — Double-Booking Conflict ⚠️
```
🧑 English Caller: "I'd like to book a table for 2 at 8 PM tonight"
🤖 Agent: "Sorry, 8 PM is already booked. 8:30 PM is available!"
📊 Dashboard: Shows ⚠️ conflict with alternative
```

### Demo 3 — Alternative Accepted ✅
```
🧑 English Caller: "Yes, 8:30 PM works perfectly"
🤖 Agent: "Booked for 2 guests at 8:30 PM!"
📊 Dashboard: Shows second ✅ booking
```

---

## 📊 Dashboard Features

| Panel | Shows |
|-------|-------|
| **Live Transcript** | Real-time caller + agent messages |
| **Booking Table** | All reservations with status |
| **Pipeline Stages** | STT → LLM → Booking → TTS indicators |
| **Latency Meters** | Per-stage timing in milliseconds |
| **Stats Cards** | Total bookings, active calls, conflicts |
| **DB Lock Status** | Visual feedback during writes |
| **Language Tags** | Tamil (தமிழ்) / English auto-detected |

---

## 🏆 60-Second Pitch

> **"What if every restaurant in India had a 24/7 AI receptionist that speaks Tamil and English?"**
>
> Spice Garden is a **multilingual voice AI booking agent** — customers call, and our AI takes their reservation in their language. It uses **Faster-Whisper** for speech recognition, **Groq Llama 3** for understanding, and **Edge TTS** for natural response.
>
> The killer feature? **Real-time double-booking prevention**. When two callers want the same slot, the system instantly detects the conflict and offers alternatives — all within sub-second latency.
>
> Our live dashboard shows every transcript, every booking, and every millisecond of latency in real-time.
>
> **India has 7.5 million restaurants.** Most take bookings on paper. We're bringing them into the AI era — starting with the languages they actually speak.

---

## ❓ Judge FAQ

**Q: How does double-booking prevention work?**
> SQLite UNIQUE constraint on the `slot` column. If two concurrent requests hit the same slot, the database transaction fails atomically, and we catch the IntegrityError to offer alternatives.

**Q: How fast is the response?**
> Groq's Llama 3 gives ~100-200ms LLM latency. Edge TTS adds ~200-400ms. Total pipeline: typically under 1 second.

**Q: Why Tamil specifically?**
> India has 68M Tamil speakers. Restaurant booking is still largely phone-based in tier-2/3 cities. This is a real problem with a real market.

**Q: Can this scale?**
> The architecture is production-ready. Replace SQLite with PostgreSQL, add Redis for sessions, and deploy on cloud — it scales horizontally.

**Q: What if Whisper misrecognizes Tamil?**
> We use Faster-Whisper with VAD (Voice Activity Detection) and language probability scoring. The LLM also handles imperfect transcripts gracefully.

---

## 🛠️ API Reference

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Dashboard |
| `/demo` | GET | Demo simulator |
| `/twilio/voice` | POST | Twilio webhook (TwiML) |
| `/twilio/status` | POST | Call status callback |
| `/ws/twilio` | WS | Twilio media stream |
| `/ws/dashboard` | WS | Dashboard live updates |
| `/ws/demo` | WS | Demo simulation |
| `/api/bookings` | GET | List all bookings |
| `/api/bookings/available/{date}` | GET | Available slots |
| `/api/bookings/create` | POST | Create booking |
| `/api/calls/logs` | GET | Call history |
| `/api/stats` | GET | Dashboard stats |
| `/api/health` | GET | Health check |

---

## 📄 License

MIT License — Built for hackathon glory 🏆
