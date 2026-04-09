"""
Spice Garden — Multilingual Voice AI Restaurant Booking Agent
Main FastAPI application with Twilio webhook, dashboard, and demo endpoints.
"""

import os
import json
import logging
from datetime import date, datetime
from contextlib import asynccontextmanager

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Request, WebSocket, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from .db import init_db
from .booking import booking_manager, call_logger
from .websocket import (
    handle_twilio_websocket,
    handle_dashboard_websocket,
    handle_demo_websocket,
    active_calls
)
from .llm import llm_processor
def resolve_language(lang_str: str) -> str:
    """Helper to resolve full language names to codes."""
    if not lang_str: return "ta"
    return "ta" if lang_str.lower().startswith("ta") else "en"

DEFAULT_LANG = resolve_language(os.getenv("DEFAULT_LANGUAGE", "tamil"))

# Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(name)s │ %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("spice-garden")

# Paths
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "static")
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle management."""
    logger.info("🌶️  Spice Garden Voice Agent starting...")
    init_db()
    logger.info("📦 Database initialized")
    yield
    await llm_processor.close()
    logger.info("🌶️  Spice Garden Voice Agent shutting down")


app = FastAPI(
    title="Spice Garden Voice Agent",
    description="Multilingual AI Restaurant Booking Agent with Tamil & English Support",
    version="1.0.0",
    lifespan=lifespan
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files & templates
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATE_DIR)


# ══════════════════════════════════════
#  TWILIO WEBHOOKS
# ══════════════════════════════════════

from twilio.twiml.voice_response import VoiceResponse, Gather
import time

@app.post("/voice")
async def twilio_voice_webhook(request: Request):
    """
    Twilio Voice webhook — uses Twilio Gather instead of WebSockets.
    """
    response = VoiceResponse()
    
    # 1. First spoken line must always be:
    gather = Gather(
        input='speech',
        action='/process-booking',
        speechTimeout='auto',
        language='en-IN'  # Let twilio default to Indian English
    )
    gather.say("Welcome to Spice Garden. Please tell your booking time.")
    response.append(gather)
    
    return Response(content=str(response), media_type="application/xml")

@app.post("/process-booking")
async def process_booking(request: Request):
    """Handle speech results from Gather."""
    form = await request.form()
    call_sid = form.get("CallSid", f"call_{int(time.time())}")
    speech_result = form.get("SpeechResult", "")
    
    from .websocket import broadcast_to_dashboard
    
    pipeline_start = time.time()
    response = VoiceResponse()
    
    if not speech_result:
        gather = Gather(input='speech', action='/process-booking', speechTimeout='auto')
        gather.say("I didn't catch that. Please tell me your booking time and party size.")
        response.append(gather)
        return Response(content=str(response), media_type="application/xml")
        
    from .stt import detect_language
    detected_language = detect_language(speech_result)
    
    await broadcast_to_dashboard({
        "type": "transcript",
        "call_sid": call_sid,
        "text": speech_result,
        "language": detected_language,
        "stt_latency_ms": 100,
        "confidence": 0.95
    })
    
    llm_result = await llm_processor.process_transcript(
        call_sid, speech_result, detected_language
    )
    
    from .prompts import get_conflict_prompt, get_success_prompt
    
    response_message = llm_result.get("message", "")
    booking_result_type = None
    
    if llm_result.get("ready_to_book"):
        extracted = llm_result.get("extracted", {})
        booking_date = extracted.get("date") or date.today().isoformat()
        booking_time = extracted.get("time")
        party_size = extracted.get("party_size", 2)
        customer_name = extracted.get("customer_name", "Guest")
        
        if booking_time:
            result = booking_manager.try_book(
                date_str=booking_date,
                time_str=booking_time,
                customer_name=customer_name,
                party_size=party_size,
                language=detected_language
            )
            
            if result["success"]:
                booking_result_type = "confirmed"
                response_message = get_success_prompt(
                    detected_language, booking_date, booking_time, party_size
                )
            else:
                booking_result_type = "conflict"
                alternative = result.get("alternative", "")
                response_message = get_conflict_prompt(
                    detected_language, booking_date, booking_time, alternative
                )
                llm_processor.add_booking_result(
                    call_sid, response_message, detected_language
                )
    
    total_latency = (time.time() - pipeline_start) * 1000
    
    call_logger.log_call_event(
        call_sid=call_sid,
        language=detected_language,
        transcript=speech_result,
        llm_response=response_message,
        booking_result=booking_result_type,
        stt_latency=100.0, # Handled by Twilio Gather
        llm_latency=llm_result.get("latency_ms", 0),
        tts_latency=50.0,  # Handled by Twilio Say
        total_latency=round(total_latency, 1)
    )
    
    # Also broadcast completion
    await broadcast_to_dashboard({
        "type": "pipeline_complete",
        "call_sid": call_sid,
        "agent_message": response_message,
        "language": detected_language,
        "booking_result": booking_result_type,
        "latency": {
            "stt_ms": 100,
            "llm_ms": llm_result.get("latency_ms", 0),
            "tts_ms": 50,
            "total_ms": round(total_latency, 1)
        }
    })
    
    twilio_lang = "ta-IN" if detected_language == "ta" else "en-IN"
    
    if llm_result.get("ready_to_book") and booking_result_type == "confirmed":
        response.say(response_message, language=twilio_lang)
    else:
        gather = Gather(input='speech', action='/process-booking', speechTimeout='auto', language=twilio_lang)
        gather.say(response_message, language=twilio_lang)
        response.append(gather)
        
    return Response(content=str(response), media_type="application/xml")


@app.post("/twilio/status")
async def twilio_status_callback(request: Request):
    """Handle Twilio call status callbacks."""
    form = await request.form()
    call_sid = form.get("CallSid", "unknown")
    status = form.get("CallStatus", "unknown")
    logger.info(f"📞 Call status update: {call_sid} → {status}")
    return JSONResponse({"status": "ok"})


@app.get("/test-call")
async def test_call():
    """One-click outbound call for live demo."""
    public_url = os.getenv("PUBLIC_URL")
    if not public_url:
        return JSONResponse({"error": "PUBLIC_URL is not set in .env"}, status_code=500)
    
    try:
        from twilio.rest import Client
        client = Client(os.getenv("TWILIO_ACCOUNT_SID"), os.getenv("TWILIO_AUTH_TOKEN"))
        
        call = client.calls.create(
            url=f"{public_url}/voice",
            to="+917010296819",
            from_=os.getenv("TWILIO_PHONE_NUMBER")
            # If the Twilio account is a trial, the 'to' number must be verified!
        )
        
        return JSONResponse({
            "status": "success",
            "message": "Outbound call initiated!",
            "call_sid": call.sid,
            "to": "+917010296819",
            "webhook_url": f"{public_url}/voice"
        })
    except Exception as e:
        logger.error(f"Failed to initiate test call: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


# ══════════════════════════════════════
#  WEBSOCKET ENDPOINTS
# ══════════════════════════════════════

@app.websocket("/ws/twilio")
async def ws_twilio(websocket: WebSocket):
    """Twilio Media Stream WebSocket endpoint."""
    await handle_twilio_websocket(websocket)


@app.websocket("/ws/dashboard")
async def ws_dashboard(websocket: WebSocket):
    """Dashboard live updates WebSocket endpoint."""
    await handle_dashboard_websocket(websocket)


@app.websocket("/ws/demo")
async def ws_demo(websocket: WebSocket):
    """Demo simulation WebSocket endpoint."""
    await handle_demo_websocket(websocket)


# ══════════════════════════════════════
#  DASHBOARD & UI ROUTES
# ══════════════════════════════════════

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Main dashboard page."""
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "today": date.today().isoformat(),
        "restaurant_name": os.getenv("RESTAURANT_NAME", "Spice Garden"),
        "latency_target": os.getenv("LATENCY_TARGET_MS", "800")
    })


@app.get("/demo", response_class=HTMLResponse)
async def demo_page(request: Request):
    """Interactive demo simulation page."""
    return templates.TemplateResponse("demo.html", {
        "request": request,
        "today": date.today().isoformat(),
        "restaurant_name": os.getenv("RESTAURANT_NAME", "Spice Garden"),
        "latency_target": os.getenv("LATENCY_TARGET_MS", "800")
    })


# ══════════════════════════════════════
#  REST API ENDPOINTS
# ══════════════════════════════════════

@app.get("/api/bookings")
async def get_bookings():
    """Get all confirmed bookings."""
    return JSONResponse({
        "bookings": booking_manager.get_all_bookings(),
        "count": len(booking_manager.get_all_bookings())
    })


@app.get("/api/bookings/available/{date_str}")
async def get_available_slots(date_str: str):
    """Get available time slots for a date."""
    slots = booking_manager.get_available_slots(date_str)
    return JSONResponse({
        "date": date_str,
        "available_slots": slots,
        "count": len(slots)
    })


@app.post("/api/bookings/create")
async def create_booking(request: Request):
    """Create a booking via REST API."""
    data = await request.json()
    result = booking_manager.try_book(
        date_str=data.get("date", date.today().isoformat()),
        time_str=data.get("time", "19:00"),
        customer_name=data.get("customer_name", "Guest"),
        party_size=data.get("party_size", 2),
        phone_number=data.get("phone_number"),
        language=data.get("language", "en")
    )
    return JSONResponse(result)


@app.delete("/api/bookings/{slot}")
async def cancel_booking(slot: str):
    """Cancel a booking by slot key."""
    success = booking_manager.cancel_booking(slot)
    return JSONResponse({"success": success})


@app.get("/api/calls/logs")
async def get_call_logs():
    """Get recent call logs."""
    return JSONResponse({
        "logs": call_logger.get_recent_logs(50)
    })


@app.get("/api/calls/active")
async def get_active_calls():
    """Get currently active calls."""
    return JSONResponse({
        "active_calls": dict(active_calls),
        "count": len(active_calls)
    })


@app.get("/api/stats")
async def get_stats():
    """Get system statistics for dashboard."""
    bookings = booking_manager.get_all_bookings()
    logs = call_logger.get_recent_logs(100)
    
    avg_latency = 0
    if logs:
        latencies = [l["total_latency_ms"] for l in logs if l.get("total_latency_ms")]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0
    
    tamil_calls = sum(1 for l in logs if l.get("language") == "ta")
    english_calls = sum(1 for l in logs if l.get("language") == "en")
    conflicts = sum(1 for l in logs if l.get("booking_result") == "conflict")
    
    return JSONResponse({
        "total_bookings": len(bookings),
        "total_calls": len(logs),
        "active_calls": len(active_calls),
        "avg_latency_ms": round(avg_latency, 1),
        "tamil_calls": tamil_calls,
        "english_calls": english_calls,
        "conflicts_handled": conflicts,
        "today": date.today().isoformat()
    })


@app.post("/api/tts/preview")
async def preview_tts(request: Request):
    """Preview TTS output for a given text and language."""
    data = await request.json()
    result = await synthesize_speech(
        text=data.get("text", "Hello"),
        language=data.get("language", "en")
    )
    return JSONResponse({
        "audio_base64": result.get("audio_base64", ""),
        "latency_ms": result.get("latency_ms", 0),
        "voice": result.get("voice_used", "")
    })


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return JSONResponse({
        "status": "healthy",
        "service": "Spice Garden Voice Agent",
        "version": "1.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "groq_configured": bool(os.getenv("GROQ_API_KEY")),
        "active_calls": len(active_calls)
    })
